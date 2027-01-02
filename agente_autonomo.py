"""Gera e publica no YouTube um vídeo com uma mensagem nova, sem nenhuma intervenção.

Além do vídeo completo, publica um Short vertical com um trecho da mesma mensagem.

Cada execução cria uma mensagem inédita que une a Bíblia e a psicologia, escolhe vídeos
de fundo que representam o tema (Pexels), narra com voz neural, monta o vídeo e publica
no canal. Agende a cada 12 horas (veja o workflow).

python agente_autonomo.py          gera e publica
python agente_autonomo.py --teste  só gera o vídeo

Variáveis de ambiente:
  GEMINI_API_KEY      chave do Gemini (obrigatória)
  AZURE_SPEECH_KEY    chave do Azure AI Speech (voz principal pt-BR-DonatoNeural)
  AZURE_SPEECH_REGION região do Azure AI Speech (ex.: brazilsouth)
  PIXABAY_API_KEY     chave gratuita do Pixabay (vídeos de fundo)
  PEXELS_API_KEY      opcional: chave do Pexels, usada se o Pixabay não tiver resultado
                      (sem nenhuma das duas, o fundo fica estático)
  GOOGLE_TOKEN_JSON   conteúdo do token.json do YouTube (ou um token.json ao lado do script)
  MODELO_TEXTO        opcional, força um modelo de texto específico
"""
import asyncio
import cenas as arte
import episodio
import avatar_longo
import legendas
import modelo_curto
import leitura_biblica
import revisor
import titulos
from musica import clima_do_tema, credito_do_video, escolher_musica, misturar_musica
from miniatura import enviar_miniatura, miniatura_do_video
import json
import math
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
import xml.sax.saxutils as saxutils
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
SAIDA = BASE / "saida"
VOZ = "pt-BR-DonatoNeural"
VOZ_AZURE_VELOCIDADE = os.getenv("VOZ_AZURE_VELOCIDADE", "-8%")
VOZ_AZURE_TOM = os.getenv("VOZ_AZURE_TOM", "-6%")
VOZ_MUSE = os.getenv("VOZ_MUSE", "pt-BR-AntonioNeural")            # episódios escritos pelo Muse (voz do Azure já contratado)
VOZ_MUSE_VELOCIDADE = os.getenv("VOZ_MUSE_VELOCIDADE", "-8%")
VOZ_MUSE_TOM = os.getenv("VOZ_MUSE_TOM", "-4%")
# Pessoas reais, luz natural, clima de casa (perfil do Muse), com lugares claros no meio; o roteiro não traz termos de busca.
# São muitos termos de propósito: com só 8, um vídeo de 70 trechos raspava o fim da lista e vinha tornado, bicho e silhueta.
BUSCAS_MUSE = [
    "man thinking", "woman nature", "mother daughter", "family living room", "sunrise field", "friends talking", "reading bible",
    "couple walking park", "elderly couple", "river forest", "family breakfast", "woman smiling", "wheat field", "open book", "green field",
    "grandparents family", "people walking", "woman reading book", "flowers garden", "friends park", "man smiling", "forest path",
    "window sunlight", "mountain lake"]
VOZ_EDGE_RESERVA = ("pt-BR-AntonioNeural", "pt-BR-ThalitaMultilingualNeural", "pt-BR-FranciscaNeural")
# Locução reserva (edge-tts). Para o estilo "rádio" no Edge use VOZ_VELOCIDADE=-14%, VOZ_TOM=-6Hz, VOZ_TRATAR=1.
VOZ_VELOCIDADE = os.getenv("VOZ_VELOCIDADE", "-5%")
VOZ_TOM = os.getenv("VOZ_TOM", "+0Hz")
VOZ_TRATAR = os.getenv("VOZ_TRATAR", "0") == "1"
FILTRO_VOZ = ("highpass=f=70,equalizer=f=140:t=q:w=1.0:g=3,equalizer=f=3500:t=q:w=1.2:g=-2,"
              "acompressor=threshold=-20dB:ratio=3:attack=15:release=250,"
              "aecho=0.8:0.88:60:0.18,loudnorm=I=-16:TP=-1.5:LRA=9")
PRIVACIDADE = "public"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

# Temas sobre salvação e seguir a Cristo.
TEMAS_SALVACAO = [
    "o que é preciso para ser salvo", "salvação pela graça e não por merecimento",
    "arrependimento de verdade", "nascer de novo", "frequentar a igreja não é o mesmo que seguir a Cristo",
    "negar a si mesmo e tomar a cruz", "o que estamos fazendo com a nossa vida",
    "a brevidade da vida e a eternidade", "onde está o seu tesouro", "servir a dois senhores",
    "fé que não muda a vida", "pecados que a gente trata como normais", "perdoar como fomos perdoados",
    "o que agrada a Deus", "obediência quando custa caro", "conhecer sobre Deus e conhecer a Deus",
    "o primeiro amor que esfriou", "voltar para casa como o filho pródigo", "a porta estreita",
    "frutos de uma vida transformada", "vida de oração e intimidade com Deus", "amar o próximo na prática",
    "orgulho e a justiça própria", "adiar a decisão por Cristo", "Jesus como Senhor e não só como socorro",
    "perseverar até o fim", "a certeza do amor de Deus para quem se sente indigno",
]

# Temas sobre fé e emoções. O tema é sorteado dentro do grupo do turno (ver grupo_do_turno).
TEMAS_EMOCIONAIS = [
    "ansiedade e preocupação com o futuro", "culpa e vergonha", "luto e saudade",
    "solidão", "esgotamento e cansaço da alma", "perdão e mágoa guardada",
    "autoestima e valor pessoal", "medo de falhar", "comparação com os outros",
    "descanso e limites", "raiva e como lidar com ela", "recomeçar depois de uma perda",
    "relacionamentos que machucam", "pensamentos que não param", "gratidão em dias difíceis",
    "paciência e espera", "decisões difíceis", "propósito e sentido",
    "ser forte o tempo todo", "pedir ajuda sem se sentir fraco", "esperança quando nada muda",
    "autocobrança e perfeccionismo", "rejeição e abandono", "tristeza que não passa",
    # família e relacionamentos
    "casamento em crise", "criar filhos sem se culpar", "conflitos na família",
    "a ausência do pai", "separação e recomeço",
    # trabalho e dinheiro
    "preocupação com dinheiro e dívidas", "desemprego e a sensação de inutilidade",
    "pressão no trabalho",
    # mente e emoções
    "insônia e a cabeça que não desliga", "irritação e falta de paciência com quem amamos",
    "inveja e como lidar com ela", "arrependimento pelo que já passou",
    # fé
    "quando a oração parece sem resposta", "dúvidas na fé sem culpa",
    "mágoa com a igreja",
    # fases da vida
    "envelhecer e o medo do tempo", "sentir que está atrasado na vida",
    "mudanças que assustam",
]

TEMAS = TEMAS_SALVACAO + TEMAS_EMOCIONAIS

# Rodízio de temas: um tema por dia em cada série, sem repetir até a lista acabar. A ordem é fixa
# (embaralhada com semente), então o tema do dia só depende da data de Brasília e nada precisa ser guardado.
# Os temas que mais renderam (conflito emocional e hipocrisia, segundo o Analytics) entram duas vezes por ciclo.
INICIO_RODIZIO = date(2026, 12, 21)
DESLOCAMENTO = 13   # ponto de partida no ciclo: a primeira semana traz 2 temas de reforço na manhã e 3 à noite
REFORCO = (
    "frequentar a igreja não é o mesmo que seguir a Cristo", "fé que não muda a vida",
    "orgulho e a justiça própria", "inveja e como lidar com ela", "autocobrança e perfeccionismo",
    "conflitos na família", "relacionamentos que machucam", "ser forte o tempo todo",
    "decisões difíceis", "comparação com os outros",
)


def ciclo_de_temas(temas):
    """Ordem fixa dos temas de uma série: todos uma vez e, no fim, os de reforço uma segunda vez."""
    base = list(temas)
    random.Random(12).shuffle(base)      # sementes escolhidas para o mesmo tema nunca voltar em menos de 9 dias
    extras = [t for t in base if t in REFORCO]
    random.Random(17).shuffle(extras)
    return base + extras


def tema_do_rodizio(temas, agora=None):
    """Tema de hoje (data de Brasília) na série. Se algo falhar, sorteia como antes."""
    try:
        brasilia = timezone(timedelta(hours=-3))
        hoje = (agora or datetime.now(brasilia)).astimezone(brasilia).date()
        ciclo = ciclo_de_temas(temas)
        return ciclo[((hoje - INICIO_RODIZIO).days + DESLOCAMENTO) % len(ciclo)]
    except Exception:
        return random.choice(temas)


def _um_longo_por_dia():
    """Regra de 29/12/2026: um vídeo longo por dia (10h) e só Short às 22h. Ligada no video_diario.yml, vale a partir de
    planejamento.INICIO_UM_LONGO. Qualquer problema devolve False e o agente segue como antes."""
    if os.getenv("UM_LONGO_POR_DIA") != "1":
        return False
    try:
        import planejamento
        return planejamento.um_longo()
    except Exception:
        return False


def _rodada_da_manha(agora=None):
    """O agendador das 10h envia SERIE=salvacao e o das 22h, SERIE=emocoes; sem isso, vale o horário."""
    serie = os.getenv("SERIE", "").strip().lower()
    if serie in ("salvacao", "emocoes"):
        return serie == "salvacao"
    return (agora or datetime.now(timezone.utc)).hour >= 12


def so_short():
    """Nesta rodada sai só o Short (22h, com a regra de um longo por dia)?"""
    return _um_longo_por_dia() and not _rodada_da_manha()


def grupo_do_turno(agora=None):
    """Manhã (10h de Brasília): salvação. Noite (22h de Brasília): fé e emoções.
    Com um longo por dia, a série do longo alterna e a noite fica com a outra (planejamento.serie_da_rodada).

    O agendador informa a série na variável SERIE; sem ela, vale o horário.
    """
    if _um_longo_por_dia():
        import planejamento
        if planejamento.serie_da_rodada(_rodada_da_manha(agora)) == "salvacao":
            return "Salvação e seguir a Cristo", TEMAS_SALVACAO
        return "Fé e emoções", TEMAS_EMOCIONAIS
    serie = os.getenv("SERIE", "").strip().lower()
    if serie == "salvacao":
        return "Salvação e seguir a Cristo", TEMAS_SALVACAO
    if serie == "emocoes":
        return "Fé e emoções", TEMAS_EMOCIONAIS
    hora = (agora or datetime.now(timezone.utc)).hour
    if hora >= 12:
        return "Salvação e seguir a Cristo", TEMAS_SALVACAO
    return "Fé e emoções", TEMAS_EMOCIONAIS


