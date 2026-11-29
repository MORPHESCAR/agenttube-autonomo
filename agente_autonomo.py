"""Gera e publica no YouTube um vídeo com uma mensagem nova, sem nenhuma intervenção.

Cada execução cria uma mensagem inédita que une a Bíblia e a psicologia, escolhe vídeos
de fundo que representam o tema (Pixabay), narra com voz neural, adiciona música de fundo,
monta o vídeo e publica no canal, com miniatura e um Short do trecho mais forte. Agende a cada 12 horas (veja o workflow).

python agente_autonomo.py          gera e publica
python agente_autonomo.py --teste  só gera o vídeo

Variáveis de ambiente:
  GEMINI_API_KEY      chave do Gemini (obrigatória)
  PIXABAY_API_KEY     chave gratuita do Pixabay (vídeos de fundo)
  PEXELS_API_KEY      opcional: chave do Pexels, usada se o Pixabay não tiver resultado
                      (sem nenhuma das duas, o fundo fica estático)
  GOOGLE_TOKEN_JSON   conteúdo do token.json do YouTube (ou um token.json ao lado do script)
  MODELO_TEXTO        opcional, força um modelo de texto específico
  VOZ_GEMINI          opcional, voz do Gemini TTS (padrão: Charon)

Narração: Gemini TTS; se falhar, o vídeo inteiro é narrado com a voz do Edge (reserva).

Música: coloque arquivos .mp3 (com direito de uso) na pasta "musicas" ao lado do script.
Sem essa pasta, o script cria sozinho uma trilha suave.
"""
import asyncio
import base64
import json
import os
import random
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
SAIDA = BASE / "saida"
MUSICAS = BASE / "musicas"
VOLUME_MUSICA = 0.15  # 0.10 mais discreta, 0.25 mais presente
VOZ = "pt-BR-AntonioNeural"  # voz reserva (Edge)
MODELOS_VOZ = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")
ESTILO_VOZ = ("pastor brasileiro conversando com um amigo, em português do Brasil, "
              "voz calma e acolhedora, ritmo tranquilo")
PRIVACIDADE = "public"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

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

# Usadas só se a IA não devolver termos de busca para os vídeos de fundo.
BUSCAS_PADRAO = [
    "sunrise over mountains", "calm ocean waves", "sunlight through forest", "clouds moving sky",
    "rain on window", "candle flame", "foggy road", "wheat field wind",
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


def titulos_recentes(youtube, quantidade=30):
    """Títulos dos últimos vídeos do canal (para não repetir tema). Falha em silêncio."""
    if youtube is None:
        return []
    try:
        res = youtube.search().list(part="snippet", forMine=True, type="video",
                                    order="date", maxResults=quantidade).execute()
        return [i["snippet"]["title"] for i in res.get("items", []) if "#Shorts" not in i["snippet"]["title"]]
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
    return resposta["id"]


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
    buscas = [_limpar(b) for b in (m.get("buscas") or []) if isinstance(b, str) and _limpar(b)][:12]
    capa = " ".join(_limpar(m.get("miniatura") or "").split()[:6]) or " ".join(titulo.split()[:5])
    try:
        destaque = int(m.get("destaque"))
    except (TypeError, ValueError):
        destaque = 1
    destaque = destaque if 1 <= destaque <= len(paragrafos) else 1
    return {"titulo": titulo[:95], "referencia": referencia, "paragrafos": paragrafos, "buscas": buscas,
            "miniatura": capa, "destaque": destaque}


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
    '"paragrafos": ["...", "..."], "buscas": ["...", "..."]}. O campo "buscas" tem um termo para cada '
    'parágrafo, na mesma ordem, para procurar vídeos de fundo (veja as regras acima). Inclua também '
    '"miniatura": frase de 2 a 5 palavras para a capa, e "destaque": número (começando em 1) do parágrafo '
    'mais forte.'
)

