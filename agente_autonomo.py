"""Gera e publica no YouTube um vídeo com uma mensagem nova, sem nenhuma intervenção.

Cada execução cria uma mensagem inédita que une a Bíblia e a psicologia, narra com voz
neural, monta o vídeo e publica no canal. Agende a cada 12 horas (veja video_12h.yml).

python agente_autonomo.py          gera e publica
python agente_autonomo.py --teste  só gera o vídeo

Variáveis de ambiente:
  GEMINI_API_KEY      chave do Gemini (obrigatória)
  GOOGLE_TOKEN_JSON   conteúdo do token.json do YouTube (ou um token.json ao lado do script)
  MODELO_TEXTO        opcional, força um modelo de texto específico
"""
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
SAIDA = BASE / "saida"
VOZ = "pt-BR-AntonioNeural"
PRIVACIDADE = "public"

# Temas sorteados a cada execução para manter a variedade (a IA adapta se o tema já foi usado).
TEMAS = [
    "ansiedade e preocupação com o futuro", "culpa e vergonha", "luto e saudade",
    "solidão", "esgotamento e cansaço da alma", "perdão e mágoa guardada",
    "autoestima e valor pessoal", "medo de falhar", "comparação com os outros",
    "descanso e limites", "raiva e como lidar com ela", "recomeçar depois de uma perda",
    "relacionamentos que machucam", "pensamentos que não param", "gratidão em dias difíceis",
    "paciência e espera", "decisões difíceis", "propósito e sentido",
    "ser forte o tempo todo", "pedir ajuda sem se sentir fraco", "esperança quando nada muda",
    "autocobrança e perfeccionismo", "rejeição e abandono", "tristeza que não passa",
]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------
# YouTube
# --------------------------------------------------------------------------