# Somado ao prompt nos vídeos de salvação. Fica fora de prompt_rascunho para o diretor não apagar.
FOCO_SALVACAO = (
    "\n\nATENÇÃO: a mensagem de hoje é da série Salvação e seguir a Cristo. Este é o eixo e vale acima das "
    "orientações sobre emoções: fale de pecado, graça, arrependimento, fé e discipulado a partir do texto "
    "bíblico. A salvação é pela graça, mediante a fé em Cristo. O passo prático deve ser uma resposta a Cristo."
)

# Usadas só se a IA não devolver termos de busca para os vídeos de fundo.
BUSCAS_PADRAO = [
    "thoughtful person face", "person looking in mirror", "stormy dark sky", "walking alone street",
    "hands on face despair", "silhouette in the dark", "person silhouette sunset", "blurry city lights night"
]


# Como a IA escolhe o trecho que vira Short (o diretor pode reescrever este texto).
INSTRUCAO_DESTAQUE = (
    "Selecione o trecho que inicia com a pergunta mais desconfortável ou a confissão de uma falha humana comum. "
    "O Short deve começar atacando o fingimento ou o medo secreto do ouvinte, garantindo que o parágrafo "
    "selecionado tenha força total sozinho e termine deixando uma dúvida latente no ar."
)
DURACAO_MAX_SHORT = 58.0  # segundos

# Short curto (decisão do proprietário, 30/12/2026): 10 a 20 segundos e uma ideia só. Vale junto com a regra de um longo por dia.
INSTRUCAO_CURTO = (
    "Escolha frases seguidas que, sozinhas, formem um vídeo de 10 a 20 segundos com uma ideia só. "
    "A primeira frase precisa prender em dois segundos: uma pergunta direta ou uma dor dita na segunda pessoa, que se entenda sem "
    "o que veio antes (não pode começar com 'mas', 'e', 'então', 'por isso', 'ele' ou 'isso'). "
    "A última frase fecha a ideia com a virada ou a resposta, sem ficar no meio do raciocínio."
)
DURACAO_MAX_CURTO = 21.0       # segundos
LETRAS_CURTO = (120, 270)      # tamanho do texto que cabe em 10 a 20 segundos de narração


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


JANELA_DUPLICACAO_HORAS = 6   # uma nova execução dentro deste prazo não repete o que já foi publicado
AVISO_PUBLICACAO = BASE / "aviso_publicacao.md"


def _segundos(duracao_iso):
    """Converte a duração do YouTube (ex.: PT7M12S) em segundos."""
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duracao_iso or "")
    if not m:
        return 0
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def eh_short(titulo, duracao_iso):
    """Short = título com #Shorts (o agente sempre o coloca) ou vídeo bem curto. Um episódio do Muse na horizontal
    pode ter pouco mais de um minuto e, mesmo assim, é um vídeo completo."""
    return "#shorts" in (titulo or "").lower() or _segundos(duracao_iso) <= 45


def envios_recentes(youtube):
    """Trava contra duplicação: devolve (short, completo) com o que já foi publicado nas últimas horas.
    Cada um é None ou (id, título, descrição). Se não conseguir consultar, não bloqueia (devolve None, None)."""
    try:
        canal = youtube.channels().list(part="contentDetails", mine=True).execute()
        lista = canal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        itens = youtube.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=10).execute().get("items", [])
        ids = [i["contentDetails"]["videoId"] for i in itens]
        if not ids:
            return None, None
        videos = youtube.videos().list(part="snippet,contentDetails", id=",".join(ids)).execute().get("items", [])
        limite = datetime.now(timezone.utc) - timedelta(hours=JANELA_DUPLICACAO_HORAS)
        short = completo = None
        for v in videos:
            quando = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            if quando < limite:
                continue
            achado = (v["id"], v["snippet"]["title"], v["snippet"].get("description", ""))
            if eh_short(v["snippet"]["title"], v["contentDetails"].get("duration")):
                short = short or achado
            else:
                completo = completo or achado
        return short, completo
    except Exception as e:
        print(f"::warning::Não consegui conferir os envios recentes ({str(e)[:200]}); seguindo sem a trava.", flush=True)
        return None, None


def registrar_aviso(texto):
    """Deixa um aviso para o fluxo abrir uma Issue (o GitHub manda o e-mail)."""
    AVISO_PUBLICACAO.write_text(texto, encoding="utf-8")
    print(f"::warning::{texto}", flush=True)


def titulos_recentes(youtube, quantidade=15):
    """Títulos dos últimos vídeos do canal (para não repetir tema). Falha em silêncio."""
    if youtube is None:
        return []
    try:
        res = youtube.search().list(part="snippet", forMine=True, type="video",
                                    order="date", maxResults=min(50, quantidade * 2)).execute()
        titulos = [i["snippet"]["title"] for i in res.get("items", [])]
        return [t for t in titulos if "#Shorts" not in t][:quantidade]
    except Exception as e:
        log(f"Aviso: não consegui ler os vídeos recentes do canal ({str(e)[:120]}). "
            "O token talvez não tenha a permissão youtube.readonly.")
        return []


TAGS = ["bíblia", "fé", "Jesus", "salvação", "arrependimento", "reflexão"]