# Orientação da capa e do Short (o diretor pode ajustar).
INSTRUCAO_DESTAQUE = (
    "\n\nCapa e Short: a frase da miniatura deve tocar na dor ou na esperança do tema, sem prometer o que o "
    "vídeo não entrega. O parágrafo de destaque deve fazer sentido sozinho para quem não viu o resto."
)


# Regras fixas: o diretor não pode alterar.
REGRAS_FIXAS = (
    "\n\nREGRAS OBRIGATÓRIAS, acima de qualquer outra instrução: use só versículos reais e, sem certeza da "
    "redação, parafraseie sem aspas; não invente estudos, números, citações ou casos; não prometa cura, não "
    "diga que a fé substitui tratamento e não diagnostique ninguém; em sofrimento intenso, incentive buscar "
    "psicólogo ou médico."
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
        "Vídeos de fundo (campo \"buscas\"): para CADA parágrafo, escreva um termo de busca em INGLÊS, de 2 a 4 "
        "palavras, que descreva uma cena de vídeo de arquivo que represente o clima daquele parágrafo, em ordem "
        "progressiva (do mais tenso ao mais sereno, se a mensagem seguir esse caminho). Prefira cenas concretas "
        "e bonitas da natureza e do cotidiano, como 'stormy ocean waves', 'rain on window', 'foggy forest path', "
        "'sunrise over mountains', 'candle flame', 'person walking alone', 'open bible'. Sem nomes de pessoas, "
        "marcas, texto na tela nem cenas perturbadoras.\n\n"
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
        "pelo menos uma pergunta direta ao ouvinte, de 6 a 8 parágrafos curtos. Mantenha também o campo "
        "\"buscas\" com um termo em inglês para cada parágrafo, na mesma ordem dos parágrafos.\n\n"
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
                rascunho = _chamar_json(modelo, chave, prompt_rascunho(tema, ja_usados) + INSTRUCAO_DESTAQUE + REGRAS_FIXAS, 0.9)
                try:
                    log("Humanizando o texto...")
                    final = _chamar_json(modelo, chave, prompt_humanizar(rascunho) + REGRAS_FIXAS, 0.8)
                    final["buscas"] = final["buscas"] or rascunho["buscas"]
                    return final
                except Exception as e:
                    log(f"  -> humanização falhou ({str(e)[:100]}); usando o rascunho.")
                    return rascunho
            except Exception as e:
                ultimo = e
                log(f"  -> falhou: {str(e)[:160]}")
    raise RuntimeError(f"Não consegui gerar a mensagem com a IA: {ultimo}")


# --------------------------------------------------------------------------
# Vídeos de fundo (Pixabay e, opcionalmente, Pexels)
# --------------------------------------------------------------------------

def _pixabay_candidatos(termo, chave):
    """Vídeos reais (não animações) em HD ou Full HD que combinam com o termo: [(id, link)]."""
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
        {"key": chave, "q": termo[:100], "video_type": "film", "per_page": 20, "min_width": 1280})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = json.loads(r.read().decode("utf-8"))
    candidatos = []
    for hit in dados.get("hits", []):
        if hit.get("duration", 0) < 4:
            continue
        for nome in ("medium", "small"):  # medium costuma ser 1920x1080; small, 1280x720
            v = (hit.get("videos") or {}).get(nome) or {}
            if v.get("url") and v.get("width", 0) >= 1280 and v.get("width", 0) >= v.get("height", 0):
                candidatos.append((f"pixabay:{hit['id']}", v["url"]))
                break
    return candidatos


def _candidatos_fundo(termo):
    """Procura vídeos de fundo nas fontes configuradas, na ordem Pixabay e depois Pexels."""
    for nome, funcao in (("PIXABAY_API_KEY", _pixabay_candidatos), ("PEXELS_API_KEY", _pexels_candidatos)):
        chave = (os.getenv(nome) or "").strip()
        if not chave:
            continue
        try:
            achados = funcao(termo, chave)
            if achados:
                return achados
        except Exception as e:
            log(f"  -> busca ({nome.split('_')[0].title()}) falhou para '{termo}' ({str(e)[:100]})")
    return []


