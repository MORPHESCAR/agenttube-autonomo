import os
import re
import json
import asyncio
import textwrap
from datetime import datetime
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

import edge_tts
from google import genai
from google.genai import types
from crewai import Agent, Task, Crew, Process

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Compatibilidade com MoviePy 1.x e 2.x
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
MODELO_IMAGEM = "gemini-3.1-flash-image"
VOZ_NARRADOR = "pt-BR-AntonioNeural"  # Voz masculina acolhedora e natural


def autenticar_youtube():
    """Autentica no YouTube sem abrir navegador (usando token.json salvo)."""
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            # Só abre o navegador na 1ª vez no seu PC para gerar o token.json
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())

    return build("youtube", "v3", credentials=creds)


def listar_ultimos_videos(youtube, max_results=10):
    """Lê os últimos títulos do canal para a IA nunca repetir temas."""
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
    """Executa a equipe de 3 agentes (Roteirista -> Revisor Humanizador -> Diretor/SEO)."""
    historico_str = "\n- ".join(titulos_anteriores)

    # AGENTE 1: Roteirista Bíblico e Psicológico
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

    # AGENTE 2: Revisor de Humanização (O Toque Humano)
    humanizador = Agent(
        role="Editor-Chefe de Oratória e Humanização de Texto",
        goal="Reescrever o roteiro para soar 100% humano, íntimo, falado de coração para coração, eliminando qualquer traço de texto gerado por IA.",
        backstory=(
            "Você é especialista em comunicação falada e aconselhamento pastoral. Você odeia frases "
            "robóticas como 'Neste vídeo vamos explorar', 'Em conclusão', 'É fundamental ressaltar' ou "
            "listas engessadas. Você usa ritmo natural de conversa, pausas emocionais, perguntas retóricas "
            "sinceras, variação no tamanho das frases e vocabulário acolhedor em português do Brasil."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    # AGENTE 3: Diretor Visual e Especialista em SEO do YouTube
    diretor_seo = Agent(
        role="Diretor de Arte Audiovisual e Estrategista de SEO para YouTube",
        goal="Dividir o roteiro humanizado em cenas visuais e estruturar os metadados finais em JSON válido.",
        backstory=(
            "Você transforma roteiros narrados em cenas cinematográficas contemplativas e cria títulos "
            "magnéticos, descrições acolhedoras com referência bíblica e tags estratégicas."
        ),
        llm=MODELO_TEXTO,
        verbose=True
    )

    tarefa_roteiro = Task(
        description=(
            f"Estes são os vídeos já publicados no canal (NÃO repita estes temas):\n- {historico_str}\n\n"
            "Escolha um tema inédito e profundo envolvendo inspiração diária, pregação bíblica "
            "ou psicologia com base bíblica (ex: cura da alma, medo do futuro, descanso em Deus, "
            "resiliência emocional na Bíblia, vencer a culpa, propósito na dor).\n"
            "Escreva um roteiro narrado de aproximadamente 280 a 350 palavras (cerca de 2 minutos de áudio), "
            "contendo uma abertura que prenda a atenção pela empatia, uma reflexão bíblica contextualizada, "
            "uma aplicação psicológica prática para o dia de hoje e um encerramento acolhedor."
        ),
        expected_output="Roteiro completo em português com abertura, desenvolvimento bíblico-psicológico e fechamento.",
        agent=roteirista
    )

    tarefa_humanizacao = Task(
        description=(
            "Revise completamente o roteiro produzido na etapa anterior para deixá-lo o mais humano possível:\n"
            "1. Remova qualquer introdução artificial ('Olá pessoal, bem-vindos', 'Neste vídeo vamos ver'). Comece direto no sentimento ou na cena.\n"
            "2. Substitua palavras rebuscadas ou acadêmicas por linguagem falada, calorosa e autêntica.\n"
            "3. Adicione vírgulas e pontos estratégicos que criem pausas naturais na leitura em voz alta.\n"
            "4. Garanta que pareça um mentor sábio conversando pessoalmente com quem está ouvindo num dia difícil."
        ),
        expected_output="Texto final da narração totalmente humanizado, fluido e pronto para ser falado.",
        agent=humanizador,
        context=[tarefa_roteiro]
    )

    tarefa_json = Task(
        description=(
            "Com base EXCLUSIVAMENTE no roteiro humanizado da etapa anterior, divida a narração em 6 cenas sequenciais "
            "e gere os metadados do YouTube.\n"
            "Responda APENAS com um objeto JSON válido (sem texto antes ou depois) seguindo exatamente esta estrutura:\n"
            "{\n"
            '  "titulo": "Título magnético com até 68 caracteres",\n'
            '  "descricao": "Descrição acolhedora com o versículo-chave, reflexão e chamada para inscrição",\n'
            '  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],\n'
            '  "cenas": [\n'
            '    {\n'
            '      "narracao": "Trecho exato da narração desta cena em português",\n'
            '      "prompt_imagem": "Descrição visual cinematográfica em inglês, sem texto na imagem, iluminação dourada contemplativa, estilo fotografia realista 16:9"\n'
            "    }\n"
            "  ]\n"
            "}"
        ),
        expected_output="JSON válido contendo titulo, descricao, tags e a lista de 6 cenas.",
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
        raise ValueError(f"Não foi possível extrair JSON da resposta dos agentes:\n{resultado}")
    return json.loads(match.group(0))


async def sintetizar_voz(texto, caminho_mp3):
    """Gera o áudio narrado de cada cena usando Edge-TTS."""
    comunicador = edge_tts.Communicate(texto, VOZ_NARRADOR, rate="-4%")
    await comunicador.save(caminho_mp3)


def gerar_imagem_cena(client, prompt_imagem, texto_fallback, caminho_png):
    """Gera imagem via Gemini; se houver limite de cota, cria um slide cinematográfico elegante."""
    try:
        response = client.models.generate_content(
            model=MODELO_IMAGEM,
            contents=prompt_imagem,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"])
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                with open(caminho_png, "wb") as f:
                    f.write(part.inline_data.data)
                img = Image.open(caminho_png).convert("RGB").resize((1920, 1080))
                img.save(caminho_png)
                return
    except Exception as e:
        print(f"Usando fundo contemplativo alternativo ({e})")

    # Fallback elegante em degradê escuro e dourado (identidade do canal)
    img = Image.new("RGB", (1920, 1080), color=(18, 22, 30))
    draw = ImageDraw.Draw(img)
    for y in range(1080):
        r = int(18 + (y / 1080) * 14)
        g = int(22 + (y / 1080) * 16)
        b = int(30 + (y / 1080) * 22)
        draw.line([(0, y), (1920, y)], fill=(r, g, b))

    draw.rectangle([140, 140, 1780, 940], outline=(184, 155, 94), width=3)
    linhas = textwrap.wrap(texto_fallback, width=48)[:4]
    y_texto = 420
    for linha in linhas:
        draw.text((220, y_texto), linha, fill=(235, 225, 200))
        y_texto += 65
    img.save(caminho_png)


def montar_video(dados_roteiro, arquivo_saida="video_diario.mp4"):
    """Sincroniza áudio e imagens de todas as cenas e renderiza o MP4 Full HD."""
    os.makedirs("temp_build", exist_ok=True)
    client_genai = genai.Client()
    clipes = []

    for idx, cena in enumerate(dados_roteiro["cenas"], start=1):
        mp3_path = f"temp_build/cena_{idx}.mp3"
        png_path = f"temp_build/cena_{idx}.png"

        print(f"Produzindo cena {idx}/{len(dados_roteiro['cenas'])}...")
        asyncio.run(sintetizar_voz(cena["narracao"], mp3_path))
        gerar_imagem_cena(client_genai, cena["prompt_imagem"], cena["narracao"], png_path)

        audio = AudioFileClip(mp3_path)
        img_clip = ImageClip(png_path)

        # Compatibilidade MoviePy 1.x e 2.x
        if hasattr(img_clip, "with_duration"):
            clipe = img_clip.with_duration(audio.duration).with_audio(audio)
        else:
            clipe = img_clip.set_duration(audio.duration).set_audio(audio)

        clipes.append(clipe)

    video_final = concatenate_videoclips(clipes, method="compose")
    video_final.write_videofile(arquivo_saida, fps=24, codec="libx264", audio_codec="aac")
    return arquivo_saida


def publicar_no_youtube(youtube, arquivo_video, dados_roteiro):
    """Faz o upload automático do vídeo para o canal."""
    corpo = {
        "snippet": {
            "title": dados_roteiro["titulo"][:95],
            "description": dados_roteiro["descricao"],
            "tags": dados_roteiro["tags"],
            "categoryId": "22"  # Pessoas e Blogs / Desenvolvimento Pessoal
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