def publicar(youtube, video, titulo, descricao):
    from googleapiclient.http import MediaFileUpload

    titulo, descricao = titulos.limpar_titulo(titulo), titulos.limpar_texto(descricao)
    corpo = {
        "snippet": {"title": titulo[:100],
                    "description": descricao[:4900],
                    "tags": TAGS,
                    "categoryId": "22", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"},
        # containsSyntheticMedia: o YouTube exige declarar cenas realistas geradas por IA.
        "status": {"privacyStatus": PRIVACIDADE, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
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
    return link


# --------------------------------------------------------------------------
# Mensagem (Bíblia + psicologia), gerada pela IA em duas etapas
# --------------------------------------------------------------------------

def _chave_gemini():
    chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not chave:
        raise RuntimeError("Defina GEMINI_API_KEY (secret do repositório).")
    return chave


ESPERA_MAXIMA_COTA = 65      # segundos: o limite por minuto do Gemini sempre volta dentro disso
_espera_cota = {"resta": 600}   # soma das esperas longas por rodada; passado isso, volta a espera curta e a publicação não atrasa mais


def _recusa_por_cota(erro):
    """Lê por que o Gemini recusou (429). Devolve (cota_do_dia, segundos de espera ou None).

    O Gemini não manda Retry-After: o motivo e o prazo vêm no corpo da resposta (conferido em 01/01/2027)."""
    try:
        detalhes = json.loads(erro.read().decode("utf-8", "replace"))["error"].get("details") or []
        do_dia = any("PerDay" in str(v.get("quotaId")) for d in detalhes for v in d.get("violations") or [])
        prazos = [float(str(d["retryDelay"]).rstrip("s")) for d in detalhes if d.get("retryDelay")]
        espera = max(prazos) if prazos else None
        return do_dia or (espera or 0) > ESPERA_MAXIMA_COTA, espera
    except Exception:
        return False, None


def _http_json(url, chave, corpo=None, timeout=120, tentativas=3):
    """Faz requisição JSON com retentativas e backoff para erros transitórios (429/5xx/rede)."""
    payload = None if corpo is None else json.dumps(corpo).encode("utf-8")
    transitorios = {429, 500, 502, 503, 504}
    for tentativa in range(tentativas):
        req = urllib.request.Request(
            url, data=payload,
            headers={"x-goog-api-key": chave, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code not in transitorios or tentativa == tentativas - 1:
                raise
            retry_after = e.headers.get("Retry-After") if e.headers else None
            espera = 5 * (2 ** tentativa) + random.uniform(0, 2)
            if retry_after and retry_after.isdigit():
                espera = min(60.0, max(espera, float(retry_after)))
            if e.code == 429:
                do_dia, prazo = _recusa_por_cota(e)
                if do_dia:                       # a cota do dia acabou, mas o Gemini às vezes ainda atende na repetição: tentar já, sem esperar
                    espera = 2.0
                elif prazo and prazo + 1 > espera and _espera_cota["resta"] > 0:
                    espera = min(ESPERA_MAXIMA_COTA, prazo + 1)
                    _espera_cota["resta"] -= espera
            log(f"  -> API retornou HTTP {e.code}{' (cota do dia deste modelo)' if e.code == 429 and do_dia else ''}; tentando novamente em {espera:.0f}s...")
            time.sleep(espera)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if tentativa == tentativas - 1:
                raise
            espera = 5 * (2 ** tentativa) + random.uniform(0, 2)
            log(f"  -> falha de rede/tempo limite ({str(e)[:80]}); tentando novamente em {espera:.0f}s...")
            time.sleep(espera)


def _parse_json(texto):
    """Remove cercas markdown eventuais e converte texto em objeto JSON."""
    limpo = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    return json.loads(limpo)


def _versao(nome):
    m = re.search(r"(\d+(?:\.\d+)*)", nome)
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def modelos_de_texto(chave):
    """Modelos de texto na ordem de tentativa. Com MODELO_TEXTO definido, ele vai primeiro e os demais ficam de
    reserva, para uma queda desse modelo (como o erro 503) não impedir a publicação."""
    forcado = (os.getenv("MODELO_TEXTO") or "").replace("models/", "").strip()
    lista = _modelos_automaticos(chave)
    if forcado:
        return [forcado] + [m for m in lista if m != forcado]
    return lista


PRAZO_DE_APOIO = 10 * 60      # segundos para o Gemini ajudar numa etapa que tem reserva sem ele (cenas e trecho do Short)
PRAZO_DA_MENSAGEM = 20 * 60   # segundos tentando escrever a mensagem; depois disso a rodada falha com aviso, em vez de ser derrubada calada
APOIO_ATE = 40 * 60           # minuto da rodada a partir do qual essas etapas já seguem direto com a reserva
_COMECO = time.monotonic()
_lista_de_modelos = []        # a lista que o Gemini devolveu, consultada uma vez por rodada


def _tempo_esgotado(erro):
    return isinstance(erro, TimeoutError) or isinstance(getattr(erro, "reason", None), TimeoutError)


def modelos_no_prazo(chave, segundos, ate=None):
    """Os mesmos modelos, na mesma ordem, mas não começa outro depois do prazo (nem depois do minuto 'ate' da rodada).

    A rodada inteira tem 100 minutos. Com o Gemini aceitando o pedido e não respondendo, cada modelo segurava a etapa por vários
    minutos, e a soma passava disso: o GitHub derrubaria a publicação no meio."""
    fim = time.monotonic() + segundos
    if ate is not None:
        fim = min(fim, _COMECO + ate)
    for modelo in modelos_de_texto(chave):
        if time.monotonic() >= fim:
            log("Aviso: o prazo do Gemini nesta etapa acabou; parei de tentar.")
            return
        yield modelo


def _modelos_automaticos(chave):
    return list(_lista_de_modelos) or _consultar_modelos(chave)


def _consultar_modelos(chave):
    """Lista os modelos de texto disponíveis para a chave: os Flash primeiro e os Flash Lite como reserva.

    No plano grátis cada Flash atende 20 pedidos por dia, somando vídeo, blog e ensaios, e zera às 5h de Brasília; os Pro não têm
    cota grátis nenhuma, e por isso saíram da lista. Os Lite têm cota própria (conferido em 01/01/2027)."""
    reserva = ["gemini-flash-latest", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-flash-lite-latest"]
    try:
        dados = _http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", chave, timeout=30, tentativas=2)
    except Exception as e:
        log(f"Aviso: não consegui listar os modelos ({str(e)[:120]}); tentando nomes padrão.")
        return reserva
    evitar = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "learnlm")
    flash, lite = [], []
    for m in dados.get("models", []):
        n = m["name"].replace("models/", "")
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and n.startswith("gemini") and not any(x in n for x in evitar)):
            if "flash" in n:
                (lite if "lite" in n else flash).append(n)
    flash.sort(key=lambda n: tuple(-x for x in _versao(n)))
    lite.sort(key=lambda n: ("preview" in n, tuple(-x for x in _versao(n))))
    selecionados = flash[:5] + lite[:2]
    if not selecionados:
        log("Aviso: a lista de modelos não trouxe nenhum Gemini de texto; tentando nomes padrão.")
        return reserva
    _lista_de_modelos[:] = selecionados
    return selecionados


def _limpar(texto):
    """Tira travessões, asteriscos e espaços sobrando que denunciam texto de IA."""
    texto = re.sub(r"\s*[—–]\s*", ", ", str(texto))
    texto = texto.replace("*", "").replace("#", "")
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    return re.sub(r"\s{2,}", " ", texto).strip()


def _validar_mensagem(m):
    paragrafos = [titulos.limpar_texto(_limpar(p)) for p in m.get("paragrafos", []) if _limpar(p)]
    titulo = _limpar(m.get("titulo", ""))
    titulo = titulos.limpar_titulo(titulo) if titulo else ""
    if any(titulos.VETADA.search(p) for p in paragrafos):
        raise ValueError("a mensagem usa a palavra vetada pelo proprietário")
    referencia = _limpar(m.get("referencia", ""))
    if not (titulo and referencia and 5 <= len(paragrafos) <= 10):
        raise ValueError("mensagem incompleta")
    buscas = [_limpar(b) for b in (m.get("buscas") or []) if isinstance(b, str) and _limpar(b)][:12]
    return {"titulo": titulo[:95], "referencia": referencia, "paragrafos": paragrafos, "buscas": buscas}


def _chamar_json(modelo, chave, prompt, temperatura):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    resp = _http_json(url, chave, {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": temperatura},
    }, tentativas=2)
    texto = resp["candidates"][0]["content"]["parts"][0]["text"]
    return _validar_mensagem(_parse_json(texto))


FORMATO_JSON = (
    'Responda APENAS com JSON neste formato: {"titulo": "até 70 caracteres, que desperte '
    'curiosidade sem prometer o que o vídeo não entrega", "referencia": "Livro capítulo:versículos", '
    '"paragrafos": ["...", "..."], "buscas": ["...", "..."]}. O campo "buscas" tem um termo para cada '
    'parágrafo, na mesma ordem, para procurar vídeos de fundo (veja as regras acima).'
)


def prompt_rascunho(tema, ja_usados):
    evitar = "\n".join(f"- {t}" for t in ja_usados) or "- (nenhum ainda)"
    return (
        "Você é um pastor e conselheiro brasileiro gravando uma mensagem curta para um canal que une fé e saúde emocional. "
        "O objetivo é confrontar comportamentos automáticos e 'pontos cegos' do caráter, apontando a cura em Cristo.\n\n"
        f"Tema de hoje (foque na intersecção entre fé e emoções): {tema}.\n\n"
        "Como construir a mensagem:\n"
        "- O título e a primeira frase devem ser um soco no estômago: use perguntas diretas ('Por que você...') ou comandos "
        "('Pare de...') que exponham uma contradição entre o que a pessoa vive e o que a Bíblia ensina sobre emoções e caráter.\n"
        "- Priorize temas de fricção social e emocional: inveja do sucesso alheio, o peso de ser perfeito, tratar mal quem está perto, "
        "o cansaço de fingir força ou a necessidade de controle.\n"
        "- Use um texto bíblico real como espelho da alma e CITE a passagem dentro da própria fala, logo no começo, escrita como "
        "'Livro capítulo:versículos' (ex: Lucas 18:9-14), explicando em poucas frases o contexto: quem fala, com quem e por quê. "
        "Mostre como Jesus lidava com essas pressões ou o que Ele diz sobre o coração, sempre ligado ao tema de hoje.\n"
        "- Dê vida ao tema com uma parábola curta ou um caso imaginado, de gente comum em uma situação do dia a dia "
        "(família, trabalho, igreja, vizinhança) que exemplifique o tema. Apresente como imaginação, com expressões como "
        "'Imagine um homem chamado...' ou 'Pense numa mulher que...'. Nunca diga que aconteceu de verdade, nem use 'conheci', "
        "'um irmão me contou' ou 'uma pesquisa mostra'. Depois do caso, volte à passagem e mostre onde o texto toca a história.\n"
        "- Confronte o ego com firmeza, mas aponte para a Graça. A mudança vem pelo arrependimento e dependência de Deus, não por esforço humano.\n"
        "- O passo prático deve ser uma ação emocional ou relacional imediata (pedir perdão, confessar um sentimento, abrir mão do controle).\n"
        "- Termine com uma pergunta que ecoe na mente do ouvinte, sem resumir.\n\n"
        "Limites:\n"
        "- Sem promessas de prosperidade, cura mágica ou pânico. Sem política ou ataques a denominações.\n"
        "- Versículos: apenas reais. Se houver dúvida, parafraseie sem aspas e cite a referência.\n"
        "- O caso imaginado não pode trazer dados, estatísticas ou fatos históricos inventados, nem pessoas reais.\n"
        "- Nunca use a palavra 'piloto', nem em 'piloto automático'.\n"
        "- Estilo: Oral, direto, frases curtas, sem enrolação, sem hashtags, sem emojis.\n\n"
        "Vídeos de fundo (campo \"buscas\"): para CADA parágrafo, um termo em INGLÊS de 2 a 4 palavras que reflita a "
        "emoção ou o cenário (ex: 'frustrated person', 'mirror reflection', 'walking alone rain', 'sunset cross').\n\n"
        "Tamanho: de 6 a 8 parágrafos curtos, de 250 a 350 palavras no total.\n\n"
        f"Já publicados no canal (não repita tema nem passagem):\n{evitar}\n\n" + FORMATO_JSON
    )


def prompt_humanizar(rascunho):
    return (
        "Abaixo está o rascunho de uma pregação curta, que será narrada em vídeo. Reescreva para soar como um "
        "pastor falando de verdade: mais direto, sem rodeios, com frases curtas, cortando repetições e "
        "frases prontas. Mantenha a firmeza do confronto, a graça, a esperança, o texto bíblico citado no começo "
        "com a referência escrita como 'Livro capítulo:versículos', o passo prático e a parábola ou o caso imaginado, "
        "que deve continuar dito como imaginação, nunca como fato real. Não suavize a mensagem, não acrescente ameaça "
        "e não invente fatos, citações, versículos nem outras histórias. Sem travessão, sem listas, sem emojis, sem resumo no final, com perguntas "
        "diretas ao ouvinte, de 6 a 8 parágrafos curtos. Mantenha o campo \"buscas\" com um termo em inglês "
        "para cada parágrafo, na mesma ordem.\n\n"
        f"Rascunho:\n{json.dumps(rascunho, ensure_ascii=False)}\n\n" + FORMATO_JSON
    )


def mensagem_do_muse(serie):
    """Roteiro do Muse para hoje (estrategia/roteiros/), palavra por palavra. None se não houver ou não passar na validação."""
    try:
        import planejamento
        r = planejamento.roteiro_do_dia(serie)
        if not r:
            return None
        m = _validar_muse(r)
        log(f"Roteiro do Muse ({r['arquivo']}): {m['titulo']}")
        return m
    except Exception as e:
        log(f"  -> roteiro do Muse não pôde ser usado ({str(e)[:140]}); o Gemini escreve hoje.")
        return None


def _validar_muse(r):
    paragrafos = [titulos.limpar_texto(_limpar(p)) for p in r["paragrafos"] if _limpar(p)]
    titulo = titulos.limpar_titulo(_limpar(r["titulo"]))[:95]
    if not titulo or len(paragrafos) < 3:
        raise ValueError("roteiro incompleto")
    return {"titulo": titulo, "referencia": "Mentes Inspiradoras", "paragrafos": paragrafos,
            "buscas": list(BUSCAS_MUSE), "muse": True}


def gerar_mensagem(ja_usados):
    grupo, temas = grupo_do_turno()
    serie = "salvacao" if temas is TEMAS_SALVACAO else "emocoes"
    muse = mensagem_do_muse(serie)
    if muse:
        return muse
    chave = _chave_gemini()
    planejado = None
    try:
        import planejamento   # calendário editorial (estrategia/calendario.json); falhou? segue o rodízio
        planejado = planejamento.tema_planejado(serie)
    except Exception:
        pass
    tema = planejado or tema_do_rodizio(temas)
    foco = FOCO_SALVACAO if temas is TEMAS_SALVACAO else ""
    log(f"Série: {grupo}. Tema {'do calendário editorial' if planejado else 'do rodízio'}: {tema}")
    ultimo = None
    for modelo in modelos_no_prazo(chave, PRAZO_DA_MENSAGEM):
        for tentativa in (1, 2):
            try:
                log(f"Escrevendo a mensagem com {modelo} (tentativa {tentativa})...")
                rascunho = _chamar_json(modelo, chave, prompt_rascunho(tema, ja_usados) + foco, 0.9)
                try:
                    log("Humanizando o texto...")
                    final = _chamar_json(modelo, chave, prompt_humanizar(rascunho), 0.8)
                    final["buscas"] = final["buscas"] or rascunho["buscas"]
                    return final
                except Exception as e:
                    log(f"  -> humanização falhou ({str(e)[:100]}); usando o rascunho.")
                    return rascunho
            except Exception as e:
                ultimo = e
                log(f"  -> falhou: {str(e)[:160]}")
                if _tempo_esgotado(e):      # modelo travado: o próximo tem mais chance do que ele de novo
                    break
                time.sleep(2)
    raise RuntimeError(f"Não consegui gerar a mensagem com a IA: {ultimo}")


# --------------------------------------------------------------------------
# Vídeos de fundo (Pixabay e, opcionalmente, Pexels)
# --------------------------------------------------------------------------

# A busca do Pixabay é frouxa: "woman praying" trazia louva-a-deus (praying mantis). Vídeo com estas etiquetas, sem ter sido pedido,
# não entra: é outro assunto, ou é escuro e sombrio (o revisor reprova e, sem ele, iria ao ar). Palavras sem o "s" do plural.
FORA_DO_TEMA = set("""
    manti insect bug spider arthropod frog toad amphibian reptile snake lizard elephant cow cattle goat pig monkey macaque baboon primate
    kangaroo marsupial rhinocero rhino mammal predator wildlife zoo animal pet dog puppy cat kitten
    silhouette night dark darkness storm stormy thunderstorm tornado twister lightning horror creepy gloomy depression depressed lonely
    loneliness abandoned ruin rubble debri decay cemetery cigarette smoking gun weapon war soldier
    bikini swimwear swimsuit lingerie sexy erotic workout cardio hiit fitnes fitness gym yoga skateboard skateboarding
    bean espresso cocktail wine beer alcohol party nightclub
    mask pandemic epidemic covid lipstick makeup salon smartphone programmer bacon meat frying pancake banana soccer football stadium amusement rollercoaster fairground pool
    chess poker casino christma santa halloween buddha buddhist buddhism hindu hinduism mosque islam greenscreen chroma
""".split())
BICHO_DA_BIBLIA = {"sheep", "lamb", "dove", "bird", "sparrow", "eagle", "lion", "donkey", "horse", "camel", "deer", "fish", "fishing", "rooster",
                   "shepherd", "flock"}


def _palavras(texto):
    """Palavras em minúsculas, sem o "s" do plural."""
    return {p[:-1] if p.endswith("s") and not p.endswith("ss") else p for p in re.findall(r"[a-z]+", str(texto or "").lower())}


def _combina(termo, etiquetas):
    """Quantas palavras da busca aparecem nas etiquetas do vídeo; -1 se ele é de outro assunto."""
    palavras = _palavras(str(etiquetas or "").lower().replace("green screen", "greenscreen"))
    pedido = _palavras(termo)
    estranhas = palavras & FORA_DO_TEMA
    if pedido & palavras & BICHO_DA_BIBLIA:      # ovelha, pomba ou leão pedidos pelo nome: a etiqueta "animals" não atrapalha
        estranhas = estranhas - {"animal", "wildlife", "mammal", "predator"}
    if estranhas and not pedido & estranhas:
        return -1
    return sum(any(q.startswith(p[:4]) for q in palavras) for p in pedido if len(p) > 2)


def _pixabay_candidatos(termo, chave, vertical=False):
    """Vídeos reais (não animações) em HD ou Full HD que combinam com o termo, os mais parecidos primeiro: [(id, link)]."""
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
        {"key": chave, "q": termo[:100], "video_type": "film", "per_page": 40, "min_width": 1280})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = json.loads(r.read().decode("utf-8"))
    candidatos = []
    pontos = {}
    for hit in dados.get("hits", []):
        combina = _combina(termo, hit.get("tags"))
        if hit.get("duration", 0) < 4 or combina < 0:
            continue
        pontos[f"pixabay:{hit['id']}"] = combina
        # Para o Short, o corte vertical usa a versão maior para não perder nitidez.
        # medium costuma ser 1920x1080; small, 1280x720
        for nome in (("large", "medium", "small") if vertical else ("medium", "small")):
            v = (hit.get("videos") or {}).get(nome) or {}
            if v.get("url") and v.get("width", 0) >= 1280 and v.get("width", 0) >= v.get("height", 0):
                candidatos.append((f"pixabay:{hit['id']}", v["url"]))
                break
    return sorted(candidatos, key=lambda c: -pontos[c[0]])      # empate: vale a ordem do Pixabay


def _candidatos_fundo(termo, vertical=False):
    """Procura vídeos de fundo nas fontes configuradas, na ordem Pixabay e depois Pexels. [] = nada serve; None = a busca deu erro."""
    erro = False
    for nome, funcao in (("PIXABAY_API_KEY", _pixabay_candidatos), ("PEXELS_API_KEY", _pexels_candidatos)):
        chave = os.getenv(nome)
        if not chave:
            continue
        try:
            achados = funcao(termo, chave, vertical)
            if achados:
                return achados
        except Exception as e:
            erro = True
            log(f"  -> busca ({nome.split('_')[0].title()}) falhou para '{termo}' ({str(e)[:100]})")
    return None if erro else []


def _pexels_candidatos(termo, chave, vertical=False):
    """Vídeos horizontais em Full HD que combinam com o termo: [(id, link)]."""
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": termo, "orientation": "portrait" if vertical else "landscape", "size": "medium",
         "per_page": 15})
    req = urllib.request.Request(url, headers={"Authorization": chave, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = json.loads(r.read().decode("utf-8"))
    candidatos = []
    for v in dados.get("videos", []):
        if v.get("duration", 0) < 4:
            continue
        arquivos = [f for f in v.get("video_files", [])
                    if f.get("file_type") == "video/mp4" and f.get("width")
                    and (720 if vertical else 1280) <= f["width"] <= (1440 if vertical else 1920)]
        if arquivos:
            melhor = min(arquivos, key=lambda f: abs(f["width"] - (1080 if vertical else 1920)))
            candidatos.append((f"pexels:{v['id']}", melhor["link"]))
    return candidatos


def baixar_clipe(termo, destino, usados, cache, vertical=False):
    """Baixa um vídeo de fundo para o termo, sem repetir vídeos já usados. Devolve True/False."""
    try:
        livres = []
        for busca in [termo] + random.sample(BUSCAS_MUSE, 4):       # acabou o que serve neste termo: um fundo claro de outro
            if busca not in cache:
                achados = _candidatos_fundo(busca, vertical)
                if achados is None:             # falha passageira: o próximo trecho tenta de novo, até 6 vezes no vídeo todo
                    cache["_erros"] = cache.get("_erros", 0) + 1
                    if cache["_erros"] <= 6:
                        break
                cache[busca] = achados or []
            livres = [c for c in cache[busca] if c[0] not in usados]
            if livres:
                break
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


# --------------------------------------------------------------------------
# Vídeo
# --------------------------------------------------------------------------

def fonte(tamanho):
    for caminho in (BASE / "fontes" / "texto" / "Montserrat-Bold.ttf",      # a mesma família da legenda falada
                    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                    "C:/Windows/Fonts/georgiab.ttf"):
        if Path(caminho).exists():
            return ImageFont.truetype(str(caminho), tamanho)
    raise FileNotFoundError("Fonte não encontrada (instale fonts-dejavu-core).")


def _narrar_azure(texto, destino, voz=None, velocidade=None, tom=None):
    """Sintetiza áudio MP3 via endpoint REST do Azure AI Speech com SSML."""
    chave = os.getenv("AZURE_SPEECH_KEY")
    regiao = os.getenv("AZURE_SPEECH_REGION")
    if not (chave and regiao):
        raise RuntimeError("AZURE_SPEECH_KEY ou AZURE_SPEECH_REGION não definida.")
    url = f"https://{regiao}.tts.speech.microsoft.com/cognitiveservices/v1"
    ssml = (
        "<speak version='1.0' xml:lang='pt-BR'>"
        f"<voice xml:lang='pt-BR' name='{voz or VOZ}'>"
        f"<prosody rate='{velocidade or VOZ_AZURE_VELOCIDADE}' pitch='{tom or VOZ_AZURE_TOM}'>"
        f"{saxutils.escape(texto)}"
        "</prosody></voice></speak>"
    ).encode("utf-8")
    transitorios = {429, 500, 502, 503, 504}
    for tentativa in (1, 2):
        req = urllib.request.Request(
            url,
            data=ssml,
            headers={
                "Ocp-Apim-Subscription-Key": chave,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "audio-24khz-160kbitrate-mono-mp3",
                "User-Agent": "AgentTube",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                Path(destino).write_bytes(r.read())
            return
        except urllib.error.HTTPError as e:
            if e.code not in transitorios or tentativa == 2:
                raise
            time.sleep(2 * tentativa)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if tentativa == 2:
                raise
            time.sleep(2 * tentativa)


async def _narrar_edge(texto, destino, voz):
    await edge_tts.Communicate(texto, voz, rate=VOZ_VELOCIDADE, pitch=VOZ_TOM).save(str(destino))


def _audio_ok(destino):
    return Path(destino).exists() and Path(destino).stat().st_size > 1000


def _tratar_voz(destino):
    """Aplica o tratamento de estúdio (graves quentes, compressão leve, eco curto). Se falhar, mantém o áudio original."""
    bruto = Path(str(destino) + ".bruto.mp3")
    try:
        Path(destino).replace(bruto)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(bruto), "-af", FILTRO_VOZ,
                        "-ar", "44100", "-b:a", "128k", str(destino)], check=True)
        if not _audio_ok(destino):
            raise RuntimeError("áudio tratado vazio")
        bruto.unlink()
    except Exception as e:
        log(f"  -> tratamento de voz falhou ({str(e)[:100]}); usando áudio sem tratamento.")
        if bruto.exists():
            bruto.replace(destino)


def narrar(texto, destino, muse=False):
    """Narra com Azure AI Speech (pt-BR-DonatoNeural, ou a voz do Muse nos episódios dele);
    se falhar, cai para edge-tts e depois gTTS.

    Pelo Speech SDK, guarda o momento de cada palavra para a legenda sincronizada.
    """
    texto = leitura_biblica.para_a_voz(texto)  # "Lucas 18:9-14" vira "capítulo 18, versículos 9 ao 14"
    voz_azure, vel_azure, tom_azure = (VOZ_MUSE, VOZ_MUSE_VELOCIDADE, VOZ_MUSE_TOM) if muse else (VOZ, VOZ_AZURE_VELOCIDADE, VOZ_AZURE_TOM)
    reserva = (VOZ_MUSE,) + tuple(v for v in VOZ_EDGE_RESERVA if v != VOZ_MUSE) if muse else VOZ_EDGE_RESERVA
    legendas.TEMPOS.pop(str(destino), None)
    for tentativa in (1, 2):
        try:
            legendas.sintetizar(texto, destino, voz_azure, vel_azure, tom_azure)
            if _audio_ok(destino):
                if VOZ_TRATAR:
                    _tratar_voz(destino)
                return
        except Exception as e:
            log(f"  -> legenda sincronizada indisponível ({str(e)[:140]}).")
            if isinstance(e, ImportError) or tentativa == 2:
                break
            time.sleep(5)
    legendas.TEMPOS.pop(str(destino), None)
    try:
        _narrar_azure(texto, destino, voz_azure, vel_azure, tom_azure)
        if _audio_ok(destino):
            if VOZ_TRATAR:
                _tratar_voz(destino)
            return
    except Exception as e:
        log(f"  -> Azure Speech ({voz_azure}) indisponível ({str(e)[:120]}); tentando edge-tts.")
    for voz in reserva:
        for tentativa in (1, 2):
            try:
                asyncio.run(_narrar_edge(texto, destino, voz))
                if _audio_ok(destino):
                    if VOZ_TRATAR:
                        _tratar_voz(destino)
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
    raise RuntimeError("Nenhum provedor de voz funcionou (Azure, edge-tts e gTTS).")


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
        log("AVISO: PIXABAY_API_KEY ausente; o vídeo sairá com fundo estático. "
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


def criar_fundo_estatico(destino, tamanho=(1920, 1080)):
    Image.new("RGB", tamanho, (20, 44, 78)).save(destino)


def _sombra(img, topo, base, forca):
    """Sombra que nasce do nada e cresce até embaixo, só atrás da legenda. O resto da imagem fica com a cor e a luz que tem."""
    degrade = Image.new("L", (1, base - topo))
    for y in range(base - topo):
        degrade.putpixel((0, y), int(forca * min(1.0, 1.6 * y / (base - topo))))
    camada = Image.new("RGBA", (img.width, base - topo), (0, 0, 0, 255))
    camada.putalpha(degrade.resize((img.width, base - topo)))
    img.alpha_composite(camada, (0, topo))


def _passagem(img, rodape, centro, corpo, util):
    """A passagem bíblica numa etiqueta escura de cantos redondos, sempre legível e discreta."""
    menor = corpo * 0.75
    while corpo > menor and fonte(corpo).getlength(rodape) > util:
        corpo -= 2
    linhas = [rodape]
    if fonte(corpo).getlength(rodape) > util:      # muitas passagens: duas ou mais por linha, em vez de letra miúda
        linhas = []
        for parte in (p.strip() for p in rodape.split(";")):
            if linhas and fonte(corpo).getlength(f"{linhas[-1]}; {parte}") <= util:
                linhas[-1] += f"; {parte}"
            else:
                linhas.append(parte)
    passo = corpo * 1.35
    meia = max(fonte(corpo).getlength(l) for l in linhas) / 2 + corpo * 0.8
    alta = corpo * 0.95 + passo * (len(linhas) - 1) / 2
    etiqueta = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(etiqueta).rounded_rectangle((centro[0] - meia, centro[1] - alta, centro[0] + meia, centro[1] + alta),
                                               radius=corpo * 0.95, fill=(12, 14, 20, 165))
    img.alpha_composite(etiqueta)
    d = ImageDraw.Draw(img)
    for i, linha in enumerate(linhas):
        d.text((centro[0], centro[1] + (i - (len(linhas) - 1) / 2) * passo), linha, font=fonte(corpo), fill=(255, 215, 120, 255), anchor="mm")


def criar_tela(texto, rodape, destino, centro=960):
    """Camada transparente do vídeo deitado: imagem limpa, sombra só atrás da legenda e a passagem numa etiqueta."""
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    _sombra(img, 690, 1080, 150)
    if texto:
        ImageDraw.Draw(img).multiline_text((960, 870), textwrap.fill(texto, width=56), font=fonte(46),
                                           fill=(255, 255, 255, 255), anchor="mm", align="center", spacing=18,
                                           stroke_width=3, stroke_fill=(0, 0, 0, 255))
    if rodape:
        _passagem(img, rodape, (centro, 1022), 32, 1500 if centro == 960 else 1000)
    img.save(destino)


def criar_tela_short(texto, rodape, destino):
    """Mesma identidade do vídeo, em pé (1080x1920), com o texto longe dos botões do YouTube."""
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    _sombra(img, 980, 1920, 150)
    if texto:
        ImageDraw.Draw(img).multiline_text((540, 1220), textwrap.fill(texto, width=24), font=fonte(56),
                                           fill=(255, 255, 255, 255), anchor="mm", align="center", spacing=26,
                                           stroke_width=3, stroke_fill=(0, 0, 0, 255))
    if rodape:
        _passagem(img, rodape, (540, 1600 if len(texto) > 110 else 1500), 34, 860)
    img.save(destino)


def duracao_audio(caminho):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(caminho)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


LUZ_ALVO = 0.43      # claridade média desejada para o fundo (0 é preto, 1 é branco)
CORTE = {True: 3.0, False: 4.5}      # segundos até o enquadramento mudar, no vídeo em pé e no deitado


def _clarear(tipo, caminho):
    """Quanto abrir a luz de um fundo escuro. Mede a claridade de um quadro; na dúvida, não mexe."""
    try:
        antes = ["-ss", "1"] if tipo == "video" else []
        r = subprocess.run(["ffmpeg", "-loglevel", "error", *antes, "-i", str(caminho), "-frames:v", "1", "-vf",
                            "scale=48:48,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True, timeout=60)
        media = sum(r.stdout) / len(r.stdout) / 255
        return round(min(1.3, max(1.0, math.log(max(0.02, media)) / math.log(LUZ_ALVO))), 2)
    except Exception:
        return 1.0


def renderizar_parte(fundo, overlay, audio, destino, tamanho=(1920, 1080), avatar=None):
    """Une fundo (vídeo em loop ou imagem), texto e narração. A troca de cena é corte seco: antes a tela ia a preto toda vez."""
    dur = duracao_audio(audio)
    tipo, caminho = fundo
    if tipo == "arte":
        entrada = ["-i", str(caminho)]
    elif tipo == "video":
        entrada = ["-stream_loop", "-1", "-i", str(caminho)]
    else:
        entrada = ["-loop", "1", "-framerate", "30", "-i", str(caminho)]
    larg, alt = tamanho
    base = f"scale={larg}:{alt}:force_original_aspect_ratio=increase,crop={larg}:{alt},fps=30,setsar=1"
    if tipo == "arte":
        numero = int(re.sub(r"\D", "", Path(destino).stem) or 0)
        base = arte.movimento(numero, dur, larg, alt, CORTE[alt > larg])
    elif tipo == "video":
        base += "," + arte.reenquadrar(dur, larg, alt, CORTE[alt > larg])
    if tipo in ("arte", "video"):      # cor viva e luz aberta; antes o vídeo real saía escurecido e sem cor
        base += f",eq=gamma={_clarear(tipo, caminho)}:saturation=1.12:contrast=1.06"
    legenda = Path(destino).with_suffix(".ass")
    falada = ""
    if legendas.ass(audio, legenda, tamanho, avatar_longo.RESERVA_DIREITA if avatar else 0):
        falada = legendas.filtro(legenda) + ","
    filtro = (
        f"[0:v]{base}[bg];"
        f"[bg][1:v]overlay=0:0,{falada}format=yuv420p[v]"
    )
    extra = []
    if avatar:      # (arquivo do clipe, segundo em que ele começa)
        filtro = (f"[0:v]{base}[bg];[bg][1:v]overlay=0:0[fundo];{avatar_longo.filtro(3, dur)};[com_avatar]{falada}format=yuv420p[v]")
        extra = ["-stream_loop", "-1", "-ss", f"{avatar[1]:.2f}", "-i", str(avatar[0])]
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *entrada,
         "-loop", "1", "-framerate", "30", "-i", str(overlay), "-i", str(audio), *extra,
         "-filter_complex", filtro, "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-t", f"{dur:.2f}", str(destino)],
        check=True)


LINHA_ORIGINAL = "Texto original: Mentes Inspiradoras."


def gravar_simbolo(video, lado=130, x=70, y=155, opacidade=0.8):
    """Grava o símbolo do canal no alto à esquerda do Short (e do Reel, que sai dele), longe da legenda e dos botões.
    Nos vídeos longos quem mostra a marca é o próprio YouTube. Se algo falhar, o vídeo segue sem o símbolo."""
    video = Path(video)
    tmp = video.with_suffix(".simbolo.mp4")
    try:
        dur = duracao_audio(video)
        filtro = (f"[1:v]scale={lado}:{lado},format=rgba,colorchannelmixer=aa={opacidade}[s];"
                  f"[0:v][s]overlay={x}:{y},format=yuv420p[v]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
                        "-i", str(Path(__file__).resolve().parent / "imagens" / "simbolo.png"),
                        "-filter_complex", filtro, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "20", "-c:a", "copy", str(tmp)], check=True, timeout=600)
        if abs(duracao_audio(tmp) - dur) > 0.5:
            raise RuntimeError("a duração mudou")
        tmp.replace(video)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        print(f"::warning::Símbolo do canal não gravado em {video.name} ({str(e)[:120]}); seguindo sem ele.", flush=True)
    return video


# A abertura fica só visual e curta: o vídeo começa direto na mensagem. O convite vem no final.
ABERTURA_SEGUNDOS = 3.0
TEXTO_FINAL = ("Que Deus abençoe você. Se esta mensagem tocou o seu coração, inscreva-se no canal "
               "Mentes Inspiradoras e compartilhe com alguém que precisa ouvir isso.")
HASHTAGS = "#fé #Jesus #Bíblia #MentesInspiradoras"
CHAMADA = "👉 Inscreva-se no canal Mentes Inspiradoras e compartilhe esta mensagem com quem precisa."


SITE = "📖 Textos e estudos bíblicos para ler ou ouvir: https://mentesinspiradoras.com.br"
AVISO_VOZ = "Narração em voz sintética."


def _abertura(m, limite=220):
    """Primeiras frases da mensagem, inteiras, para abrir a descrição do Short."""
    saida, p0 = "", next((p for p in m.get("paragrafos") or [] if not p.lstrip().startswith("[")), "")
    for frase in re.split(r"(?<=[.!?])\s+", " ".join(re.sub(r"\[[^\]]*\]", " ", p0).split())):
        if saida and len(saida) + len(frase) + 1 > limite:
            break
        saida = f"{saida} {frase}".strip()
    return saida if len(saida) <= limite * 2 else ""


def montar_descricao(m, corpo, link_completo=None, credito=""):
    """As primeiras linhas são as que aparecem na busca e antes do 'mais': dizem do que trata a mensagem, com a passagem.
    O título não se repete, porque já aparece logo acima."""
    if corpo.startswith(AVISO_VOZ):
        abertura = _abertura(m) or m["titulo"]
    else:
        abertura, _, corpo = corpo.partition("\n\n")
    topo = f"{abertura}\n\n{m['referencia']}\n\n{CHAMADA}\n{SITE}"
    if link_completo:
        topo += f"\n\nMensagem completa: {link_completo}"
    fim = (f"{credito}\n\n" if credito else "") + f"{LINHA_ORIGINAL}\n\n{HASHTAGS}"
    # se passar do limite, quem encurta é o texto da mensagem. Os avisos, a marca do episódio (que a trava contra repetição lê)
    # e o crédito da música (que a licença exige) ficam inteiros.
    passou = len(topo) + len(corpo) + len(fim) + 4 - 4750
    if credito and passou > 0 and AVISO_VOZ in corpo:
        texto, avisos = corpo[:corpo.rindex(AVISO_VOZ)].rstrip(), corpo[corpo.rindex(AVISO_VOZ):]
        corpo = f"{texto[:max(0, len(texto) - passou - 1)].rstrip()}…\n\n{avisos}"
    return f"{topo}\n\n{corpo}\n\n{fim}"


def preparar_intro(destino, nome="inicio.mp4", texto=None, limite=None, voz_pronta=None):
    """Padroniza inicio.mp4 / final.mp4 (1920x1080, 30 fps). Com 'texto', narra com a mesma voz
    do restante do vídeo por cima da imagem (a imagem estende se a fala for maior que o vídeo)."""
    origem = Path(__file__).resolve().parent / nome
    if not origem.exists():
        log(f"{nome} não encontrado na raiz do repositório; vídeo seguirá sem ele.")
        return None
    try:
        vf = ("scale=1920:1080:force_original_aspect_ratio=decrease,"
              "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1")
        saida = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-ar", "48000", "-ac", "2", str(destino)]
        if texto:
            voz = Path(str(destino) + ".mp3")
            if voz_pronta:      # episódio do Muse com a fala final já gravada
                shutil.copy(voz_pronta, voz)
            else:
                narrar(texto, voz)
            dur_voz = duracao_audio(voz)
            dur_video = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                 str(origem)], capture_output=True, text=True, check=True).stdout.strip())
            total = max(dur_video, dur_voz + 0.9)
            extra = max(0.0, total - dur_video)
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem), "-i", str(voz),
                 "-filter_complex",
                 f"[0:v]{vf},tpad=stop_mode=clone:stop_duration={extra + 0.1:.2f},format=yuv420p[v];"
                 "[1:a]adelay=400|400,apad[a]",
                 "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}", *saida], check=True)
            return destino
        tem_audio = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type",
             "-of", "csv=p=0", str(origem)], capture_output=True, text=True).stdout.strip() != ""
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem)]
        if not tem_audio:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest"]
        if limite:
            vf += f",fade=t=out:st={max(0.0, limite - 0.6):.2f}:d=0.6"
            saida = ["-t", f"{limite:.2f}", *saida]
        cmd += ["-vf", vf, "-map", "0:v", "-map", "0:a" if tem_audio else "1:a", *saida]
        subprocess.run(cmd, check=True)
        return destino
    except Exception as e:
        log(f"Falha ao preparar {nome} ({str(e)[:120]}); seguindo sem ele.")
        return None


