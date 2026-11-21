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
import urllib.parse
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
MODELO_VEO = "veo-2.0-generate-001"
MODELO_IMAGEN = "imagen-3.0-generate-002"
MODELO_GEMINI_IMG = "gemini-3.1-flash-image-preview"
MAX_CENAS_VEO = 10
USER_AGENT = "MentesInspiradorasStudio/3.0 (contact@mentesinspiradoras.local)"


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
    return youtube, creds


def obter_inteligencia_canal(youtube, creds, max_results=12):
    """Consulta últimos vídeos e métricas reais do YouTube Analytics API."""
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
        print(f"Aviso ao listar vídeos: {e}")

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
            print("Relatório do YouTube Analytics carregado com sucesso.")
    except Exception as e:
        print(f"Aviso YouTube Analytics (usando histórico básico): {e}")

    return (titulos if titulos else ["Nenhum vídeo anterior encontrado."]), relatorio_analytics


def criar_roteiro_humanizado(titulos_anteriores, relatorio_analytics):
    """Equipe de 3 agentes orientados por dados reais de retenção do YouTube Analytics."""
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
        goal="Criar prompts de vídeo em movimento (Veo), prompt de capa de alto contraste (Imagen 3) e metadados.",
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
    return json.loads(match.group(0))


def _gerar_audio_emergencia_mp3(texto, caminho_mp3):
    """Gera um arquivo MP3 válido de duração proporcional ao texto caso todos os TTS falhem."""
    palavras = max(1, len(texto.split()))
    duracao_seg = max(4.0, min(25.0, palavras * 0.42))
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"anullsrc=r=24000:cl=mono",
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
                    print(f"  -> Narração gerada via Google Cloud TTS ({nome_voz}).")
                    return
        except Exception as e:
            print(f"  -> Cloud TTS ({nome_voz}) indisponível: {e}")

    # Tentativa com edge-tts (configurações seguras e retentativas)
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
                    print(f"  -> Narração gerada via voz neural ({voz}).")
                    return
            except Exception as e:
                print(f"  -> edge-tts ({voz}, tentativa {tentativa}) falhou: {e}")
                time.sleep(2 * tentativa)

    # Fallback opcional com gTTS se instalado no ambiente
    try:
        from gtts import gTTS
        tts = gTTS(text=texto_limpo, lang="pt", slow=False)
        tts.save(caminho_mp3)
        if os.path.exists(caminho_mp3) and os.path.getsize(caminho_mp3) > 1000:
            print("  -> Narração gerada via gTTS (fallback).")
            return
    except Exception as e:
        print(f"  -> gTTS indisponível: {e}")

    # Fallback final garantido para não abortar o pipeline
    print("  -> Provedores de voz bloqueados temporariamente; gerando faixa de áudio de contingência.")
    _gerar_audio_emergencia_mp3(texto_limpo, caminho_mp3)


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

            if operacao.done and getattr(operacao, "response", None):
                videos = getattr(operacao.response, "generated_videos", None)
                if videos:
                    video_obj = videos[0]
                    client.files.download(file=video_obj.video)
                    video_obj.video.save(caminho_mp4)
                    if os.path.exists(caminho_mp4) and os.path.getsize(caminho_mp4) > 50000:
                        print("  -> Vídeo em movimento gerado via Google Veo!")
                        return True
        except Exception as e:
            print(f"  -> Veo ({modelo}) indisponível nesta cena ({e}), usando Imagen 3...")
            break
    return False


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
            print("  -> Imagem gerada via Google Imagen 3.")
            return True
    except Exception as e:
        print(f"  -> Imagen 3 indisponível ({e}), tentando Gemini Image...")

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
                print("  -> Imagem gerada via Gemini Image.")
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
            if url_img and any(url_img.lower().