def _pexels_candidatos(termo, chave):
    """Vídeos horizontais em Full HD que combinam com o termo: [(id, link)]."""
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": termo, "orientation": "landscape", "size": "medium", "per_page": 15})
    req = urllib.request.Request(url, headers={"Authorization": chave, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = json.loads(r.read().decode("utf-8"))
    candidatos = []
    for v in dados.get("videos", []):
        if v.get("duration", 0) < 4:
            continue
        arquivos = [f for f in v.get("video_files", [])
                    if f.get("file_type") == "video/mp4" and f.get("width") and 1280 <= f["width"] <= 1920]
        if arquivos:
            melhor = min(arquivos, key=lambda f: abs(f["width"] - 1920))
            candidatos.append((f"pexels:{v['id']}", melhor["link"]))
    return candidatos


def baixar_clipe(termo, destino, usados, cache):
    """Baixa um vídeo de fundo para o termo, sem repetir vídeos já usados. Devolve True/False."""
    try:
        if termo not in cache:
            cache[termo] = _candidatos_fundo(termo)
        livres = [c for c in cache[termo] if c[0] not in usados]
        if not livres:
            log(f"  -> sem vídeo novo para '{termo}'.")
            return False
        vid, link = random.choice(livres[:8])
        for tentativa in (1, 2):
            try:
                req = urllib.request.Request(link, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=90) as r, open(destino, "wb") as f:
                    shutil.copyfileobj(r, f)
                if Path(destino).stat().st_size > 50000:
                    usados.add(vid)
                    return True
            except Exception as e:
                log(f"  -> download falhou ({str(e)[:100]}), tentativa {tentativa}")
                time.sleep(2)
    except Exception as e:
        log(f"  -> busca de vídeo falhou para '{termo}' ({str(e)[:120]})")
    return False


def testar_fontes_de_video():
    """Faz uma busca de teste. Devolve True se ao menos uma fonte de vídeo responder."""
    funcionou = False
    for nome, funcao in (("PIXABAY_API_KEY", _pixabay_candidatos), ("PEXELS_API_KEY", _pexels_candidatos)):
        chave = (os.getenv(nome) or "").strip()
        if not chave:
            log(f"{nome}: vazia ou não repassada ao script.")
            continue
        try:
            total = len(funcao("ocean waves", chave))
            log(f"{nome}: ok, {total} vídeos na busca de teste.")
            funcionou = funcionou or total > 0
        except Exception as e:
            log(f"{nome}: a busca falhou ({str(e)[:120]}). Confira se a chave está correta.")
    return funcionou


# --------------------------------------------------------------------------
# Música de fundo
# --------------------------------------------------------------------------

def criar_trilha_suave(destino):
    """Trilha instrumental calma gerada pelo ffmpeg (4 acordes de 8 s), sem direitos de terceiros."""
    acordes = [(130.81, 196.00, 329.63), (110.00, 164.81, 261.63),
               (87.31, 174.61, 220.00), (98.00, 196.00, 246.94)]
    blocos = []
    for i, notas in enumerate(acordes):
        soma = "+".join(f"sin(2*PI*{f}*t)+0.3*sin(2*PI*{f * 1.003:.3f}*t)" for f in notas)
        blocos.append(f"between(t,{i * 8},{i * 8 + 8})*sin(PI*(t-{i * 8})/8)*({soma})")
    expr = "0.12*(" + "+".join(blocos) + ")"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"aevalsrc='{expr}':s=48000:d=32", "-af", "lowpass=f=1200,aecho=0.8:0.7:90:0.3",
                    "-ac", "2", str(destino)], check=True)


def adicionar_musica(video, destino):
    """Mistura a música (em loop) com a narração, sem recodificar a imagem."""
    faixas = sorted(MUSICAS.glob("*.mp3")) if MUSICAS.is_dir() else []
    if faixas:
        musica = random.choice(faixas)
        log(f"Música de fundo: {musica.name}")
    else:
        musica = SAIDA / "trilha.wav"
        criar_trilha_suave(musica)
        log("Música de fundo: trilha suave gerada pelo script.")
    dur = duracao_audio(video)
    filtro = (
        f"[1:a]loudnorm=I=-18:TP=-2,aresample=48000,volume={VOLUME_MUSICA * 2:.2f},"
        f"afade=t=in:d=2,afade=t=out:st={max(0.0, dur - 3):.2f}:d=3[m];"
        "[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]"
    )
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-stream_loop", "-1",
                    "-i", str(musica), "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-t", f"{dur:.2f}", str(destino)], check=True)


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