def escolher_destaque(m):
    """A IA diz onde o Short começa e dá um título. Se falhar, começa no primeiro parágrafo."""
    paragrafos = "\n".join(f"{i}: {p}" for i, p in enumerate(m["paragrafos"]))
    prompt = (f"{INSTRUCAO_DESTAQUE}\n\nCrie também um título de até 70 caracteres, sem prometer o que o "
              'trecho não entrega. Responda só com JSON: {"inicio": 0, "titulo": "..."}\n\n'
              f"Título do vídeo: {m['titulo']}\nParágrafos numerados:\n{paragrafos}")
    try:
        chave = _chave_gemini()
        for modelo in modelos_no_prazo(chave, PRAZO_DE_APOIO, APOIO_ATE):
            try:
                resp = _http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}}, tentativas=2)
                r = _parse_json(resp["candidates"][0]["content"]["parts"][0]["text"])
                inicio = int(r["inicio"])
                if 0 <= inicio < len(m["paragrafos"]):
                    return inicio, _limpar(r.get("titulo", "")) or m["titulo"]
            except Exception as e:
                log(f"  -> escolha do trecho falhou com {modelo} ({str(e)[:100]})")
    except Exception as e:
        log(f"  -> escolha do trecho falhou ({str(e)[:100]})")
    return 0, m["titulo"]


