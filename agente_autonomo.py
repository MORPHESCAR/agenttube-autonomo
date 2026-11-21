import os
import re
import json
import math
import time
import base64
import random
import asyncio
import textwrap
import subprocess
from io import BytesIO
from datetime import datetime, timedelta

import requests
import edge_tts
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from google import genai
from google.genai import types
from crewai import Agent, Task, Crew, Process

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

try:
    from moviepy import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips
except ImportError:
    from moviepy.editor import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/cloud-platform"
]

MODELO_TEXTO = os.getenv("MODEL", "gemini/gemini-3.5-flash-lite")
MODELO_OMNI = os.getenv("MODELO_OMNI", "gemini-omni-1.2-flash")
MODELO_VEO = "veo-2.0-generate-001"
MODELO_IMAGEN = "imagen-3.0-generate-002"
MODELO_GEMINI_IMG = "gemini-3.1-flash-image-preview"

# Limites seguros por execução para evitar estourar tempo do workflow ou cotas de API
MAX_CENAS_OMNI = 2
MAX_CENAS_VEO = 4
USER_AGENT = "MentesInspiradorasStudio/4.0 (contact@mentesinspiradoras.local)"


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def definir_duracao(clipe, duracao):
    return clipe.with_duration(duracao) if hasattr(clipe, "with_duration") else clipe.set_duration(duracao)


def definir_audio(clipe, audio):
    return clipe.with_audio(audio) if hasattr(clipe, "with_audio") else clipe.set_audio(audio)


def sem_audio(clipe):
    return clipe.without_audio() if hasattr(clipe, "without_audio") else clipe


def redimensionar_clipe(clipe, tamanho):
    return clipe.resized(tamanho) if hasattr(clipe, "resized") else clipe.resize(tamanho)


def cortar_clipe(clipe, inicio, fim):
    return clipe.subclipped(inicio, fim) if hasattr(clipe, "subclipped") else clipe.subclip(inicio, fim)


def autenticar_google():
    """Autentica no YouTube, YouTube Analytics e Google Cloud usando token.json."""
    log("Autenticando credenciais Google...")
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())

    youtube = build("youtube", "v3", credentials=creds)
    log("Autenticação Google concluída.")
    return youtube, creds


def obter_inteligencia_canal(youtube, creds, max_results=12):
    """Consulta últimos vídeos e métricas reais do YouTube Analytics API."""
    log("Consultando histórico e métricas do canal...")
    titulos = []
    mapa_titulos = {}
    try:
        req = youtube.search().list(
            part="snippet",
            forMine=True,
            type="video",
            order="date",
            maxResults=max_results
        )
        res = req.execute()
        for item in res.get("items", []):
            vid_id = item["id"]["videoId"]
            titulo = item["snippet"]["title"]
            titulos.append(titulo)
            mapa_titulos[vid_id] = titulo
    except Exception as e:
        log(f"Aviso ao listar vídeos: {e}")

    relatorio_analytics = "Sem métricas suficientes ainda; foque em abertura magnética nos primeiros 5 segundos."
    try:
        analytics = build("youtubeAnalytics", "v2", credentials=creds)
        hoje = datetime.now().strftime("%Y-%m-%d")
        inicio = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        metricas_str = (
            "views,estimatedMinutesWatched,"
            "averageViewDuration,averageViewPercentage,likes"
        )
        query = analytics.reports().query(
            ids="channel==MINE",
            startDate=inicio,
            endDate=hoje,
            metrics=metricas_str,
            dimensions="video",
            sort="-views",
            maxResults=8
        ).execute()

        linhas_metricas = []
        for row in query.get("rows", []):
            vid_id, views, min_assistidos, dur_media, retencao_pct, likes = row
            nome = mapa_titulos.get(vid_id, vid_id)
            linhas_metricas.append(
                f"- '{nome}': {int(views)} views | Retenção média: {retencao_pct:.1f}% | "
                f"Tempo médio: {int(dur_media)}s | Likes: {int(likes)}"
            )
        if linhas_metricas:
            relatorio_analytics = (
                "Desempenho real dos últimos 30 dias no canal:\n"
                + "\n".join(linhas_metricas)
            )
            log("Relatório do YouTube Analytics carregado com sucesso.")
    except Exception as e:
        log(f"Aviso YouTube Analytics (usando histórico básico): {e}")

    return (titulos if titulos else ["Nenhum vídeo anterior encontrado."]), relatorio_analytics