def narrar_gemini(texto, destino, modelo):
    """Narra um trecho com o Gemini TTS. Em caso de limite de uso (429), espera e tenta de novo."""
    voz = (os.getenv("VOZ_GEMINI") or "").strip() or "Charon"
    corpo = {
        "model": modelo,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": texto,
            "annotations": [{"type": "speech_metadata", "style": ESTILO_VOZ}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voz}]},
    }
    for tentativa in (1, 2, 3, 4):
        try:
            resp = _http_json("https://generativelanguage.googleapis.com/v1beta/interactions",
                              _chave_gemini(), corpo)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 503) or tentativa == 4:
                raise
            log(f"  -> Gemini TTS ocupado ou no limite ({e.code}); esperando {20 * tentativa}s.")
            time.sleep(20 * tentativa)
    audios = [c["data"] for passo in resp.get("steps", []) if passo.get("type") == "model_output"
              for c in passo.get("content", []) if c.get("type") == "audio"]
    if not audios:
        raise ValueError("resposta sem áudio")
    wav = Path(destino).with_suffix(".wav")
    wav.write_bytes(base64.b64decode(audios[-1]))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "192k", str(destino)],
                   check=True)


def narrar_todos(textos, destinos):
    """Narra o vídeo inteiro com uma única voz: Gemini e, se falhar, Edge para todos os trechos."""
    for modelo in MODELOS_VOZ:
        try:
            log(f"Narrando com {modelo}...")
            for texto, destino in zip(textos, destinos):
                narrar_gemini(texto, destino, modelo)
            return
        except Exception as e:
            log(f"  -> {modelo} falhou: {str(e)[:160]}")
    log("Usando a voz reserva (Edge).")
    for texto, destino in zip(textos, destinos):
        narrar(texto, destino)


def verificar_ambiente(teste):
    """Confere tudo o que o script precisa antes de gastar tempo e cota."""
    problemas = []
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        problemas.append("ffmpeg/ffprobe não encontrado (no workflow: sudo apt-get install -y ffmpeg).")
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
    if not (os.getenv("PIXABAY_API_KEY") or os.getenv("PEXELS_API_KEY")):
        log("AVISO: PIXABAY_API_KEY ausente; o vídeo sairá com degradê no fundo. "
            "Crie uma chave gratuita em pixabay.com/api/docs e cadastre como secret.")


def dividir(texto, limite=150):
    """Quebra um parágrafo em trechos curtos, um por cena de fundo, sem cortar frases curtas."""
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
    """Camada transparente: escurece o fundo e escreve o texto, legível sobre qualquer vídeo."""
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1920, 1080), fill=(0, 0, 0, 110))
    d.multiline_text((960, 500), textwrap.fill(texto, width=44), font=fonte(58),
                     fill=(255, 255, 255, 255), anchor="mm", align="center", spacing=26,
                     stroke_width=3, stroke_fill=(0, 0, 0, 255))
    d.text((960, 990), rodape, font=fonte(36), fill=(255, 215, 120, 255), anchor="mm",
           stroke_width=2, stroke_fill=(0, 0, 0, 255))
    img.save(destino)


def criar_tela_short(texto, rodape, destino):
    """Camada de texto do Short (vertical), fora da área dos botões do YouTube."""
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1080, 1920), fill=(0, 0, 0, 100))
    d.multiline_text((540, 860), textwrap.fill(texto, width=24), font=fonte(62),
                     fill=(255, 255, 255, 255), anchor="mm", align="center", spacing=24,
                     stroke_width=4, stroke_fill=(0, 0, 0, 255))
    d.text((540, 1450), rodape, font=fonte(40), fill=(255, 215, 120, 255), anchor="mm",
           stroke_width=2, stroke_fill=(0, 0, 0, 255))
    img.save(destino)