def _frases(m):
    """Frases do roteiro, na ordem, cada uma com o número do parágrafo de origem."""
    return [(pi, f.strip()) for pi, par in enumerate(m["paragrafos"]) for f in re.split(r"(?<=[.!?])\s+", par.strip()) if f.strip()]


def _tamanho(frases, inicio, fim):
    return sum(len(t) + 1 for _, t in frases[inicio:fim + 1])


def _janela_reserva(frases):
    """Sem a IA: começa numa pergunta, se houver, e vai até completar o tamanho."""
    minimo, maximo = LETRAS_CURTO
    melhor = None
    for i, (_, t) in enumerate(frases):
        for f in range(i, len(frases)):
            n = _tamanho(frases, i, f)
            if n > maximo:
                break
            if n >= minimo:
                nota = (t.endswith("?"), not re.match(r"(?i)(mas|e|então|por isso|ele|ela|isso|porque)\b", t), not frases[f][1].endswith("?"), -i)
                if melhor is None or nota > melhor[0]:
                    melhor = (nota, i, f)
                break
    return (melhor[1], melhor[2]) if melhor else (0, 0)


def escolher_curto(m):
    """Escolhe frases seguidas do próprio roteiro, sem reescrever nada. Devolve ([(parágrafo, trecho)], título)."""
    frases = _frases(m)
    escolha, titulo = None, m["titulo"]
    minimo, maximo = LETRAS_CURTO
    prompt = (f"{INSTRUCAO_CURTO}\n\nA soma das frases escolhidas deve ter de {minimo} a {maximo} caracteres; o tamanho de cada uma está entre "
              "parênteses. Crie também um título de até 60 caracteres, sem prometer o que o trecho não entrega. "
              "Em \"fortes\", copie do trecho escolhido, sem contar a primeira frase, 2 ou 3 palavras soltas que carregam o sentido da mensagem "
              "(substantivos ou verbos com peso, de frases diferentes). "
              'Responda só com JSON: {"inicio": 0, "fim": 2, "titulo": "...", "fortes": ["...", "..."]}\n\n'
              f"Título do vídeo: {m['titulo']}\nFrases numeradas:\n" + "\n".join(f"{i} ({len(t)}): {t}" for i, (_, t) in enumerate(frases)))
    try:
        chave = _chave_gemini()
        for modelo in modelos_no_prazo(chave, PRAZO_DE_APOIO, APOIO_ATE):
            try:
                resp = _http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0.5}}, tentativas=2)
                r = _parse_json(resp["candidates"][0]["content"]["parts"][0]["text"])
                i, f = int(r["inicio"]), int(r["fim"])
                if not 0 <= i <= f < len(frases):
                    raise ValueError("frases fora do roteiro")
                while f > i and _tamanho(frases, i, f) > maximo:
                    f -= 1
                while f + 1 < len(frases) and _tamanho(frases, i, f) < minimo and _tamanho(frases, i, f + 1) <= maximo:
                    f += 1
                if not minimo * 0.7 <= _tamanho(frases, i, f) <= maximo:
                    raise ValueError(f"trecho com {_tamanho(frases, i, f)} caracteres")
                escolha, titulo = (i, f), _limpar(r.get("titulo", "")) or m["titulo"]
                m["fortes"] = r["fortes"] if isinstance(r.get("fortes"), list) else []
                break
            except Exception as e:
                log(f"  -> escolha do trecho curto falhou com {modelo} ({str(e)[:100]})")
    except Exception as e:
        log(f"  -> escolha do trecho curto falhou ({str(e)[:100]})")
    i, f = escolha or _janela_reserva(frases)
    por_paragrafo = {}
    for pi, t in frases[i:f + 1]:
        por_paragrafo[pi] = f"{por_paragrafo.get(pi, '')} {t}".strip()
    return [(pi, parte) for pi, texto in por_paragrafo.items() for parte in dividir(texto, 90)], titulo