def criar_roteiro_humanizado(titulos_anteriores, relatorio_analytics):
    """Equipe de 3 agentes orientados por dados reais de retenção do YouTube Analytics."""
    log("Iniciando equipe de agentes para criação do roteiro e cenas...")
    historico_str = "\n- ".join(titulos_anteriores)

    roteirista = Agent(
        role="Teólogo, Conselheiro Cristão e Psicólogo Clínico",
        goal="Criar roteiros profundos e magnéticos unindo psicologia emocional, sabedoria bíblica e dados de audiência.",
        backstory=(
            "Você domina a psicologia humana (regulação emocional, ansiedade, propósito, cura interior) "
            "e as Escrituras Sagradas. Você analisa o desempenho real do canal para escolher temas "
            "que geram alta retenção desde o primeiro segundo."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    humanizador = Agent(
        role="Editor-Chefe de Oratória e Humanização de Texto",
        goal="Reescrever o roteiro para soar 100% humano, íntimo, sereno e falado de coração para coração.",
        backstory=(
            "Você elimina qualquer frase robótica ou introdução genérica. Você escreve com cadência "
            "natural de voz humana, criando conexão emocional imediata nos primeiros 5 segundos."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    diretor_seo = Agent(
        role="Diretor de Cinema IA e Estrategista de CTR/SEO para YouTube",
        goal="Criar prompts de vídeo em movimento (Gemini Omni / Veo), capa de alto contraste (Imagen 3) e metadados.",
        backstory=(
            "Você cria prompts cinematográficos em inglês descrevendo movimentos de câmera e cenas vivas "
            "(nuvens passando, ondas quebrando, luz atravessando árvores, velas tremulando) e títulos "
            "curtos de alto clique para a capa."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    tarefa_roteiro = Task(
        description=(
            f"Vídeos já publicados no canal (NÃO repita estes temas):\n- {historico_str}\n\n"
            f"Dados reais de audiência:\n{relatorio_analytics}\n\n"
            "Escolha um tema inédito e profundo envolvendo inspiração diária, sabedoria bíblica "
            "ou psicologia emocional com base bíblica.\n"
            "Escreva um roteiro narrado de aproximadamente 270 a 320 palavras (cerca de 2 minutos), "
            "com gancho emocional forte nos primeiros 5 segundos, reflexão bíblica contextualizada, "
            "aplicação psicológica prática e encerramento sereno."
        ),
        expected_output="Roteiro completo em português.",
        agent=roteirista
    )

    tarefa_humanizacao = Task(
        description=(
            "Revise completamente o roteiro anterior para deixá-lo o mais humano e natural possível:\n"
            "1. Comece direto no sentimento ou na pergunta profunda, sem saudações robóticas.\n"
            "2. Use frases fluidas com pausas naturais de respiração.\n"
            "3. Mantenha tom acolhedor, maduro e profundo."
        ),
        expected_output="Texto final da narração totalmente humanizado.",
        agent=humanizador,
        context=[tarefa_roteiro]
    )

    tarefa_json = Task(
        description=(
            "Divida o roteiro humanizado em EXATAMENTE 10 cenas curtas e sequenciais e gere os metadados e dados da capa.\n"
            "Responda APENAS com um objeto JSON válido (sem markdown ou texto extra) nesta estrutura:\n"
            "{\n"
            '  "titulo": "Título magnético com até 68 caracteres",\n'
            '  "texto_capa": "FRASE CURTA DE 3 A 4 PALAVRAS EM MAIÚSCULO PARA A CAPA",\n'
            '  "prompt_capa": "Dramatic cinematic photography, warm golden light breaking through dark storm clouds over calm ocean, emotional contrast, 8k, no text",\n'
            '  "descricao": "Descrição acolhedora com versículo-chave e convite para inscrição",\n'
            '  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],\n'
            '  "cenas": [\n'
            '    {\n'
            '      "narracao": "Trecho exato da narração desta cena em português (1 a 2 frases)",\n'
            '      "prompt_video": "Slow cinematic drone shot moving forward through misty pine forest at sunrise, golden sunbeams moving through fog, gentle wind in trees, photorealistic 4k, no text"\n'
            "    }\n"
            "  ]\n"
            "}"
        ),
        expected_output="JSON válido com titulo, texto_capa, prompt_capa, descricao, tags e 10 cenas.",
        agent=diretor_seo,
        context=[tarefa_humanizacao]
    )

    crew = Crew(
        agents=[roteirista, humanizador, diretor_seo],
        tasks=[tarefa_roteiro, tarefa_humanizacao, tarefa_json],
        process=Process.sequential
    )

    resultado = str(crew.kickoff())
    match = re.search(r"\{.*\}", resultado, re.DOTALL)
    if not match:
        raise ValueError(f"Não foi possível extrair JSON:\n{resultado}")
    dados = json.loads(match.group(0))
    log(f"Roteiro gerado com {len(dados.get('cenas', []))} cenas. Título: {dados.get('titulo')}")
    return dados


def _gerar_audio_emergencia_mp3(texto, caminho_mp3):
    """Gera um arquivo MP3 válido de duração proporcional ao texto caso todos os TTS falhem."""
    palavras = max(1, len(texto.split()))
    duracao_seg = max(4.0, min(25.0, palavras * 0.42))
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", "anullsrc=r=24000:cl=mono",
        "-t", f"{duracao_seg:.2f}",
        "-c:a", "libmp3lame",
        "-b:a", "128k",
        caminho_mp3
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sintetizar_voz_cloud_tts(texto, creds, caminho_mp3):
    """Usa Google Cloud TTS com fallbacks seguros em edge-tts, gTTS e áudio de emergência."""
    texto_limpo = re.sub(r"\s+", " ", (texto or "")).strip() or "Reflexão diária de paz e sabedoria."

    vozes_google = ["pt-BR-Chirp3-HD-Charon", "pt-BR-Studio-B", "pt-BR-Neural2-B"]
    url = "https://texttospeech.googleapis.com/v1/text:synthesize"
    headers = {"Content-Type": "application/json"}

    if creds and creds.token:
        headers["Authorization"] = f"Bearer {creds.token}"
    else:
        url = f"{url}?key={os.getenv('GEMINI_API_KEY', '')}"

    for nome_voz in vozes_google:
        try:
            payload = {
                "input": {"text": texto_limpo},
                "voice": {
                    "languageCode": "pt-BR",
                    "name": nome_voz
                },
                "audioConfig": {
                    "audioEncoding": "MP3",
                    "speakingRate": 0.94
                }
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=25)
            if resp.status_code == 200 and "audioContent" in resp.json():
                audio_bytes = base64.b64decode(resp.json()["audioContent"])
                if len(audio_bytes) > 1000:
                    with open(caminho_mp3, "wb") as f:
                        f.write(audio_bytes)
                    log(f"  -> Narração gerada via Google Cloud TTS ({nome_voz}).")
                    return
        except Exception as e:
            log(f"  -> Cloud TTS ({nome_voz}) indisponível: {e}")

    configs_edge = [
        ("pt-BR-FabioNeural", None, None),
        ("pt-BR-AntonioNeural", None, None),
        ("pt-BR-FabioNeural", "-3%", "+0Hz"),
    ]
    for voz, rate, pitch in configs_edge:
        for tentativa in range(1, 3):
            try:
                async def _gerar_edge():
                    kwargs = {}
                    if rate:
                        kwargs["rate"] = rate
                    if pitch:
                        kwargs["pitch"] = pitch
                    comunicador = edge_tts.Communicate(texto_limpo, voz, **kwargs)
                    await comunicador.save(caminho_mp3)

                asyncio.run(_gerar_edge())
                if os.path.exists(caminho_mp3) and os.path.getsize(caminho_mp3) > 1000:
                    log(f"  -> Narração gerada via voz neural ({voz}).")
                    return
            except Exception as e:
                log(f"  -> edge-tts ({voz}, tentativa {tentativa}) falhou: {e}")
                time.sleep(2 * tentativa)

    try:
        from gtts import gTTS
        tts = gTTS(text=texto_limpo, lang="pt", slow=False)
        tts.save(caminho_mp3)
        if os.path.exists(caminho_mp3) and os.path.getsize(caminho_mp3) > 1000:
            log("  -> Narração gerada via gTTS (fallback).")
            return
    except Exception as e:
        log(f"  -> gTTS indisponível: {e}")

    log("  -> Provedores de voz bloqueados temporariamente; gerando faixa de áudio de contingência.")
    _gerar_audio_emergencia_mp3(texto_limpo, caminho_mp3)


def _salvar_video_de_operacao(client, operacao, caminho_mp4):
    """Tenta extrair e salvar o arquivo de vídeo de uma operação assíncrona concluída."""
    resp = getattr(operacao, "response", None)
    if not resp:
        return False

    videos = getattr(resp, "generated_videos", None) or []
    for item in videos:
        video_obj = getattr(item, "video", item)
        if video_obj is not None:
            try:
                client.files.download(file=video_obj)
                if hasattr(video_obj, "save"):
                    video_obj.save(caminho_mp4)
                elif hasattr(video_obj, "video_bytes") and video_obj.video_bytes:
                    with open(caminho_mp4, "wb") as f:
                        f.write(video_obj.video_bytes)
                if os.path.exists(caminho_mp4) and os.path.getsize(caminho_mp4) > 50000:
                    return True
            except Exception:
                continue
    return False


def gerar_video_gemini_omni(client, prompt_video, caminho_mp4):
    """Tenta gerar clipe visual via Gemini Omni Flash com fallback seguro."""
    prompt_completo = (
        f"{prompt_video}, fluid cinematic camera motion, rich atmospheric lighting, "
        "peaceful contemplative mood, photorealistic, no text, no watermarks"
    )
    try:
        operacao = client.models.generate_videos(
            model=MODELO_OMNI,
            prompt=prompt_completo,
            config=types.GenerateVideosConfig(
                aspect_ratio="16:9",
                person_generation="dont_allow"
            )
        )
        tentativas = 0
        while not operacao.done and tentativas < 20:
            time.sleep(5)
            operacao = client.operations.get(operacao)
            tentativas += 1

        if operacao.done and _salvar_video_de_operacao(client, operacao, caminho_mp4):
            log(f"  -> Clipe visual gerado via {MODELO_OMNI}!")
            return True
    except Exception as e:
        log(f"  -> {MODELO_OMNI} indisponível nesta cena ({e}), aplicando fallback...")
    return False


def gerar_video_veo(client, prompt_video, caminho_mp4):
    """Gera clipe de vídeo real em movimento usando Google Veo via Gemini API."""
    prompt_completo = (
        f"{prompt_video}, smooth natural motion, cinematic lighting, peaceful atmosphere, "
        "photorealistic, no text, no watermarks"
    )
    for modelo in [MODELO_VEO, "veo-2.0-generate-001"]:
        try:
            operacao = client.models.generate_videos(
                model=modelo,
                prompt=prompt_completo,
                config=types.GenerateVideosConfig(
                    aspect_ratio="16:9",
                    person_generation="dont_allow"
                )
            )
            tentativas = 0
            while not operacao.done and tentativas < 24:
                time.sleep(5)
                operacao = client.operations.get(operacao)
                tentativas += 1

            if operacao.done and _salvar_video_de_operacao(client, operacao, caminho_mp4):
                log("  -> Vídeo em movimento gerado via Google Veo!")
                return True
        except Exception as e:
            log(f"  -> Veo ({modelo}) indisponível nesta cena ({e}), usando Imagen 3...")
            break
    return False


def _extensao_imagem_valida(url_str):
    if not url_str:
        return False
    caminho = url_str.lower().split("?")[0]
    return caminho.endswith((".jpg", ".jpeg", ".png"))


def gerar_imagem_imagen3(client, prompt_imagem, caminho_png, largura=1920, altura=1080):
    """Gera imagem fotorrealista via Google Imagen 3 (com fallback Gemini Image e Wikimedia)."""
    prompt_enriquecido = (
        f"{prompt_imagem}, cinematic film still, warm golden lighting, photorealistic 16:9, "
        "shallow depth of field, no text, no watermark"
    )

    try:
        resp = client.models.generate_images(
            model=MODELO_IMAGEN,
            prompt=prompt_enriquecido,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="16:9",
                output_mime_type="image/png"
            )
        )
        if resp.generated_images:
            img_bytes = resp.generated_images[0].image.image_bytes
            img = Image.open(BytesIO(img_bytes)).convert("RGB").resize((largura, altura), Image.LANCZOS)
            img = ImageEnhance.Contrast(img).enhance(1.06)
            img.save(caminho_png, quality=95)
            log("  -> Imagem gerada via Google Imagen 3.")
            return True
    except Exception as e:
        log(f"  -> Imagen 3 indisponível ({e}), tentando Gemini Image...")

    try:
        response = client.models.generate_content(
            model=MODELO_GEMINI_IMG,
            contents=prompt_enriquecido,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"])
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                img = Image.open(BytesIO(part.inline_data.data)).convert("RGB").resize((largura, altura), Image.LANCZOS)
                img.save(caminho_png, quality=95)
                log("  -> Imagem gerada via Gemini Image.")
                return True
    except Exception:
        pass

    try:
        api_url = (
            "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            "&gsrsearch=filetype:bitmap+sunrise+mountain+clouds+landscape"
            "&gsrnamespace=6&gsrlimit=10&prop=imageinfo&iiprop=url|size&iiurlwidth=1920&format=json"
        )
        r = requests.get(api_url, headers={"User-Agent": USER_AGENT}, timeout=20)
        paginas = list(r.json().get("query", {}).get("pages", {}).values())
        random.shuffle(paginas)
        for pag in paginas:
            info = pag.get("imageinfo", [{}])[0]
            url_img = info.get("thumburl") or info.get("url")
            if _extensao_imagem_valida(url_img):
                ir = requests.get(url_img, headers={"User-Agent": USER_AGENT}, timeout=25)
                if ir.status_code == 200 and len(ir.content) > 30000:
                    img = Image.open(BytesIO(ir.content)).convert("RGB").resize((largura, altura), Image.LANCZOS)
                    img.save(caminho_png, quality=95)
                    log("  -> Fotografia real HD carregada.")
                    return True
    except Exception:
        pass

    img = Image.new("RGB", (largura, altura), color=(16, 20, 28))
    draw = ImageDraw.Draw(img)
    for y in range(altura):
        fator = y / altura
        draw.line([(0, y), (largura, y)], fill=(int(18 + fator * 36), int(22 + fator * 28), int(32 + fator * 20)))
    img.save(caminho_png, quality=95)
    return True


def carregar_fonte(tamanho, negrito=False):
    caminhos = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if negrito else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for caminho in caminhos:
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def criar_thumbnail_personalizada(client, dados_roteiro, caminho_jpg="temp_build/thumbnail_diaria.jpg"):
    """Gera capa 1280x720 de alto contraste com Imagen 3 e tipografia magnética."""
    log("Gerando capa personalizada (Thumbnail 1280x720)...")
    base_capa = "temp_build/capa_base.png"
    gerar_imagem_imagen3(
        client,
        dados_roteiro.get("prompt_capa", "Golden sunrise over misty mountains"),
        base_capa,
        1280,
        720
    )

    img = Image.open(base_capa).convert("RGBA")
    img = ImageEnhance.Contrast(img).enhance(1.18)

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(720):
        alpha = int((y / 720) ** 1.4 * 185)
        draw.line([(0, y), (1280, y)], fill=(8, 10, 16, alpha))

    texto_capa = dados_roteiro.get("texto_capa", "DESCANSE A SUA ALMA").upper()
    fonte = carregar_fonte(84, negrito=True)
    linhas = textwrap.wrap(texto_capa, width=18)[:2]

    y_inicio = 430 if len(linhas) == 2 else 500
    draw.rectangle([75, y_inicio - 24, 215, y_inicio - 14], fill=(235, 185, 75, 255))

    y_atual = y_inicio
    for idx, linha in enumerate(linhas):
        cor_texto = (255, 255, 255, 255) if idx == 0 else (245, 200, 90, 255)
        draw.text((79, y_atual + 4), linha, font=fonte, fill=(0, 0, 0, 245))
        draw.text((75, y_atual), linha, font=fonte, fill=cor_texto)
        y_atual += 96

    final = Image.alpha_composite(img, overlay).convert("RGB")
    final.save(caminho_jpg, format="JPEG", quality=92)
    return caminho_jpg


def dividir_em_legendas(texto, max_chars=84):
    palavras = texto.strip().split()
    blocos, atual, tamanho = [], [], 0
    for palavra in palavras:
        if tamanho + len(palavra) + 1 > max_chars and atual:
            blocos.append(" ".join(atual))
            atual, tamanho = [palavra], len(palavra)
        else:
            atual.append(palavra)
            tamanho += len(palavra) + 1
    if atual:
        blocos.append(" ".join(atual))
    return blocos if blocos else [texto]


def criar_camada_legenda_cinema(texto_legenda, caminho_png):
    """Salva camada PNG transparente com legenda estilo cinema."""
    largura, altura = 1920, 1080
    overlay = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for i in range(180):
        alpha = int((i / 180) * 145)
        y = altura - 180 + i
        draw.line([(0, y), (largura, y)], fill=(8, 10, 15, alpha))

    fonte = carregar_fonte(38, negrito=False)
    linhas = textwrap.wrap(texto_legenda, width=54)[:2]
    y_texto = altura - 58 - (len(linhas) * 48)

    for linha in linhas:
        bbox = draw.textbbox((0, 0), linha, font=fonte)
        x_texto = (largura - (bbox[2] - bbox[0])) // 2
        draw.text((x_texto + 2, y_texto + 2), linha, font=fonte, fill=(0, 0, 0, 235))
        draw.text((x_texto, y_texto), linha, font=fonte, fill=(246, 244, 238, 245))
        y_texto += 48

    overlay.save(caminho_png)


def _extensao_audio_valida(url_str):
    if not url_str:
        return False
    caminho = url_str.lower().split("?")[0]
    return caminho.endswith((".ogg", ".mp3", ".wav"))


def obter_trilha_sonora_emocional(duracao_segundos):
    """Carrega trilha real de piano emocional ou gera progressão melódica de piano/cordas."""
    buscas = [
        "filetype:audio+Chopin+Nocturne+piano",
        "filetype:audio+Gymnopedie+Satie+piano",
        "filetype:audio+Clair+de+Lune+piano"
    ]
    for busca in buscas:
        try:
            api_url = (
                "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={busca}&gsrnamespace=6&gsrlimit=6&prop=imageinfo&iiprop=url|size&format=json"
            )
            resp = requests.get(api_url, headers={"User-Agent": USER_AGENT}, timeout=20)
            paginas = list(resp.json().get("query", {}).get("pages", {}).values())
            random.shuffle(paginas)
            for pag in paginas:
                info = pag.get("imageinfo", [{}])[0]
                url_audio = info.get("url", "")
                tamanho = info.get("size", 0)
                if _extensao_audio_valida(url_audio) and 350000 < tamanho < 14000000:
                    ext = os.path.splitext(url_audio.split("?")[0])[1].lower()
                    caminho_trilha = f"temp_build/trilha_piano_real{ext}"
                    audio_resp = requests.get(url_audio, headers={"User-Agent": USER_AGENT}, timeout=40)
                    if audio_resp.status_code == 200 and len(audio_resp.content) > 350000:
                        with open(caminho_trilha, "wb") as f:
                            f.write(audio_resp.content)
                        log("  -> Trilha instrumental real de piano carregada!")
                        return caminho_trilha
        except Exception:
            continue

    import wave
    import struct
    caminho_wav = "temp_build/trilha_piano_melodica.wav"
    sample_rate = 22050
    total_samples = int((duracao_segundos + 3) * sample_rate)
    acordes = [
        [110.00, 164.81, 220.00, 261.63, 329.63],
        [87.31, 130.81, 174.61, 220.00, 261.63],
        [130.81, 196.00, 261.63, 329.63, 392.00],
        [98.00, 146.83, 196.00, 246.94, 293.66],
    ]
    padrao_arpejo = [0, 1, 2, 3, 4, 3, 2, 1]
    duracao_nota = 0.65

    with wave.open(caminho_wav, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for start in range(0, total_samples, 22050):
            end = min(start + 22050, total_samples)
            buffer = bytearray()
            for i in range(start, end):
                t = i / sample_rate
                env_geral = min(1.0, t / 3.0) * min(1.0, max(0.0, (duracao_segundos + 2.0 - t) / 3.5))
                idx_nota = int(t / duracao_nota)
                t_local = t - (idx_nota * duracao_nota)
                acorde = acordes[(idx_nota // 8) % len(acordes)]
                freq = acorde[padrao_arpejo[idx_nota % len(padrao_arpejo)]]
                env_piano = min(1.0, t_local / 0.025) * math.exp(-2.6 * t_local)
                som_piano = (
                    math.sin(2 * math.pi * freq * t) * 0.65 +
                    math.sin(2 * math.pi * freq * 2 * t) * 0.25 +
                    math.sin(2 * math.pi * freq * 3 * t) * 0.10
                ) * env_piano
                som_cordas = math.sin(2 * math.pi * acorde[0] * t) * 0.35 + math.sin(2 * math.pi * acorde[2] * t) * 0.22
                valor = int(max(-32767, min(32767, (som_piano + som_cordas) * 6200 * env_geral)))
                buffer.extend(struct.pack("<h", valor))
            wav_file.writeframes(buffer)
    return caminho_wav


def montar_video(dados_roteiro, creds, arquivo_saida="video_diario.mp4"):
    """Monta vídeo Full HD com Gemini Omni Flash (limitado), Veo, Imagen 3, TTS e trilha de piano."""
    os.makedirs("temp_build", exist_ok=True)
    client_genai = genai.Client()
    clipes = []
    cenas_omni_usadas = 0
    cenas_veo_usadas = 0

    for idx, cena in enumerate(dados_roteiro["cenas"], start=1):
        mp3_path = f"temp_build/cena_{idx}.mp3"
        omni_mp4 = f"temp_build/cena_{idx}_omni.mp4"
        veo_mp4 = f"temp_build/cena_{idx}_veo.mp4"
        base_png = f"temp_build/cena_{idx}_base.png"

        log(f"Produzindo cena {idx}/{len(dados_roteiro['cenas'])}...")
        sintetizar_voz_cloud_tts(cena["narracao"], creds, mp3_path)

        audio = AudioFileClip(mp3_path)
        duracao_total = audio.duration

        clipe_video_gerado = None

        if cenas_omni_usadas < MAX_CENAS_OMNI:
            if gerar_video_gemini_omni(client_genai, cena["prompt_video"], omni_mp4):
                cenas_omni_usadas += 1
                clipe_video_gerado = omni_mp4

        if clipe_video_gerado is None and cenas_veo_usadas < MAX_CENAS_VEO:
            if gerar_video_veo(client_genai, cena["prompt_video"], veo_mp4):
                cenas_veo_usadas += 1
                clipe_video_gerado = veo_mp4

        if clipe_video_gerado is not None:
            clipe_raw = redimensionar_clipe(sem_audio(VideoFileClip(clipe_video_gerado)), (1920, 1080))
            if clipe_raw.duration < duracao_total:
                repeticoes = int(math.ceil(duracao_total / max(clipe_raw.duration, 0.5)))
                clipe_raw = concatenate_videoclips([clipe_raw] * repeticoes, method="compose")
            fundo_cena = cortar_clipe(clipe_raw, 0, duracao_total)
        else:
            gerar_imagem_imagen3(client_genai, cena["prompt_video"], base_png, 1920, 1080)
            img_base = Image.open(base_png).convert("RGB")
            passos = max(1, int(math.ceil(duracao_total / 0.5)))
            dur_passo = duracao_total / passos
            frames_zoom = []
            for p in range(passos):
                fracao = (p + 0.5) / passos
                escala = 1.02 + 0.07 * fracao
                nw, nh = int(1920 * escala), int(1080 * escala)
                iz = img_base.resize((nw, nh), Image.BILINEAR)
                f_path = f"temp_build/cena_{idx}_zoom_{p}.png"
                iz.crop(((nw - 1920) // 2, (nh - 1080) // 2, (nw + 1920) // 2, (nh + 1080) // 2)).save(f_path, quality=90)
                frames_zoom.append(definir_duracao(ImageClip(f_path), dur_passo))
            fundo_cena = concatenate_videoclips(frames_zoom, method="compose")

        blocos_legenda = dividir_em_legendas(cena["narracao"])
        total_chars = max(1, sum(len(b) for b in blocos_legenda))
        camadas_legenda = [fundo_cena]
        tempo_atual = 0.0

        for sub_idx, bloco in enumerate(blocos_legenda, start=1):
            dur_sub = duracao_total * (len(bloco) / total_chars)
            leg_png = f"temp_build/cena_{idx}_leg_{sub_idx}.png"
            criar_camada_legenda_cinema(bloco, leg_png)
            leg_clip = definir_duracao(ImageClip(leg_png), dur_sub)
            leg_clip = leg_clip.with_start(tempo_atual) if hasattr(leg_clip, "with_start") else leg_clip.set_start(tempo_atual)
            camadas_legenda.append(leg_clip)
            tempo_atual += dur_sub

        cena_final = CompositeVideoClip(camadas_legenda, size=(1920, 1080))
        cena_final = definir_audio(definir_duracao(cena_final, duracao_total), audio)
        clipes.append(cena_final)

    video_bruto = "temp_build/video_sem_trilha.mp4"
    video_final = concatenate_videoclips(clipes, method="compose")
    duracao_video = video_final.duration
    video_final.write_videofile(video_bruto, fps=24, codec="libx264", audio_codec="aac")

    log("Masterizando narração e trilha de piano...")
    trilha_arquivo = obter_trilha_sonora_emocional(duracao_video)

    filtro_audio = (
        "[0:a]highpass=f=75,equalizer=f=135:t=q:w=1.2:g=4.0,"
        "equalizer=f=3100:t=q:w=1.5:g=2.2,"
        "acompressor=threshold=-18dB:ratio=3:attack=15:release=150,volume=1.08[voz];"
        "[1:a]lowpass=f=9500,volume=0.18[musica];"
        "[voz][musica]amix=inputs=2:duration=first:dropout_transition=3[aout]"
    )

    subprocess.run([
        "ffmpeg", "-y",
        "-i", video_bruto,
        "-stream_loop", "-1", "-i", trilha_arquivo,
        "-filter_complex", filtro_audio,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        arquivo_saida
    ], check=True)

    return arquivo_saida, client_genai


def validar_midia_pre_postagem(arquivo_video, caminho_thumbnail):
    """Valida integridade básica do vídeo e da capa antes da publicação no YouTube."""
    log("Validando mídia final antes da publicação...")
    if not os.path.exists(arquivo_video) or os.path.getsize(arquivo_video) < 100000:
        raise RuntimeError(f"Arquivo de vídeo inválido ou vazio: {arquivo_video}")

    clipe_check = VideoFileClip(arquivo_video)
    try:
        duracao = clipe_check.duration or 0
        if duracao < 10:
            raise RuntimeError(f"Duração do vídeo inesperada ({duracao}s).")
    finally:
        clipe_check.close()

    if caminho_thumbnail and os.path.exists(caminho_thumbnail):
        with Image.open(caminho_thumbnail) as img_capa:
            if img_capa.width < 640 or img_capa.height < 360:
                raise RuntimeError("Resolução da capa insuficiente para o YouTube.")


def publicar_no_youtube(youtube, arquivo_video, dados_roteiro, caminho_thumbnail):
    """Envia o vídeo e aplica a capa personalizada via YouTube Thumbnails API."""
    validar_midia_pre_postagem(arquivo_video, caminho_thumbnail)

    corpo = {
        "snippet": {
            "title": dados_roteiro["titulo"][:95],
            "description": dados_roteiro["descricao"],
            "tags": dados_roteiro["tags"],
            "categoryId": "22"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(arquivo_video, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=corpo, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log(f"Enviando vídeo: {int(status.progress() * 100)}%")

    video_id = response["id"]
    log(f"Vídeo publicado com sucesso! ID: {video_id}")

    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(caminho_thumbnail, mimetype="image/jpeg")
        ).execute()
        log("Capa personalizada (Thumbnail) aplicada com sucesso!")
    except Exception as e:
        log(f"Aviso ao aplicar capa: {e}")


if __name__ == "__main__":
    log("Iniciando produção autônoma com Gemini Omni...")
    yt, credenciais = autenticar_google()
    ultimos, analytics_info = obter_inteligencia_canal(yt, credenciais)
    roteiro = criar_roteiro_humanizado(ultimos, analytics_info)
    video_mp4, client_ai = montar_video(roteiro, credenciais)
    capa_jpg = criar_thumbnail_personalizada(client_ai, roteiro)
    publicar_no_youtube(yt, video_mp4, roteiro, capa_jpg)