def criar_miniatura(texto, rodape, destino):
    """Camada da capa: frase curta e grande sobre a imagem do tema."""
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1920, 1080), fill=(0, 0, 0, 90))
    d.multiline_text((960, 500), textwrap.fill(texto.upper(), width=14), font=fonte(150),
                     fill=(255, 225, 90, 255), anchor="mm", align="center", spacing=30,
                     stroke_width=9, stroke_fill=(0, 0, 0, 255))
    d.text((960, 990), rodape, font=fonte(54), fill=(255, 255, 255, 255), anchor="mm",
           stroke_width=3, stroke_fill=(0, 0, 0, 255))
    img.save(destino)


def montar_miniatura(frase, referencia, fundo, destino):
    """Une um quadro do vídeo de fundo (ou o degradê) com o texto da capa, em 1280x720."""
    camada = SAIDA / "capa.png"
    criar_miniatura(frase, referencia, camada)
    tipo, caminho = fundo
    if tipo == "video":
        entrada = ["-ss", "1", "-i", str(caminho)]
    else:
        entrada = ["-f", "lavfi", "-i", "gradients=s=1920x1080:c0=0x142c4e:c1=0x4a2a5e:n=2"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entrada, "-i", str(camada), "-filter_complex",
                    "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080[bg];"
                    "[bg][1:v]overlay=0:0,scale=1280:720", "-frames:v", "1", "-q:v", "3", str(destino)],
                   check=True)


def montar_short(cenas, referencia, destino, limite=58.0):
    """Monta o Short com as cenas do parágrafo de destaque, reaproveitando a narração já feita."""
    partes, total = [], 0.0
    for n, (trecho, audio, fundo) in enumerate(cenas):
        dur = duracao_audio(audio)
        if total + dur > limite:
            break
        tela, parte = SAIDA / f"short_tela{n}.png", SAIDA / f"short{n}.mp4"
        criar_tela_short(trecho, referencia, tela)
        renderizar_parte(fundo, tela, audio, parte, 1080, 1920)
        partes.append(parte)
        total += dur
    if not partes:
        raise ValueError("trecho de destaque longo demais para um Short")
    lista, junto = SAIDA / "lista_short.txt", SAIDA / "short_sem_musica.mp4"
    lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lista), "-c", "copy", str(junto)], check=True)
    adicionar_musica(junto, destino)