RESERVAS_CURTO = 7      # fundos a mais que o Short pede ao revisor: o que passar evita imagem repetida


def _fundos_de_reserva(texto, buscas, usados, cache):
    """Vídeos reais claros e calmos para o Short não repetir imagem. Não gastam a cota de imagens de IA."""
    termos = [t for t in dict.fromkeys(list(buscas) + random.sample(BUSCAS_MUSE, len(BUSCAS_MUSE))) if t]
    termos = termos[:2] + [t for t in termos[2:] if t in BUSCAS_MUSE]
    reservas, limite = [], time.monotonic() + 180
    for n, termo in enumerate(termos[:RESERVAS_CURTO]):
        if time.monotonic() > limite:
            break
        try:
            clipe = SAIDA / f"short_reserva{n:03}.mp4"
            if baixar_clipe(termo, clipe, usados, cache, vertical=True):
                reservas.append({"trecho": texto, "fundo": ("video", clipe), "reserva": True})
        except Exception as e:
            log(f"  -> sem fundo de reserva para '{termo}' ({str(e)[:80]})")
    return reservas


def gerar_short(m):
    """Monta o Short vertical, com menos de um minuto. Devolve (arquivo, título, fontes dos fundos)."""
    limite = DURACAO_MAX_SHORT
    if _um_longo_por_dia():
        trechos, titulo = escolher_curto(m)
        limite = DURACAO_MAX_CURTO
        log("Short curto: " + " ".join(t for _, t in trechos))
    else:
        inicio, titulo = escolher_destaque(m)
        trechos = [(pi, t) for pi, par in enumerate(m["paragrafos"]) if pi >= inicio for t in dividir(par)]
    buscas = m.get("buscas") or BUSCAS_PADRAO
    fundo_png = SAIDA / "short_fundo.png"
    criar_fundo_estatico(fundo_png, (1080, 1920))
    usados, cache = set(), {}
    cenas, total = [], 0.0
    for i, (pi, trecho) in enumerate(trechos):
        audio = SAIDA / f"short_voz{i:03}.mp3"
        narrar(trecho, audio, muse=bool(m.get("muse")))
        dur = duracao_audio(audio)
        if cenas and total + dur > limite:
            break
        cenas.append((pi, trecho, audio))
        total += dur
    # termina em fim de frase, para o Short não parar no meio do raciocínio
    while len(cenas) > 1 and not cenas[-1][1].rstrip().endswith((".", "?", "!")):
        cenas.pop()

    partes, itens = [], []
    for i, (pi, trecho, audio) in enumerate(cenas):
        overlay = SAIDA / f"short_tela{i:03}.png"
        criar_tela_short("" if legendas.tem(audio) else trecho, m["referencia"], overlay)
        fundo = ("imagem", fundo_png)
        clipe = SAIDA / f"short_clipe{i:03}.mp4"
        imagem = arte.gerar(trecho, buscas[pi % len(buscas)], SAIDA / f"short_cena{i:03}.png")
        if imagem:
            fundo = ("arte", imagem)
        elif baixar_clipe(buscas[pi % len(buscas)], clipe, usados, cache, vertical=True):
            fundo = ("video", clipe)
        itens.append({"trecho": trecho, "fundo": fundo, "overlay": overlay, "audio": audio})
    novo = _um_longo_por_dia() and os.getenv("MODELO_CURTO", "1") != "0" and all(legendas.tem(i["audio"]) for i in itens)
    reservas = _fundos_de_reserva(" ".join(i["trecho"] for i in itens), buscas, usados, cache) if novo else []
    revisor.revisar(sys.modules[__name__], itens + reservas, (1080, 1920), SAIDA, usados, cache, "short_")
    video = SAIDA / "short.mp4"
    if novo:
        try:      # letra gigante, imagens deslizando e pergunta no fim (pedido do proprietário, 01/01/2027)
            modelo_curto.montar(sys.modules[__name__], m, itens, reservas, SAIDA, video, m.get("fortes"), revisor.NOTA_MINIMA)
        except Exception as e:
            novo = False
            print(f"::warning::O modelo novo do Short falhou ({str(e)[:200]}); este saiu no modelo antigo.", flush=True)
    if not novo:
        for i, item in enumerate(itens):
            parte = SAIDA / f"short_parte{i:03}.mp4"
            renderizar_parte(item["fundo"], item["overlay"], item["audio"], parte, (1080, 1920))
            partes.append(parte)
        lista = SAIDA / "short_lista.txt"
        lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(lista), "-c", "copy", str(video)], check=True)
    duracao = duracao_audio(video)
    if duracao > 180:
        raise RuntimeError(f"Short ficou longo demais ({duracao:.0f}s)")
    gravar_simbolo(video)
    log(f"Short pronto: {duracao:.0f}s")
    faixa = escolher_musica(clima_do_tema(m["titulo"]))
    saida_musica = SAIDA / "short_final.mp4"
    if faixa and misturar_musica(video, faixa, saida_musica, volume=0.15):
        video = saida_musica
    return video, f"{titulo[:85]} #Shorts", sorted({u.split(":")[0].title() for u in usados})


