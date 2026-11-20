import os
import re
import json
import math
import wave
import struct
import asyncio
import textwrap
import subprocess
import urllib.parse
from io import BytesIO
from datetime import datetime

import requests
import edge_tts
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from google import genai
from google.genai import types
from crewai import Agent, Task, Crew, Process

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

try:
    from moviepy import ImageClip, AudioFileClip, concatenate_videoclips
except ImportError:
    from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly"
]
MODELO_TEXTO = os.getenv("MODEL", "gemini/gemini-3.5-flash-lite")
MODELO_IMAGEM = "gemini-3.1-flash-image-preview"
VOZ_NARRADOR = "pt-BR-AntonioNeural"


def definir_duracao(clipe, duracao):
    """Compatibilidade entre MoviePy 1.x e 2.x para duração."""
    return clipe.with_duration(duracao) if hasattr(clipe, "with_duration") else clipe.set_duration(duracao)


def definir_audio(clipe, audio):
    """Compatibilidade entre MoviePy 1.x e 2.x para áudio."""
    return clipe.with_audio(audio) if hasattr(clipe, "with_audio") else clipe.set_audio(audio)


def autenticar_youtube():
    """Autentica no YouTube usando token.json salvo."""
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

    return build("youtube", "v3", credentials=creds)


def listar_ultimos_videos(youtube, max_results=12):
    """Lê os últimos títulos do canal para não repetir temas."""
    try:
        req = youtube.search().list(
            part="snippet",
            forMine=True,
            type="video",
            order="date",
            maxResults=max_results
        )
        res = req.execute()
        titulos = [item["snippet"]["title"] for item in res.get("items", [])]
        return titulos if titulos else ["Nenhum vídeo anterior encontrado."]
    except Exception as e:
        print(f"Aviso ao ler histórico do canal: {e}")
        return ["Histórico indisponível no momento."]