def conectar_youtube():
    """Devolve o cliente do YouTube, ou levanta erro se não houver credencial."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = BASE / "token.json"
    if not token.exists():
        conteudo = os.getenv("GOOGLE_TOKEN_JSON") or os.getenv("TOKEN_JSON")
        if not conteudo:
            raise RuntimeError("Sem token.json e sem o secret GOOGLE_TOKEN_JSON.")
        token.write_text(conteudo, encoding="utf-8")
    cred = Credentials.from_authorized_user_file(str(token))
    if not cred.valid:
        cred.refresh(Request())
    return build("youtube", "v3", credentials=cred)


def titulos_recentes(youtube, quantidade=15):
    """Títulos dos últimos vídeos do canal (para não repetir tema). Falha em silêncio."""
    if youtube is None:
        return []
    try:
        res = youtube.search().list(part="snippet", forMine=True, type="video",
                                    order="date", maxResults=quantidade).execute()
        return [i["snippet"]["title"] for i in res.get("items", [])]
    except Exception as e:
        log(f"Aviso: não consegui ler os vídeos recentes do canal ({str(e)[:120]}). "
            "O token talvez não tenha a permissão youtube.readonly.")
        return []


def publicar(youtube, video, titulo, descricao):
    from googleapiclient.http import MediaFileUpload

    corpo = {
        "snippet": {"title": titulo[:100],
                    "description": descricao[:4900],
                    "tags": ["bíblia", "fé", "reflexão", "psicologia", "saúde emocional", "ansiedade"],
                    "categoryId": "22", "defaultLanguage": "pt-BR"},
        "status": {"privacyStatus": PRIVACIDADE, "selfDeclaredMadeForKids": False},
    }
    envio = youtube.videos().insert(part="snippet,status", body=corpo,
                                    media_body=MediaFileUpload(str(video), resumable=True))
    resposta = None
    while resposta is None:
        _, resposta = envio.next_chunk(num_retries=3)
    link = f"https://youtu.be/{resposta['id']}"
    situacao = resposta.get("status", {}).get("privacyStatus")
    print(f"Publicado no canal: {link}")
    if situacao and situacao != "public":
        # Projetos de API sem auditoria do YouTube têm os vídeos travados como privados.
        log(f"ATENÇÃO: o vídeo foi enviado, mas ficou '{situacao}'. Isso acontece quando o projeto da API "
            "ainda não passou pela auditoria do YouTube; torne o vídeo público no YouTube Studio ou "
            "solicite a auditoria de API.")


# --------------------------------------------------------------------------
# Mensagem (Bíblia + psicologia), gerada pela IA em duas etapas
# --------------------------------------------------------------------------

def _chave_gemini():
    chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not chave:
        raise RuntimeError("Defina GEMINI_API_KEY (secret do repositório).")
    return chave


def _http_json(url, chave, corpo=None, timeout=120):
    req = urllib.request.Request(
        url, data=None if corpo is None else json.dumps(corpo).encode("utf-8"),
        headers={"x-goog-api-key": chave, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _versao(nome):
    m = re.search(r"(\d+(?:\.\d+)*)", nome)
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def modelos_de_texto(chave):
    """Lista os modelos de texto disponíveis para a chave, do mais novo ao mais antigo."""
    forcado = os.getenv("MODELO_TEXTO")
    if forcado:
        return [forcado.replace("models/", "")]
    reserva = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.0-flash"]
    try:
        dados = _http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", chave)
    except Exception as e:
        log(f"Aviso: não consegui listar os modelos ({str(e)[:120]}); tentando nomes padrão.")
        return reserva
    evitar = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "learnlm")
    nomes = []
    for m in dados.get("models", []):
        n = m["name"].replace("models/", "")
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and n.startswith("gemini") and "flash" in n
                and not any(x in n for x in evitar)):
            nomes.append(n)
    nomes.sort(key=lambda n: (("lite" in n), tuple(-x for x in _versao(n))))
    if not nomes:
        log("Aviso: a lista de modelos não trouxe nenhum Gemini de texto; tentando nomes padrão.")
        return reserva
    return nomes[:4]


def _limpar(texto):
    """Tira travessões, asteriscos e espaços sobrando que denunciam texto de IA."""
    texto = re.sub(r"\s*[—–]\s*", ", ", str(texto))
    texto = texto.replace("*", "").replace("#", "")
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    return re.sub(r"\s{2,}", " ", texto).strip()


def _validar_mensagem(m):
    paragrafos = [_limpar(p) for p in m.get("paragrafos", []) if _limpar(p)]
    titulo = _limpar(m.get("titulo", ""))
    referencia = _limpar(m.get("referencia", ""))
    if not (titulo and referencia and 5 <= len(paragrafos) <= 10):
        raise ValueError("mensagem incompleta")
    return {"titulo": titulo[:95], "referencia": referencia, "paragrafos": paragrafos}


def _chamar_json(modelo, chave, prompt, temperatura):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    resp = _http_json(url, chave, {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": temperatura},
    })
    texto = resp["candidates"][0]["content"]["parts"][0]["text"]
    texto = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    return _validar_mensagem(json.loads(texto))


FORMATO_JSON = (
    'Responda APENAS com JSON neste formato: {"titulo": "até 70 caracteres, que desperte '
    'curiosidade sem prometer o que o vídeo não entrega", "referencia": "Livro capítulo:versículos", '
    '"paragrafos": ["...", "..."]}'
)


def prompt_rascunho(tema, ja_usados):
    evitar = "\n".join(f"- {t}" for t in ja_usados) or "- (nenhum ainda)"
    return (
        "Você é um pastor evangélico brasileiro com formação sólida em psicologia, gravando uma "
        "mensagem de áudio curta para quem está cansado, ansioso ou sobrecarregado. Você une cuidado "
        "espiritual e entendimento psicológico numa fala só, de forma simples e sem separar as duas coisas.\n\n"
        f"Tema de hoje (sugestão; mude se já foi abordado): {tema}.\n\n"
        "Como construir a mensagem:\n"
        "- Comece direto no sentimento ou numa cena do dia a dia que o ouvinte reconheça, sem saudação "
        "e sem anunciar o tema.\n"
        "- Traga um texto bíblico real e explique o contexto dele, sem forçar o sentido.\n"
        "- Explique o que acontece por dentro da pessoa usando conceitos da psicologia em palavras simples "
        "(ruminação, autocobrança, regulação emocional, culpa e vergonha, limites, luto, e outros), sem "
        "jargão e sem inventar estudos, números, pesquisadores ou citações.\n"
        "- Mostre como o texto bíblico e o entendimento psicológico se encontram naquele sentimento.\n"
        "- Dê um passo pequeno e concreto para hoje (uma respiração lenta, dar nome ao que sente, escrever "
        "uma frase, falar com alguém de confiança, uma oração bem específica).\n"
        "- Se o assunto for sofrimento intenso (tristeza profunda, pânico, luto pesado), diga com naturalidade "
        "que procurar um psicólogo ou um médico também é cuidado, e que fé e acompanhamento andam juntos.\n"
        "- Feche de modo natural, ligado ao texto bíblico, sem resumo e sem moral da história.\n\n"
        "Estilo:\n"
        "- Fale como gente, no tom de quem conversa com um amigo. Frases de tamanhos variados, algumas bem "
        "curtas. Pelo menos uma pergunta direta ao ouvinte.\n"
        "- Se usar um exemplo do cotidiano, apresente como 'imagine' ou 'pense numa pessoa que...', nunca "
        "como caso real.\n"
        "- Sem travessão, sem listas, sem emojis, sem hashtags.\n"
        "- Evite 'nos dias de hoje', 'é importante ressaltar', 'vale destacar', 'em suma', o padrão "
        "'não só X, mas também Y' e enumerações sempre de três itens.\n"
        "- Não prometa cura, não diga que a fé substitui tratamento e não diagnostique ninguém.\n"
        "- Versículos: só reais. Se não tiver certeza da redação exata, parafraseie sem aspas e cite a referência.\n\n"
        "Tamanho: de 6 a 8 parágrafos curtos, de 300 a 400 palavras no total.\n\n"
        f"Já publicados no canal (não repita tema nem passagem):\n{evitar}\n\n" + FORMATO_JSON
    )


def prompt_humanizar(rascunho):
    return (
        "Abaixo está o rascunho de uma mensagem falada, que será narrada em vídeo. Reescreva para soar ainda "
        "mais natural e humana, como uma pessoa realmente falaria: varie o tamanho das frases, corte repetições, "
        "troque qualquer expressão que pareça texto de IA ou frase pronta, e não deixe o texto perfeito demais. "
        "Preserve as ideias, o texto bíblico, a referência e o passo prático. Não invente fatos, estudos, "
        "citações nem versículos. Mantenha: sem travessão, sem listas, sem emojis, sem resumo no final, com "
        "pelo menos uma pergunta direta ao ouvinte, de 6 a 8 parágrafos curtos.\n\n"
        f"Rascunho:\n{json.dumps(rascunho, ensure_ascii=False)}\n\n" + FORMATO_JSON
    )


def gerar_mensagem(ja_usados):
    chave = _chave_gemini()
    tema = random.choice(TEMAS)
    log(f"Tema sorteado: {tema}")
    ultimo = None
    for modelo in modelos_de_texto(chave):
        for tentativa in (1, 2):
            try:
                log(f"Escrevendo a mensagem com {modelo} (tentativa {tentativa})...")
                rascunho = _chamar_json(modelo, chave, prompt_rascunho(tema, ja_usados), 0.9)
                try:
                    log("Humanizando o texto...")
                    return _chamar_json(modelo, chave, prompt_humanizar(rascunho), 0.8)
                except Exception as e:
                    log(f"  -> humanização falhou ({str(e)[:100]}); usando o rascunho.")
                    return rascunho
            except Exception as e:
                ultimo = e
                log(f"  -> falhou: {str(e)[:160]}")
    raise RuntimeError(f"Não consegui gerar a mensagem com a IA: {ultimo}")


# --------------------------------------------------------------------------
# Vídeo
# --------------------------------------------------------------------------

def fonte(tamanho):
    for caminho in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                    "C:/Windows/Fonts/georgiab.ttf"):
        if Path(caminho).exists():
            return ImageFont.truetype(caminho, tamanho)
    raise FileNotFoundError("Fonte não encontrada (instale fonts-dejavu-core).")


async def _narrar_edge(texto, destino, voz):
    await edge_tts.Communicate(texto, voz, rate="-5%").save(str(destino))


def _audio_ok(destino):
    return Path(destino).exists() and Path(destino).stat().st_size > 1000


def narrar(texto, destino):
    """Narra com edge-tts (tentativas e vozes reserva); se o Edge falhar, cai para o gTTS."""
    for voz in (VOZ, "pt-BR-FabioNeural", "pt-BR-FranciscaNeural"):
        for tentativa in (1, 2):
            try:
                asyncio.run(_narrar_edge(texto, destino, voz))
                if _audio_ok(destino):
                    return
            except Exception as e:
                log(f"  -> edge-tts ({voz}, tentativa {tentativa}) falhou: {str(e)[:120]}")
                time.sleep(2 * tentativa)
    try:
        from gtts import gTTS
        gTTS(text=texto, lang="pt").save(str(destino))
        if _audio_ok(destino):
            log("  -> Narração feita com gTTS (reserva).")
            return
    except Exception as e:
        log(f"  -> gTTS também falhou: {str(e)[:120]}")
    raise RuntimeError("Nenhum provedor de voz funcionou (edge-tts e gTTS).")


def verificar_ambiente(teste):
    """Confere tudo o que o script precisa antes de gastar tempo e cota."""
    problemas = []
    if shutil.which("ffmpeg") is None:
        problemas.append("ffmpeg não encontrado (no workflow: sudo apt-get install -y ffmpeg).")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        problemas.append("GEMINI_API_KEY vazia ou ausente (cadastre o secret e repasse no 'env' do passo).")
    if not teste and not ((BASE / "token.json").exists()
                          or os.getenv("GOOGLE_TOKEN_JSON") or os.getenv("TOKEN_JSON")):
        problemas.append("GOOGLE_TOKEN_JSON vazio ou ausente (cadastre o secret e repasse no 'env' do passo).")
    try:
        fonte(20)
    except FileNotFoundError as e:
        problemas.append(str(e))
    if problemas:
        raise RuntimeError("Ambiente incompleto:\n- " + "\n- ".join(problemas))


def dividir(texto, limite=220):
    """Quebra um parágrafo em trechos que cabem na tela, sem cortar frases curtas."""
    trechos, atual = [], ""
    for frase in re.split(r"(?<=[.!?;:])\s+", texto.strip()):
        for parte in textwrap.wrap(frase, limite):
            if atual and len(atual) + len(parte) + 1 > limite:
                trechos.append(atual)
                atual = parte
            else:
                atual = f"{atual} {parte}".strip()
    return trechos + [atual] if atual else trechos


def criar_tela(texto, rodape, destino):
    img = Image.new("RGB", (1920, 1080), (14, 30, 52))
    d = ImageDraw.Draw(img)
    d.multiline_text((960, 500), textwrap.fill(texto, width=44), font=fonte(58),
                     fill="white", anchor="mm", align="center", spacing=26)
    d.text((960, 990), rodape, font=fonte(36), fill=(255, 215, 120), anchor="mm")
    img.save(destino)


def gerar_completo(teste):
    youtube = None
    try:
        youtube = conectar_youtube()
    except Exception as e:
        if not teste:
            raise
        log(f"Modo teste sem YouTube ({str(e)[:100]}); seguindo sem checar vídeos recentes.")

    m = gerar_mensagem(titulos_recentes(youtube))
    print(f"Vídeo completo: {m['titulo']} ({m['referencia']})")

    trechos = [t for paragrafo in m["paragrafos"] for t in dividir(paragrafo)]
    partes = []
    for i, trecho in enumerate(trechos):
        imagem, audio = SAIDA / f"tela{i:03}.png", SAIDA / f"voz{i:03}.mp3"
        parte = SAIDA / f"parte{i:03}.mp4"
        criar_tela(trecho, m["referencia"], imagem)
        narrar(trecho, audio)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30",
                        "-i", str(imagem), "-i", str(audio), "-c:v", "libx264",
                        "-preset", "veryfast", "-tune", "stillimage", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-shortest", str(parte)],
                       check=True)
        partes.append(parte)

    lista, video = SAIDA / "lista.txt", SAIDA / "completo.mp4"
    lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lista), "-c", "copy", str(video)], check=True)
    if teste:
        print(f"Modo teste: vídeo gerado em {video} (nada foi publicado).")
        return
    descricao = (f"{m['referencia']}\n\n" + "\n\n".join(m["paragrafos"])
                 + "\n\nNarração em voz sintética. Esta mensagem é um conteúdo de reflexão e não "
                   "substitui o acompanhamento de um psicólogo ou médico.")
    publicar(youtube, video, m["titulo"], descricao)


def main():
    teste = "--teste" in sys.argv
    verificar_ambiente(teste)
    SAIDA.mkdir(exist_ok=True)
    gerar_completo(teste)


if __name__ == "__main__":
    main()