def publicar_short(youtube, m, link_completo, teste):
    """Gera e publica o Short (antes do vídeo completo). Uma falha aqui não derruba o vídeo completo.
    Devolve (id, título, descrição) do Short publicado, ou None."""
    try:
        video, titulo, fontes = gerar_short(m)
        if teste:
            print(f"Modo teste: Short gerado em {video} (nada foi publicado).")
            return None
        corpo = ("Narração em voz sintética. Esta mensagem é um conteúdo de reflexão e não "
                 "substitui o acompanhamento de um psicólogo ou médico.")
        if fontes:
            corpo += "\n\nVídeos de fundo: " + " e ".join(fontes) + "."
        if m.get("marca"):
            corpo += f"\n\n{m['marca']}"
        descricao = montar_descricao(m, corpo, link_completo, credito_do_video(video))
        link = publicar(youtube, video, titulo, descricao)
        return link.rsplit("/", 1)[1], titulo, descricao
    except Exception as e:
        print(f"::warning::O Short não foi publicado: {str(e)[:300]}", flush=True)
        return None


def ligar_short_ao_completo(youtube, short, link_completo):
    """Depois que o vídeo completo sai, acrescenta o link dele na descrição do Short já publicado."""
    if not short:
        return
    id_short, titulo, descricao = short
    titulo, descricao = titulos.limpar_titulo(titulo), titulos.limpar_texto(descricao)
    try:
        nova = descricao.replace(CHAMADA, f"Mensagem completa: {link_completo}\n{CHAMADA}", 1)
        youtube.videos().update(part="snippet", body={"id": id_short, "snippet": {
            "title": titulo[:100], "description": nova[:4900], "tags": TAGS,
            "categoryId": "22", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"}}).execute()
    except Exception as e:
        print(f"::warning::Não consegui ligar o Short ao vídeo completo: {str(e)[:300]}", flush=True)


def guardar_mensagem(m):
    """Insumo do Instagram (instagram.py): a mesma mensagem do vídeo. Falhar aqui nunca atrapalha o YouTube."""
    try:
        SAIDA.mkdir(exist_ok=True)
        (SAIDA / "mensagem.json").write_text(json.dumps({
            "serie": "salvacao" if grupo_do_turno()[1] is TEMAS_SALVACAO else "emocoes", "titulo": m["titulo"],
            **({"rodada": "22h" if so_short() else "10h", "so_short": so_short()} if _um_longo_por_dia() else {}),
            "paragrafos": m["paragrafos"], "referencia": m.get("referencia", ""), "muse": bool(m.get("muse"))}, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        log(f"  -> não gravei mensagem.json ({str(e)[:100]})")


def episodio_do_muse(youtube, ep, curto_existente, teste):
    """Publica o pacote do Muse (episodios/). Devolve:
    "feito"      publicado, ou parado pela trava: não fazer mais nada nesta rodada;
    "sem audio"  o pacote só tem roteiro: o agente narra e monta com o fluxo de sempre;
    "reserva"    a montagem falhou antes de qualquer envio: seguir com o roteiro do dia ou o Gemini."""
    log(f"Episódio do Muse para este horário: {ep['id']}")
    ja = {"short": False, "completo": False}
    if youtube is not None and not teste:
        try:
            ja = episodio.ja_publicado(youtube, ep)
        except Exception as e:
            print(f"::warning::Não consegui conferir o id do episódio ({str(e)[:160]}); vale a trava das últimas horas.", flush=True)
        if ja["completo"]:
            registrar_aviso(f"A trava contra duplicação interrompeu esta execução: o episódio {ep['id']} já está no canal. Nada foi publicado agora.")
            return "feito"
    if not ep["audio"]:
        return "sem audio"
    sem_short = bool(curto_existente) or ja["short"]
    try:
        completo, short = episodio.montar(sys.modules[__name__], ep, SAIDA, com_short=not sem_short)
    except Exception as e:
        print(f"::warning::O episódio {ep['id']} não pôde ser montado ({str(e)[:240]}); nada dele foi publicado e o canal segue com a reserva.", flush=True)
        return "reserva"
    if teste:
        print(f"Modo teste: episódio montado em {completo} e {short} (nada foi publicado).")
        return "feito"
    aviso = ("Narração em voz sintética. Esta mensagem é um conteúdo de reflexão e não "
             f"substitui o acompanhamento de um psicólogo ou médico.\n\nImagens ilustrativas geradas por IA.\n\n{episodio.marca(ep)}")
    m = {"titulo": ep["titulo"], "referencia": ep["referencia"], "paragrafos": ep["paragrafos"], "buscas": list(BUSCAS_MUSE), "muse": True}
    guardar_mensagem(m)
    curto = curto_existente
    if short:
        try:   # falha no Short não derruba o vídeo completo
            titulo, texto = f"{ep['titulo_short']} #Shorts", montar_descricao(m, aviso, credito=credito_do_video(short))
            curto = (publicar(youtube, short, titulo, texto).rsplit("/", 1)[1], titulo, texto)
        except Exception as e:
            print(f"::warning::O Short não foi publicado: {str(e)[:300]}", flush=True)
    corpo = (ep["descricao"] or "\n\n".join(ep["paragrafos"]))[:4000]
    link = publicar(youtube, completo, ep["titulo"], montar_descricao(m, f"{corpo}\n\n{aviso}", credito=credito_do_video(completo)))
    propria = ep["pasta"] / "miniatura.jpg"
    if not (propria.is_file() and enviar_miniatura(youtube, link, propria)):
        miniatura_do_video(youtube, link, m, SAIDA)
    ligar_short_ao_completo(youtube, curto, link)
    return "feito"


def gerar_so_short(teste):
    """Rodada das 22h com um longo por dia: publica só o Short, com a mesma trava contra duplicação."""
    youtube = None
    try:
        youtube = conectar_youtube()
    except Exception as e:
        if not teste:
            raise
        log(f"Modo teste sem YouTube ({str(e)[:100]}); seguindo sem checar vídeos recentes.")
    if youtube is not None and not teste and os.getenv("FORCAR_PUBLICACAO") != "1":
        existente, _ = envios_recentes(youtube)
        if existente:
            registrar_aviso(
                f"A trava contra duplicação interrompeu esta execução: o Short \"{existente[1]}\" "
                f"(https://youtu.be/{existente[0]}) já foi publicado nas últimas {JANELA_DUPLICACAO_HORAS} horas. Nada foi publicado agora.")
            return
    m = gerar_mensagem(titulos_recentes(youtube))
    print(f"Só o Short nesta rodada: {m['titulo']} ({m['referencia']})")
    guardar_mensagem(m)
    if publicar_short(youtube, m, None, teste) is None and not teste:
        raise RuntimeError("o Short das 22h não foi publicado (motivo no aviso acima)")   # sem o longo, a falha precisa aparecer


def gerar_completo(teste):
    youtube = None
    try:
        youtube = conectar_youtube()
    except Exception as e:
        if not teste:
            raise
        log(f"Modo teste sem YouTube ({str(e)[:100]}); seguindo sem checar vídeos recentes.")

    curto_existente = None
    if youtube is not None and not teste and os.getenv("FORCAR_PUBLICACAO") != "1":
        curto_existente, completo_existente = envios_recentes(youtube)
        if completo_existente:
            registrar_aviso(
                f"A trava contra duplicação interrompeu esta execução: o vídeo completo \"{completo_existente[1]}\" "
                f"(https://youtu.be/{completo_existente[0]}) já foi publicado nas últimas {JANELA_DUPLICACAO_HORAS} horas. "
                "Nada foi publicado agora. Se a repetição era proposital, rode de novo marcando a opção 'forcar'.")
            return
        if curto_existente:
            log(f"O Short já foi publicado nesta rodada ({curto_existente[0]}); vou gerar só o vídeo completo.")

    ep = episodio.do_turno("salvacao" if grupo_do_turno()[1] is TEMAS_SALVACAO else "emocoes")
    if ep:
        resultado = episodio_do_muse(youtube, ep, curto_existente, teste)
        if resultado == "feito":
            return
        if resultado == "sem audio":
            m = {"titulo": ep["titulo"], "referencia": ep["referencia"], "paragrafos": [_limpar(p) for p in ep["paragrafos"]],
                 "buscas": list(BUSCAS_MUSE), "muse": True, "marca": episodio.marca(ep), "imagens": ep["imagens"]}
        else:
            ep = None
    if not ep:
        m = gerar_mensagem(titulos_recentes(youtube))
    print(f"Vídeo completo: {m['titulo']} ({m['referencia']})")
    guardar_mensagem(m)

    tem_fundo = bool(os.getenv("PIXABAY_API_KEY") or os.getenv("PEXELS_API_KEY"))
    buscas = m.get("buscas") or BUSCAS_PADRAO
    fundo_png = SAIDA / "fundo.png"
    criar_fundo_estatico(fundo_png)
    usados, cache, com_video = set(), {}, 0

    paragrafos = list(m["paragrafos"])
    abertura = leitura_biblica.abertura(m["referencia"], paragrafos)  # só no vídeo completo; o Short vai direto ao gancho
    if abertura and paragrafos:
        paragrafos[0] = f"{abertura} {paragrafos[0]}"
        log(f"Abertura com a passagem: {abertura}")
    trechos = [(pi, t) for pi, par in enumerate(paragrafos) for t in dividir(par)]
    partes = []
    if m.get("imagens"):
        prontas = arte.usar_prontas(m["imagens"], m["paragrafos"], trechos, dividir)
        log(f"Imagens do Muse: {len(m['imagens'])} parágrafos, {prontas} de {len(trechos)} trechos.")
    sem_imagem = [t for _, t in trechos if t not in arte._PRONTAS]
    if sem_imagem:
        arte.planejar(sys.modules[__name__], m, sem_imagem)
    curto = curto_existente or publicar_short(youtube, m, None, teste)  # o Short vai primeiro: é ele que mais prende o público
    intro = preparar_intro(SAIDA / "intro_pronta.mp4", "inicio.mp4", limite=ABERTURA_SEGUNDOS)
    if intro:
        partes.append(intro)
    apresentador = avatar_longo.pronto()
    abertura_falada = None
    if apresentador:
        fala = avatar_longo.abertura_do_tema(m["titulo"])
        log(f"Abertura do apresentador: {fala}")
        abertura_falada = avatar_longo.parte_falada(fala, SAIDA / "avatar_abertura.mp4")
        if not abertura_falada and fala != "abertura":
            abertura_falada = avatar_longo.parte_falada("abertura", SAIDA / "avatar_abertura.mp4")
    if abertura_falada:
        partes.append(abertura_falada)
    itens = []
    for i, (pi, trecho) in enumerate(trechos):
        overlay, audio = SAIDA / f"tela{i:03}.png", SAIDA / f"voz{i:03}.mp3"
        narrar(trecho, audio, muse=bool(m.get("muse")))
        criar_tela("" if legendas.tem(audio) else trecho, m["referencia"], overlay)

        fundo = ("imagem", fundo_png)
        imagem = arte.gerar(trecho, buscas[pi % len(buscas)], SAIDA / f"cena{i:03}.png")
        if imagem:
            fundo = ("arte", imagem)
            com_video += 1
        elif tem_fundo:
            termo = buscas[pi % len(buscas)]
            clipe = SAIDA / f"clipe{i:03}.mp4"
            if baixar_clipe(termo, clipe, usados, cache):
                fundo = ("video", clipe)
                com_video += 1
                log(f"Trecho {i + 1}/{len(trechos)}: vídeo de fundo '{termo}'")
            else:
                log(f"Trecho {i + 1}/{len(trechos)}: sem vídeo para '{termo}', usando fundo estático.")
        itens.append({"trecho": trecho, "fundo": fundo, "overlay": overlay, "audio": audio})
    log(f"{com_video} de {len(trechos)} trechos com cena ou vídeo de fundo.")
    revisor.revisar(sys.modules[__name__], itens, (1920, 1080), SAIDA, usados, cache)
    aparicoes = avatar_longo.momentos([i["trecho"] for i in itens]) if apresentador else {}
    inicio_do_clipe = {}
    for i, item in enumerate(itens):
        parte = SAIDA / f"parte{i:03}.mp4"
        if i in aparicoes:
            try:      # o apresentador no canto; se falhar, este trecho sai sem ele
                nome = aparicoes[i]
                com_ele = SAIDA / f"tela_avatar{i:03}.png"
                criar_tela("" if legendas.tem(item["audio"]) else item["trecho"], m["referencia"], com_ele, 660)
                renderizar_parte(item["fundo"], com_ele, item["audio"], parte,
                                 avatar=(avatar_longo.pasta() / f"{nome}.mp4", inicio_do_clipe.get(nome, 0) % 3))
                inicio_do_clipe[nome] = inicio_do_clipe.get(nome, 0) + 1.3
                partes.append(parte)
                continue
            except Exception as e:
                log(f"  -> trecho {i + 1} sem o apresentador ({str(e)[:100]})")
        renderizar_parte(item["fundo"], item["overlay"], item["audio"], parte)
        partes.append(parte)
    if apresentador:
        log(f"Apresentador em {len(aparicoes)} de {len(itens)} trechos.")
    final = preparar_intro(SAIDA / "final_pronto.mp4", "final.mp4", TEXTO_FINAL)
    if final:
        partes.append(final)

    lista, video = SAIDA / "lista.txt", SAIDA / "completo.mp4"
    lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lista), "-c", "copy", str(video)], check=True)
    if teste:
        print(f"Modo teste: vídeo gerado em {video} (nada foi publicado).")
        return
    descricao = ("\n\n".join(m["paragrafos"])
                 + "\n\nNarração em voz sintética. Esta mensagem é um conteúdo de reflexão e não "
                   "substitui o acompanhamento de um psicólogo ou médico.")
    if m.get("marca"):
        descricao = descricao[:4000] + f"\n\n{m['marca']}"
    if arte.ativo() or m.get("imagens"):
        descricao += "\n\nImagens ilustrativas geradas por IA."
    fontes = sorted({u.split(":")[0].title() for u in usados})
    if fontes:
        descricao += "\n\nVídeos de fundo: " + " e ".join(fontes) + "."
    faixa = escolher_musica(clima_do_tema(m["titulo"]))
    saida_musica = SAIDA / "video_final.mp4"
    if faixa and misturar_musica(video, faixa, saida_musica):
        video = saida_musica
    link = publicar(youtube, video, m["titulo"], montar_descricao(m, descricao, credito=credito_do_video(video)))
    miniatura_do_video(youtube, link, m, SAIDA)
    ligar_short_ao_completo(youtube, curto, link)


def main():
    teste = "--teste" in sys.argv
    verificar_ambiente(teste)
    if teste:
        arte.limitar(int(os.getenv("IMAGENS_NO_ENSAIO") or 3))     # a cota do dia é da publicação
    else:      # a cota grátis (umas 170 imagens) volta 24 horas depois do uso, não à meia-noite: gastar tudo às 10h zerava as 10h do dia seguinte
        arte.limitar(int(os.getenv("IMAGENS_POR_RODADA") or 80))
    SAIDA.mkdir(exist_ok=True)
    if so_short():
        gerar_so_short(teste)
    else:
        gerar_completo(teste)


if __name__ == "__main__":
    main()