def criar_roteiro_humanizado(titulos_anteriores):
    """Equipe de 3 agentes: Roteirista -> Revisor Humanizador -> Diretor Visual/SEO."""
    historico_str = "\n- ".join(titulos_anteriores)

    roteirista = Agent(
        role="Teólogo, Conselheiro Cristão e Psicólogo Clínico",
        goal="Criar roteiros profundos unindo psicologia emocional, sabedoria bíblica e inspiração prática.",
        backstory=(
            "Você domina a psicologia humana (regulação emocional, luto, ansiedade, propósito) "
            "e as Escrituras Sagradas. Você conecta histórias e versículos bíblicos às dores reais "
            "das pessoas de hoje, sem clichês superficiais."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    humanizador = Agent(
        role="Editor-Chefe de Oratória e Humanização de Texto",
        goal="Reescrever o roteiro para soar 100% humano, íntimo, falado de coração para coração, sem qualquer traço de IA.",
        backstory=(
            "Você é especialista em comunicação falada e aconselhamento pastoral. Você elimina frases "
            "robóticas como 'Neste vídeo vamos explorar', 'Em conclusão' ou listas engessadas. "
            "Você usa ritmo natural de conversa, pausas emocionais, perguntas sinceras e vocabulário "
            "caloroso em português do Brasil."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    diretor_seo = Agent(
        role="Diretor de Arte Audiovisual e Estrategista de SEO para YouTube",
        goal="Dividir o roteiro humanizado em 10 cenas visuais cinematográficas e gerar o JSON final.",
        backstory=(
            "Você cria prompts visuais altamente detalhados em inglês (paisagens contemplativas, "
            "luz dourada, natureza serena, silhuetas ao amanhecer, arquitetura histórica bíblica) "
            "e metadados magnéticos para o YouTube."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    tarefa_roteiro = Task(
        description=(
            f"Estes são os vídeos já publicados no canal (NÃO repita estes temas):\n- {historico_str}\n\n"
            "Escolha um tema inédito e profundo envolvendo inspiração diária, pregação bíblica "
            "ou psicologia com base bíblica.\n"
            "Escreva um roteiro narrado de aproximadamente 260 a 320 palavras (cerca de 2 minutos), "
            "com abertura empática, reflexão bíblica contextualizada, aplicação psicológica prática "
            "e encerramento acolhedor."
        ),
        expected_output="Roteiro completo em português.",
        agent=roteirista
    )

    tarefa_humanizacao = Task(
        description=(
            "Revise completamente o roteiro anterior para deixá-lo o mais humano possível:\n"
            "1. Comece direto no sentimento ou na cena, sem saudações genéricas.\n"
            "2. Use linguagem falada, natural, íntima e acolhedora.\n"
            "3. Use pontuação que crie pausas naturais de respiração na narração."
        ),
        expected_output="Texto final da narração totalmente humanizado.",
        agent=humanizador,
        context=[tarefa_roteiro]
    )

    tarefa_json = Task(
        description=(
            "Divida o roteiro humanizado em EXATAMENTE 10 cenas curtas e sequenciais e gere os metadados.\n"
            "Responda APENAS com um objeto JSON válido (sem markdown ou texto extra) nesta estrutura:\n"
            "{\n"
            '  "titulo": "Título magnético com até 68 caracteres",\n'
            '  "descricao": "Descrição acolhedora com versículo-chave e convite para inscrição",\n'
            '  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],\n'
            '  "cenas": [\n'
            '    {\n'
            '      "narracao": "Trecho exato da narração desta cena em português (1 a 2 frases)",\n'
            '      "prompt_imagem": "Cinematic photorealistic wide shot, golden hour sunlight, peaceful atmospheric landscape, shallow depth of field, 8k, no text, no watermark"\n'
            "    }\n"
            "  ]\n"
            "}"
        ),
        expected_output="JSON válido com titulo, descricao, tags e 10 cenas.",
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


async def sintetizar_voz(texto, caminho_mp3):
    """Gera a narração com voz masculina calorosa e cadência pausada."""
    comunicador = edge_tts.Communicate(texto, VOZ_NARRADOR, rate="-6%", pitch="-2Hz")
    await comunicador.save(caminho_mp3)


def carregar_fonte(tamanho):
    """Carrega fonte TrueType grande no Linux ou Windows."""
    caminhos = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf"
    ]
    for caminho in caminhos:
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def gerar_imagem_base(client, prompt_imagem, caminho_png):
    """Gera imagem HD via Gemini ou Pollinations (Flux) gratuito; fallback atmosférico."""
    prompt_enriquecido = (
        f"{prompt_imagem}, cinematic lighting, warm golden tones, serene atmosphere, "
        "photorealistic 16:9 widescreen, no text, no letters, no words"
    )

    # Camada 1: Gemini Image
    try:
        response = client.models.generate_content(
            model=MODELO_IMAGEM,
            contents=prompt_enriquecido,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"])
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                img = Image.open(BytesIO(part.inline_data.data)).convert("RGB").resize((1920, 1080), Image.LANCZOS)
                img.save(caminho_png, quality=95)
                print("  -> Imagem gerada via Gemini.")
                return
    except Exception as e:
        print(f"  -> Gemini Image indisponível ({e}), usando gerador Flux gratuito...")

    # Camada 2: Pollinations AI (Flux) gratuito
    try:
        prompt_url = urllib.parse.quote(prompt_enriquecido[:400])
        seed = abs(hash(prompt_imagem)) % 999999
        url = f"https://image.pollinations.ai/prompt/{prompt_url}?width=1920&height=1080&model=flux&seed={seed}&nologo=true"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
        tipo_conteudo = resp.headers.get("content-type", "")
        if resp.status_code == 200 and tipo_conteudo.startswith("image/") and len(resp.content) > 15000:
            img = Image.open(BytesIO(resp.content)).convert("RGB").resize((1920, 1080), Image.LANCZOS)
            img.save(caminho_png, quality=95)
            print("  -> Imagem cinematográfica gerada via Flux.")
            return
    except Exception as e:
        print(f"  -> Flux indisponível ({e}), aplicando fundo atmosférico...")

    # Camada 3: Fundo atmosférico com brilho dourado
    img = Image.new("RGB", (1920, 1080), color=(14, 18, 28))
    draw = ImageDraw.Draw(img)
    for y in range(1080):
        fator = y / 1080
        r = int(16 + fator * 38)
        g = int(20 + fator * 28)
        b = int(34 + fator * 18)
        draw.line([(0, y), (1920, y)], fill=(r, g, b))
    glow = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([560, 140, 1360, 940], fill=(212, 168, 86, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    img.save(caminho_png, quality=95)


def dividir_em_legendas(texto, max_chars=82):
    """Divide a narração da cena em blocos curtos de até 2 linhas para legenda."""
    palavras = texto.strip().split()
    blocos = []
    atual = []
    tamanho = 0
    for palavra in palavras:
        if tamanho + len(palavra) + 1 > max_chars and atual:
            blocos.append(" ".join(atual))
            atual = [palavra]
            tamanho = len(palavra)
        else:
            atual.append(palavra)
            tamanho += len(palavra) + 1
    if atual:
        blocos.append(" ".join(atual))
    return blocos if blocos else [texto]


def aplicar_legenda_e_zoom(img_base, texto_legenda, escala, caminho_frame):
    """Aplica zoom suave (Ken Burns) e desenha legenda grande cinematográfica na base."""
    largura, altura = 1920, 1080
    nova_w = int(largura * escala)
    nova_h = int(altura * escala)
    img_zoom = img_base.resize((nova_w, nova_h), Image.LANCZOS)
    left = (nova_w - largura) // 2
    top = (nova_h - altura) // 2
    frame = img_zoom.crop((left, top, left + largura, top + altura)).convert("RGBA")

    overlay = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fonte = carregar_fonte(44)
    linhas = textwrap.wrap(texto_legenda, width=44)[:2]

    altura_caixa = 44 + len(linhas) * 58
    y_caixa = altura - altura_caixa - 65
    draw.rounded_rectangle(
        [210, y_caixa, largura - 210, y_caixa + altura_caixa],
        radius=22,
        fill=(10, 13, 20, 195),
        outline=(212, 175, 95, 130),
        width=2
    )

    y_texto = y_caixa + 20
    for linha in linhas:
        bbox = draw.textbbox((0, 0), linha, font=fonte)
        w_texto = bbox[2] - bbox[0]
        x_texto = (largura - w_texto) // 2
        draw.text((x_texto + 2, y_texto + 2), linha, font=fonte, fill=(0, 0, 0, 220))
        draw.text((x_texto, y_texto), linha, font=fonte, fill=(250, 246, 238, 255))
        y_texto += 56

    final = Image.alpha_composite(frame, overlay).convert("RGB")
    final.save(caminho_frame, quality=92)


def gerar_trilha_ambiente(duracao_segundos, caminho_wav):
    """Sintetiza uma trilha instrumental ambiente calma e meditativa (acorde Fmaj9)."""
    sample_rate = 22050
    total_samples = int((duracao_segundos + 2) * sample_rate)
    frequencias = [174.61, 220.00, 261.63, 329.63, 392.00]

    with wave.open(caminho_wav, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)

        chunk_size = 22050
        for start in range(0, total_samples, chunk_size):
            end = min(start + chunk_size, total_samples)
            buffer = bytearray()
            for i in range(start, end):
                t = i / sample_rate
                envelope = min(1.0, t / 3.0) * min(1.0, max(0.0, (duracao_segundos + 1.5 - t) / 3.0))
                respiracao = 0.75 + 0.25 * math.sin(2 * math.pi * 0.12 * t)
                onda = sum(
                    math.sin(2 * math.pi * f * t + idx * 0.7) * (1.0 / (idx + 1.3))
                    for idx, f in enumerate(frequencias)
                )
                valor = int(max(-32767, min(32767, onda * 5200 * envelope * respiracao)))
                buffer.extend(struct.pack("<h", valor))
            wav_file.writeframes(buffer)


def montar_video(dados_roteiro, arquivo_saida="video_diario.mp4"):
    """Monta o vídeo Full HD com imagens IA, movimento suave, legendas e trilha."""
    os.makedirs("temp_build", exist_ok=True)
    client_genai = genai.Client()
    clipes = []

    for idx, cena in enumerate(dados_roteiro["cenas"], start=1):
        mp3_path = f"temp_build/cena_{idx}.mp3"
        base_png = f"temp_build/cena_{idx}_base.png"

        print(f"Produzindo cena {idx}/{len(dados_roteiro['cenas'])}...")
        asyncio.run(sintetizar_voz(cena["narracao"], mp3_path))
        gerar_imagem_base(client_genai, cena["prompt_imagem"], base_png)

        audio = AudioFileClip(mp3_path)
        duracao_total = audio.duration
        img_base = Image.open(base_png).convert("RGB")

        blocos_legenda = dividir_em_legendas(cena["narracao"])
        total_chars = max(1, sum(len(b) for b in blocos_legenda))
        subclipes = []
        progresso_tempo = 0.0

        for sub_idx, bloco in enumerate(blocos_legenda, start=1):
            dur_sub = duracao_total * (len(bloco) / total_chars)
            escala = 1.0 + 0.07 * ((progresso_tempo + dur_sub / 2) / max(duracao_total, 0.1))
            frame_png = f"temp_build/cena_{idx}_sub_{sub_idx}.png"
            aplicar_legenda_e_zoom(img_base, bloco, escala, frame_png)
            subclipes.append(definir_duracao(ImageClip(frame_png), dur_sub))
            progresso_tempo += dur_sub

        clipe_cena = definir_audio(concatenate_videoclips(subclipes, method="compose"), audio)
        clipes.append(clipe_cena)

    video_bruto = "temp_build/video_sem_trilha.mp4"
    video_final = concatenate_videoclips(clipes, method="compose")
    duracao_video = video_final.duration
    video_final.write_videofile(video_bruto, fps=24, codec="libx264", audio_codec="aac")

    print("Adicionando trilha instrumental ambiente...")
    trilha_wav = "temp_build/trilha_ambiente.wav"
    gerar_trilha_ambiente(duracao_video, trilha_wav)

    subprocess.run([
        "ffmpeg", "-y",
        "-i", video_bruto,
        "-i", trilha_wav,
        "-filter_complex",
        "[0:a]volume=1.0[voz];[1:a]volume=0.11[musica];[voz][musica]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        arquivo_saida
    ], check=True)

    return arquivo_saida


def publicar_no_youtube(youtube, arquivo_video, dados_roteiro):
    """Faz o upload automático do vídeo para o canal."""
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
            print(f"Enviando vídeo: {int(status.progress() * 100)}%")

    print(f"Vídeo publicado com sucesso! ID: {response['id']}")


if __name__ == "__main__":
    print(f"[{datetime.now()}] Iniciando produção autônoma...")
    yt = autenticar_youtube()
    ultimos = listar_ultimos_videos(yt)
    roteiro = criar_roteiro_humanizado(ultimos)
    video_mp4 = montar_video(roteiro)
    publicar_no_youtube(yt, video_mp4, roteiro)
