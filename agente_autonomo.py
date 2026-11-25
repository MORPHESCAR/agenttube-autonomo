"""Gera um vídeo vertical (versículo + reflexão) e publica no YouTube.

Uso:  python agente_autonomo.py          gera e publica
      python agente_autonomo.py --teste  só gera o vídeo
"""
import asyncio
import os
import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
SAIDA = BASE / "saida"
VOZ = "pt-BR-AntonioNeural"
PRIVACIDADE = "public"
LARGURA, ALTURA = 1080, 1920

# (referência, versículo, reflexão, cor de cima, cor de baixo)
TEMAS = [
    ("Salmos 23:1", "O Senhor é o meu pastor; nada me faltará.",
     "Quem é cuidado pelo Pastor não precisa caminhar com medo. Em que área você precisa confiar nele hoje?",
     (14, 40, 65), (40, 110, 100)),
    ("Salmos 46:1", "Deus é o nosso refúgio e fortaleza, socorro bem presente na angústia.",
     "A angústia pode chegar, mas você não está sozinho. Corra para Deus antes de correr para o desespero.",
     (35, 20, 60), (120, 60, 90)),
    ("Salmos 37:5", "Entrega o teu caminho ao Senhor; confia nele, e ele tudo fará.",
     "Entregar é soltar o controle. O que você ainda está segurando sozinho?",
     (60, 30, 20), (160, 100, 40)),
    ("Provérbios 3:5", "Confia no Senhor de todo o teu coração e não te estribes no teu próprio entendimento.",
     "Nem tudo vai fazer sentido agora. Confie assim mesmo e dê o próximo passo.",
     (10, 30, 50), (60, 80, 140)),
    ("Josué 1:9", "Esforça-te e tem bom ânimo; não pasmes, nem te espantes, porque o Senhor, teu Deus, é contigo, por onde quer que andares.",
     "Coragem não é ausência de medo. É avançar sabendo quem vai com você.",
     (20, 45, 30), (110, 130, 50)),
    ("Mateus 11:28", "Vinde a mim, todos os que estais cansados e oprimidos, e eu vos aliviarei.",
     "Jesus não pede que você se arrume antes. Ele convida você do jeito que está, cansado.",
     (25, 25, 55), (90, 90, 130)),
    ("Filipenses 4:13", "Posso todas as coisas em Cristo que me fortalece.",
     "Paulo escreveu isso aprendendo a viver na fartura e na falta. A força de Cristo sustenta você nos dois.",
     (55, 15, 25), (150, 70, 50)),
]


def escolher_tema():
    # muda a cada 12 horas, sem precisar guardar estado entre execuções
    periodo = int(datetime.now(timezone.utc).timestamp() // (12 * 3600))
    return TEMAS[periodo % len(TEMAS)]


def fonte(tamanho):
    for caminho in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                    "C:/Windows/Fonts/georgiab.ttf"):
        if Path(caminho).exists():
            return ImageFont.truetype(caminho, tamanho)
    raise FileNotFoundError("Fonte não encontrada (instale fonts-dejavu-core).")


def criar_imagem(ref, verso, cor1, cor2, destino):
    faixa = Image.new("RGB", (1, ALTURA))
    for y in range(ALTURA):
        t = y / (ALTURA - 1)
        faixa.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(cor1, cor2)))
    img = faixa.resize((LARGURA, ALTURA))
    d = ImageDraw.Draw(img)
    texto = textwrap.fill(f"“{verso}”", width=24)
    centro = (LARGURA / 2, ALTURA / 2 - 80)
    d.multiline_text(centro, texto, font=fonte(62), fill="white", anchor="mm",
                     align="center", spacing=24, stroke_width=2, stroke_fill="black")
    base = d.multiline_textbbox(centro, texto, font=fonte(62), anchor="mm", spacing=24)[3]
    d.text((LARGURA / 2, base + 100), ref, font=fonte(46), fill=(255, 215, 120), anchor="mm")
    img.save(destino)


async def narrar(texto, destino):
    await edge_tts.Communicate(texto, VOZ, rate="-5%").save(str(destino))


def renderizar(imagem, audio, destino):
    zoom = ("scale=2160:3840,zoompan=z='min(zoom+0.0003,1.15)':d=1:"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30",
                    "-i", str(imagem), "-i", str(audio), "-vf", zoom,
                    "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
                    "-shortest", str(destino)], check=True)


def publicar(video, ref, verso, reflexao):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    token = BASE / "token.json"
    if not token.exists():
        conteudo = os.getenv("GOOGLE_TOKEN_JSON")
        if not conteudo:
            raise RuntimeError("Sem token.json e sem o secret GOOGLE_TOKEN_JSON.")
        token.write_text(conteudo, encoding="utf-8")
    cred = Credentials.from_authorized_user_file(str(token))
    if not cred.valid:
        cred.refresh(Request())

    youtube = build("youtube", "v3", credentials=cred)
    corpo = {
        "snippet": {"title": f"{ref} | Palavra para hoje #Shorts",
                    "description": f"{verso} ({ref})\n\n{reflexao}",
                    "tags": ["bíblia", "versículo", "fé", "reflexão"],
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
    if situacao != "public":
        raise RuntimeError(f"Vídeo enviado, mas não ficou público (status: {situacao}): {link}")
    print(f"Publicado no canal: {link}")


def main():
    SAIDA.mkdir(exist_ok=True)
    ref, verso, reflexao, cor1, cor2 = escolher_tema()
    imagem, audio, video = SAIDA / "fundo.png", SAIDA / "voz.mp3", SAIDA / "video.mp4"
    print(f"Tema: {ref}")
    criar_imagem(ref, verso, cor1, cor2, imagem)
    asyncio.run(narrar(f"{verso} {ref.replace(':', ', versículo ')}. {reflexao}", audio))
    renderizar(imagem, audio, video)
    print(f"Vídeo gerado: {video}")
    if "--teste" not in sys.argv:
        publicar(video, ref, verso, reflexao)


if __name__ == "__main__":
    main()
