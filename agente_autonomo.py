import os
import re
import json
import math
import time
import wave
import random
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
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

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

# Modulação mais grave, serena e encorpada (estilo conselheiro / locutor reflexivo)
VOZ_NARRADOR = "pt-BR-FabioNeural"
TOM_VOZ = "-10Hz"
VELOCIDADE_VOZ = "-3%"

USER_AGENT = "MentesInspiradorasStudio/2.0 (contact@mentesinspiradoras.local)"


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
            "Você domina a psicologia humana (regulação emocional, luto, ansiedade, saudade, propósito) "
            "e as Escrituras Sagradas. Você conecta histórias e versículos bíblicos às dores reais "
            "das pessoas de hoje, sem clichês superficiais."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    humanizador = Agent(
        role="Editor-Chefe de Oratória e Humanização de Texto",
        goal="Reescrever o roteiro para soar 100% humano, íntimo, sereno e falado de coração para coração.",
        backstory=(
            "Você é especialista em comunicação falada e aconselhamento pastoral. Você elimina frases "
            "robóticas como 'Neste vídeo vamos explorar', 'Em conclusão' ou listas engessadas. "
            "Você usa ritmo natural de conversa, pausas emocionais e vocabulário caloroso em português."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    diretor_seo = Agent(
        role="Diretor de Arte Audiovisual e Estrategista de SEO para YouTube",
        goal="Dividir o roteiro humanizado em 10 cenas visuais contemplativas e gerar o JSON final.",
        backstory=(
            "Você cria prompts visuais cinematográficos em inglês (montanhas com névoa, luz dourada, "
            "oceano sereno, livros antigos, silhuetas ao entardecer, natureza contemplativa) "
            "e metadados magnéticos para o YouTube."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    tarefa_roteiro = Task(
        description=(
            f"Estes são os vídeos já publicados no canal (NÃO repita estes temas):\n- {historico_str}\n\n"
            "Escolha um tema inédito e profundo envolvendo inspiração diária, sabedoria bíblica "
            "ou psicologia emocional com base bíblica.\n"
            "Escreva um roteiro narrado de aproximadamente 270 a 330 palavras (cerca de 2 minutos), "
            "com abertura empática, reflexão bíblica contextualizada, aplicação psicológica prática "
            "e encerramento sereno."
        ),
        expected_output="Roteiro completo em português.",
        agent=roteirista
    )

    tarefa_humanizacao = Task(
        description=(
            "Revise completamente o roteiro anterior para deixá-lo o mais humano e natural possível:\n"
            "1. Comece direto na reflexão ou no sentimento, sem clichês robóticos.\n"
            "2. Use frases fluidas com pausas naturais de respiração (vírgulas e pontos bem posicionados).\n"
            "3. Mantenha um tom acolhedor, maduro e profundo."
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
            '      "prompt_imagem": "Cinematic photorealistic wide shot, misty mountains at dawn, warm golden light, serene contemplative atmosphere, 8k, no text, no watermark"\n'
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
    """Gera a narração com modulação grave, serena e pausada."""
    try:
        comunicador = edge_tts.Communicate(texto, VOZ_NARRADOR, rate=VELOCIDADE_VOZ, pitch=TOM_VOZ)
        await comunicador.save(caminho_mp3)
    except Exception:
        comunicador = edge_tts.Communicate(texto, "pt-BR-AntonioNeural", rate="-4%", pitch="-8Hz")
        await comunicador.save(caminho_mp3)


def carregar_fonte(tamanho):
    """Carrega fonte limpa no Linux ou Windows."""
    caminhos = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf"
    ]
    for caminho in caminhos:
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    return ImageFont.load_default()


def aplicar_gradacao_cinema(img):
    """Aplica contraste suave e tom cinematográfico acolhedor nas imagens."""
    img = ImageEnhance.Contrast(img).enhance(1.08)
    img = ImageEnhance.Color(img).enhance(1.05)
    return img


def preparar_imagem_sem_marca(bytes_imagem, caminho_png):
    """Recorta 5% das bordas para eliminar marcas d'água e ajusta para 1920x1080."""
    img = Image.open(BytesIO(bytes_imagem)).convert("RGB")
    w, h = img.size
    margem_x = int(w * 0.05)
    margem_y = int(h * 0.05)
    img_cortada = img.crop((margem_x, margem_y, w - margem_x, h - margem_y))
    img_final = aplicar_gradacao_cinema(img_cortada.resize((1920, 1080), Image.LANCZOS))
    img_final.save(caminho_png, quality=95)


def buscar_foto_real_wikimedia(indice_cena, caminho_png):
    """Busca fotografias reais contemplativas em alta definição no Wikimedia Commons."""
    temas = [
        "misty mountains morning clouds fog",
        "ocean waves beach sunset horizon",
        "sunlight through forest trees golden hour",
        "open book pages warm light",
        "calm lake reflection sunrise mountains",
        "autumn path trees sunlight park",
        "golden wheat field sunset sky",
        "desert dunes dawn golden light",
        "waterfall forest peaceful nature",
        "starry night sky silhouette mountain"
    ]
    busca = temas[(indice_cena - 1) % len(temas)]
    api_url = (
        "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch=filetype:bitmap+{urllib.parse.quote(busca)}"
        "&gsrnamespace=6&gsrlimit=10&prop=imageinfo&iiprop=url|size&iiurlwidth=1920&format=json"
    )
    resp = requests.get(api_url, headers={"User-Agent": USER_AGENT}, timeout=25)
    dados = resp.json()
    paginas = list(dados.get("query", {}).get("pages", {}).values())
    random.shuffle(paginas)

    for pag in paginas:
        info = pag.get("imageinfo", [{}])[0]
        url_img = info.get("thumburl") or info.get("url")
        largura_orig = info.get("width", 0)
        if largura_orig and largura_orig < 900:
            continue
        if url_img and any(url_img.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png")):
            img_resp = requests.get(url_img, headers={"User-Agent": USER_AGENT}, timeout=30)
            if img_resp.status_code == 200 and len(img_resp.content) > 30000:
                img = Image.open(BytesIO(img_resp.content)).convert("RGB").resize((1920, 1080), Image.LANCZOS)
                img = aplicar_gradacao_cinema(img)
                img.save(caminho_png, quality=95)
                return True
    return False


def gerar_imagem_base(client, prompt_imagem, indice_cena, caminho_png):
    """Gera ou obtém imagem HD realista em 100% das cenas, sem marcas d'água."""
    prompt_enriquecido = (
        f"{prompt_imagem}, cinematic film still, moody warm lighting, photorealistic 16:9, "
        "shallow depth of field, no text, no watermark"
    )

    # Camada 1: Gemini Image (se ativo na conta)
    try:
        response = client.models.generate_content(
            model=MODELO_IMAGEM,
            contents=prompt_enriquecido,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"])
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                preparar_imagem_sem_marca(part.inline_data.data, caminho_png)
                print("  -> Cena gerada via Gemini.")
                return
    except Exception:
        pass

    # Camada 2: Pollinations IA (Flux) com pausa anti-bloqueio
    try:
        time.sleep(4)
        prompt_url = urllib.parse.quote(prompt_enriquecido[:350])
        seed = (abs(hash(prompt_imagem)) + indice_cena * 97) % 999999
        url = f"https://image.pollinations.ai/prompt/{prompt_url}?width=1920&height=1080&model=flux&seed={seed}&nologo=true"
        resp = requests.get(url, headers={"User-Agent": f"Mozilla/5.0 (Frame {indice_cena})"}, timeout=45)
        if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/") and len(resp.content) > 20000:
            preparar_imagem_sem_marca(resp.content, caminho_png)
            print("  -> Cena cinematográfica gerada via IA.")
            return
    except Exception:
        pass

    # Camada 3: Fotografia real HD contemplativa via Wikimedia Commons
    try:
        if buscar_foto_real_wikimedia(indice_cena, caminho_png):
            print("  -> Fotografia real HD carregada.")
            return
    except Exception as e:
        print(f"  -> Aviso ao buscar foto: {e}")

    # Camada 4: Fundo atmosférico dourado (último recurso)
    img = Image.new("RGB", (1920, 1080), color=(16, 20, 28))
    draw = ImageDraw.Draw(img)
    for y in range(1080):
        fator = y / 1080
        draw.line([(0, y), (1920, y)], fill=(int(18 + fator * 36), int(22 + fator * 28), int(32 + fator * 20)))
    img.save(caminho_png, quality=95)


def dividir_em_legendas(texto, max_chars=84):
    """Divide a narração em frases curtas para legenda discreta estilo cinema."""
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


def criar_camada_legenda_cinema(texto_legenda):
    """Cria legenda elegante estilo cinema na base, sem caixas pesadas cobrindo a cena."""
    largura, altura = 1920, 1080
    overlay = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Gradiente suave apenas nos últimos 180px inferiores para leitura perfeita
    for i in range(180):
        alpha = int((i / 180) * 145)
        y = altura - 180 + i
        draw.line([(0, y), (largura, y)], fill=(8, 10, 15, alpha))

    fonte = carregar_fonte(38)
    linhas = textwrap.wrap(texto_legenda, width=54)[:2]
    y_texto = altura - 58 - (len(linhas) * 48)

    for linha in linhas:
        bbox = draw.textbbox((0, 0), linha, font=fonte)
        w_texto = bbox[2] - bbox[0]
        x_texto = (largura - w_texto) // 2
        draw.text((x_texto + 2, y_texto + 2), linha, font=fonte, fill=(0, 0, 0, 235))
        draw.text((x_texto, y_texto), linha, font=fonte, fill=(246, 244, 238, 245))
        y_texto += 48

    return overlay


def aplicar_legenda_e_zoom(img_base, camada_legenda, escala, deslocamento_x, caminho_frame):
    """Aplica movimento suave de câmera (zoom + leve pan) e legenda cinema."""
    largura, altura = 1920, 1080
    nova_w = int(largura * escala)
    nova_h = int(altura * escala)
    img_zoom = img_base.resize((nova_w, nova_h), Image.BILINEAR)
    max_shift = max(0, (nova_w - largura) // 2)
    left = max(0, min(nova_w - largura, max_shift + int(deslocamento_x * max_shift)))
    top = (nova_h - altura) // 2
    frame = img_zoom.crop((left, top, left + largura, top + altura)).convert("RGBA")
    final = Image.alpha_composite(frame, camada_legenda).convert("RGB")
    final.save(caminho_frame, quality=90)


def obter_trilha_sonora_emocional(duracao_segundos):
    """Baixa trilha real de piano emocional/clássico ou sintetiza piano melódico."""
    # Tentativa 1: Trilha real de piano contemplativo no Wikimedia Commons (sem chave)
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
                if any(url_audio.lower().endswith(ext) for ext in (".ogg", ".mp3", ".wav")) and 350000 < tamanho < 14000000:
                    ext = os.path.splitext(url_audio)[1].lower()
                    caminho_trilha = f"temp_build/trilha_piano_real{ext}"
                    audio_resp = requests.get(url_audio, headers={"User-Agent": USER_AGENT}, timeout=40)
                    if audio_resp.status_code == 200 and len(audio_resp.content) > 350000:
                        with open(caminho_trilha, "wb") as f:
                            f.write(audio_resp.content)
                        print("  -> Trilha instrumental real de piano carregada!")
                        return caminho_trilha
        except Exception:
            continue

    # Tentativa 2: Arpejo melódico de piano e cordas (Am -> F -> C -> G)
    print("  -> Gerando trilha melódica de piano e cordas...")
    caminho_wav = "temp_build/trilha_piano_melodica.wav"
    sample_rate = 22050
    total_samples = int((duracao_segundos + 3) * sample_rate)

    # Acordes emocionais: Am (A2,E3,A3,C4,E4), F (F2,C3,F3,A3,C4), C (C3,G3,C4,E4,G4), G (G2,D3,G3,B3,D4)
    acordes = [
        [110.00, 164.81, 220.00, 261.63, 329.63],
        [87.31,  130.81, 174.61, 220.00, 261.63],
        [130.81, 196.00, 261.63, 329.63, 392.00],
        [98.00,  146.83, 196.00, 246.94, 293.66],
    ]
    padrao_arpejo = [0, 1, 2, 3, 4, 3, 2, 1]
    duracao_nota = 0.65  # ~92 notas por minuto (andamento calmo)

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
                envelope_geral = min(1.0, t / 3.0) * min(1.0, max(0.0, (duracao_segundos + 2.0 - t) / 3.5))

                indice_nota_total = int(t / duracao_nota)
                t_local = t - (indice_nota_total * duracao_nota)
                acorde_atual = acordes[(indice_nota_total // 8) % len(acordes)]
                freq_nota = acorde_atual[padrao_arpejo[indice_nota_total % len(padrao_arpejo)]]

                # Timbre suave de piano com ataque rápido e decaimento natural
                env_piano = min(1.0, t_local / 0.025) * math.exp(-2.6 * t_local)
                som_piano = (
                    math.sin(2 * math.pi * freq_nota * t) * 0.65 +
                    math.sin(2 * math.pi * freq_nota * 2 * t) * 0.25 +
                    math.sin(2 * math.pi * freq_nota * 3 * t) * 0.10
                ) * env_piano

                # Cama suave de cordas sustentadas no baixo
                freq_baixo = acorde_atual[0]
                som_cordas = (
                    math.sin(2 * math.pi * freq_baixo * t) * 0.35 +
                    math.sin(2 * math.pi * acorde_atual[2] * t) * 0.22
                )

                valor = int(max(-32767, min(32767, (som_piano + som_cordas) * 6200 * envelope_geral)))
                buffer.extend(struct.pack("<h", valor))
            wav_file.writeframes(buffer)

    return caminho_wav


def montar_video(dados_roteiro, arquivo_saida="video_diario.mp4"):
    """Monta o vídeo Full HD com voz grave de estúdio, cenas reais e trilha melódica."""
    os.makedirs("temp_build", exist_ok=True)
    client_genai = genai.Client()
    clipes = []

    for idx, cena in enumerate(dados_roteiro["cenas"], start=1):
        mp3_path = f"temp_build/cena_{idx}.mp3"
        base_png = f"temp_build/cena_{idx}_base.png"

        print(f"Produzindo cena {idx}/{len(dados_roteiro['cenas'])}...")
        asyncio.run(sintetizar_voz(cena["narracao"], mp3_path))
        gerar_imagem_base(client_genai, cena["prompt_imagem"], idx, base_png)

        audio = AudioFileClip(mp3_path)
        duracao_total = audio.duration
        img_base = Image.open(base_png).convert("RGB")

        blocos_legenda = dividir_em_legendas(cena["narracao"])
        total_chars = max(1, sum(len(b) for b in blocos_legenda))
        subclipes = []
        progresso_tempo = 0.0
        direcao_pan = 1 if idx % 2 == 0 else -1

        for sub_idx, bloco in enumerate(blocos_legenda, start=1):
            dur_sub = duracao_total * (len(bloco) / total_chars)
            camada_leg = criar_camada_legenda_cinema(bloco)
            passos = max(1, int(math.ceil(dur_sub / 0.5)))
            dur_passo = dur_sub / passos

            for p in range(passos):
                fracao = (progresso_tempo + (p + 0.5) * dur_passo) / max(duracao_total, 0.1)
                escala = 1.02 + 0.07 * fracao
                deslocamento_x = direcao_pan * (fracao - 0.5) * 0.6
                frame_png = f"temp_build/cena_{idx}_sub_{sub_idx}_p_{p}.png"
                aplicar_legenda_e_zoom(img_base, camada_leg, escala, deslocamento_x, frame_png)
                subclipes.append(definir_duracao(ImageClip(frame_png), dur_passo))

            progresso_tempo += dur_sub

        clipe_cena = definir_audio(concatenate_videoclips(subclipes, method="compose"), audio)
        clipes.append(clipe_cena)

    video_bruto = "temp_build/video_sem_trilha.mp4"
    video_final = concatenate_videoclips(clipes, method="compose")
    duracao_video = video_final.duration
    video_final.write_videofile(video_bruto, fps=24, codec="libx264", audio_codec="aac")

    print("Aplicando masterização de voz grave e trilha sonora de fundo...")
    trilha_arquivo = obter_trilha_sonora_emocional(duracao_video)

    subprocess.run([
        "ffmpeg", "-y",
        "-i", video_bruto,
        "-stream_loop", "-1", "-i", trilha_arquivo,
        "-filter_complex",
        "[0:a]highpass=f=75,equalizer=f=135:t=q:w=1.2:g=4.5,equalizer=f=3100:t=q:w=1.5:g=2.5,acompressor=threshold=-18dB:ratio=3:attack=15:release=150,volume=1.08[voz];"
        "[1:a]lowpass=f=9500,volume=0.18[musica];"
        "[voz][musica]amix=inputs=2:duration=first:dropout_transition=3[aout]",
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