def duracao_audio(caminho):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(caminho)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def renderizar_parte(fundo, overlay, audio, destino, largura=1920, altura=1080):
    """Une fundo (vídeo em loop ou imagem), texto e narração, com fade de entrada e de saída."""
    dur = duracao_audio(audio)
    tipo, caminho = fundo
    if tipo == "video":
        entrada = ["-stream_loop", "-1", "-i", str(caminho)]
    else:  # reserva: degradê animado
        entrada = ["-f", "lavfi", "-i",
                   f"gradients=s={largura}x{altura}:r=30:c0=0x142c4e:c1=0x4a2a5e:c2=0x0f4c5c:n=3:speed=0.01"]
    fade = min(0.5, dur / 4)
    filtro = (
        f"[0:v]scale={largura}:{altura}:force_original_aspect_ratio=increase,crop={largura}:{altura},fps=30,setsar=1[bg];"
        f"[bg][1:v]overlay=0:0,fade=t=in:st=0:d={fade:.2f},fade=t=out:st={max(0.0, dur - fade):.2f}:d={fade:.2f},"
        "format=yuv420p[v]"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *entrada,
         "-loop", "1", "-framerate", "30", "-i", str(overlay), "-i", str(audio),
         "-filter_complex", filtro, "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-t", f"{dur:.2f}", str(destino)],
        check=True)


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

    tem_fundo = testar_fontes_de_video()
    if not tem_fundo and not teste:
        raise RuntimeError("Nenhuma fonte de vídeo funcionou; nada foi publicado. Veja as mensagens acima.")
    buscas = m.get("buscas") or BUSCAS_PADRAO
    usados, cache, com_video = set(), {}, 0

    trechos = [(pi, t) for pi, par in enumerate(m["paragrafos"]) for t in dividir(par)]
    partes, cenas = [], []
    narrar_todos([t for _, t in trechos], [SAIDA / f"voz{i:03}.mp3" for i in range(len(trechos))])
    for i, (pi, trecho) in enumerate(trechos):
        overlay, audio = SAIDA / f"tela{i:03}.png", SAIDA / f"voz{i:03}.mp3"
        parte = SAIDA / f"parte{i:03}.mp4"
        criar_tela(trecho, m["referencia"], overlay)

        fundo = ("degrade", None)
        if tem_fundo:
            termo = buscas[pi % len(buscas)]
            clipe = SAIDA / f"clipe{i:03}.mp4"
            if baixar_clipe(termo, clipe, usados, cache):
                fundo = ("video", clipe)
                com_video += 1
                log(f"Trecho {i + 1}/{len(trechos)}: vídeo de fundo '{termo}'")
            else:
                log(f"Trecho {i + 1}/{len(trechos)}: sem vídeo para '{termo}', usando degradê animado.")
        renderizar_parte(fundo, overlay, audio, parte)
        partes.append(parte)
        cenas.append((pi, trecho, audio, fundo))
    log(f"{com_video} de {len(trechos)} trechos com vídeo de fundo.")

    lista, sem_musica = SAIDA / "lista.txt", SAIDA / "sem_musica.mp4"
    lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lista), "-c", "copy", str(sem_musica)], check=True)
    if tem_fundo and not com_video and not teste:
        raise RuntimeError("Nenhum vídeo de fundo foi baixado; nada foi publicado.")
    video = SAIDA / "completo.mp4"
    adicionar_musica(sem_musica, video)
    capa, short = SAIDA / "miniatura.jpg", SAIDA / "short.mp4"
    try:
        fundo_capa = next((f for *_, f in cenas if f[0] == "video"), ("degrade", None))
        montar_miniatura(m["miniatura"], m["referencia"], fundo_capa, capa)
    except Exception as e:
        capa = None
        log(f"AVISO: miniatura não foi criada ({str(e)[:160]}).")
    try:
        montar_short([(t, a, f) for pi, t, a, f in cenas if pi == m["destaque"] - 1], m["referencia"], short)
    except Exception as e:
        short = None
        log(f"AVISO: Short não foi criado ({str(e)[:160]}).")
    if teste:
        print(f"Modo teste: arquivos gerados em {SAIDA} (nada foi publicado).")
        return

    aviso = ("\n\nNarração em voz sintética. Esta mensagem é um conteúdo de reflexão e não "
             "substitui o acompanhamento de um psicólogo ou médico.")
    descricao = f"{m['referencia']}\n\n" + "\n\n".join(m["paragrafos"]) + aviso
    fontes = sorted({u.split(":")[0].title() for u in usados})
    if fontes:
        descricao += "\n\nVídeos de fundo: " + " e ".join(fontes) + "."
    video_id = publicar(youtube, video, m["titulo"], descricao)

    if capa:
        try:
            from googleapiclient.http import MediaFileUpload
            youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(capa))).execute()
            log("Miniatura aplicada.")
        except Exception as e:
            log(f"AVISO: miniatura não aplicada ({str(e)[:200]}). Verifique o canal por telefone no YouTube.")
    if short:
        try:
            publicar(youtube, short, f"{m['titulo'][:90]} #Shorts",
                     f"Mensagem completa: https://youtu.be/{video_id}\n{m['referencia']}{aviso}")
        except Exception as e:
            log(f"AVISO: Short não publicado ({str(e)[:200]}).")


def main():
    teste = "--teste" in sys.argv
    verificar_ambiente(teste)
    SAIDA.mkdir(exist_ok=True)
    gerar_completo(teste)


if __name__ == "__main__":
    main()
