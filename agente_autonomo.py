"""Publica no YouTube o vídeo completo do dia (lista MENSAGENS).

python agente_autonomo.py          gera e publica
python agente_autonomo.py --teste  só gera o vídeo
"""
import asyncio
import os
import re
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
SAIDA = BASE / "saida"
VOZ = "pt-BR-AntonioNeural"
PRIVACIDADE = "public"

# Uma mensagem por data. Para novos dias, copie o bloco { ... }, e separe com vírgula.
MENSAGENS = [
    {
        "data": "2026-11-25",
        "titulo": "Salmo 23: quem cuida de você",
        "referencia": "Salmos 23",
        "paragrafos": [
            "O Senhor é o meu pastor; nada me faltará. É assim que Davi começa o Salmo 23, e ele sabia do que estava falando, porque antes de ser rei cuidou de ovelhas.",
            "Ovelha não se guia sozinha. Ela precisa de alguém que conheça o caminho, que saiba onde há pasto e água. Davi olha para a própria vida e reconhece que também precisa ser conduzido.",
            "Repare que o salmo não promete uma estrada sem vale. Davi fala do vale da sombra da morte. O que muda é a companhia: ele diz que não temerá mal algum, porque o Senhor está com ele.",
            "Talvez você esteja atravessando um vale agora. Pode ser uma conta que não fecha, um diagnóstico, uma briga dentro de casa. Onde você tem procurado direção?",
            "Hoje, antes de dormir, converse com o seu Pastor. Conte a ele o que está pesando. E descanse sabendo que você não caminha sozinho.",
        ],
    },
]


def fonte(tamanho):
    for caminho in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                    "C:/Windows/Fonts/georgiab.ttf"):
        if Path(caminho).exists():
            return ImageFont.truetype(caminho, tamanho)
    raise FileNotFoundError("Fonte não encontrada (instale fonts-dejavu-core).")


async def narrar(texto, destino):
    await edge_tts.Communicate(texto, VOZ, rate="-5%").save(str(destino))


def publicar(video, titulo, descricao):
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
        "snippet": {"title": titulo[:100],
                    "description": descricao,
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


def mensagem_de_hoje():
    hoje = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()  # Brasília
    for m in MENSAGENS:
        if m["data"] == hoje:
            return m
    raise RuntimeError(f"Não há mensagem com a data {hoje} na lista MENSAGENS.")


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
    m = mensagem_de_hoje()
    print(f"Vídeo completo: {m['titulo']}")
    trechos = [t for paragrafo in m["paragrafos"] for t in dividir(paragrafo)]
    partes = []
    for i, trecho in enumerate(trechos):
        imagem, audio = SAIDA / f"tela{i:03}.png", SAIDA / f"voz{i:03}.mp3"
        parte = SAIDA / f"parte{i:03}.mp4"
        criar_tela(trecho, m["referencia"], imagem)
        asyncio.run(narrar(trecho, audio))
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
    if not teste:
        publicar(video, m["titulo"], f"{m['referencia']}\n\n" + "\n\n".join(m["paragrafos"]))


def main():
    SAIDA.mkdir(exist_ok=True)
    gerar_completo("--teste" in sys.argv)


if __name__ == "__main__":
    main()
