"""Cria a miniatura (thumbnail) do video principal e envia ao YouTube.

Regras da miniatura: poucos elementos (foto do tema + uma frase curta), alto contraste
(foto escurecida, texto branco com contorno preto e uma palavra em amarelo).

Uso no agente_autonomo.py:

    from miniatura import miniatura_do_video          # no topo, junto dos imports

    link = publicar(youtube, video, m["titulo"], descricao)
    miniatura_do_video(youtube, link, m, SAIDA)       # logo depois do publicar

Se algo falhar, so imprime o motivo e devolve False. Nunca derruba a publicacao.
Usa PIXABAY_API_KEY (opcional) para buscar a foto; sem ela, usa um fundo escuro com brilho.
"""
import json
import os
import random
import re
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

LARGURA, ALTURA = 1280, 720
AMARELO = (255, 212, 0)
FONTES = [
    str(Path(__file__).resolve().parent / "fontes" / "Montserrat-Black.ttf"),      # a mesma letra da legenda
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
    "arialbd.ttf",
]
MAX_PALAVRAS = 6


def _fonte(tamanho):
    for caminho in FONTES:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(tamanho)


SOLTAS = {"que", "de", "do", "da", "dos", "das", "o", "a", "os", "as", "e", "em", "no", "na", "um", "uma",
          "para", "por", "com", "se", "ou", "ao"}


def frase_da_miniatura(titulo):
    """Plano B quando o Gemini nao entregou uma frase: encurta o titulo sem cortar no meio."""
    t = re.sub(r"\([^)]*\)", "", titulo)            # tira "(Mateus 11:28-30)"
    t = re.split(r"[:;?!.\u2014\u2013]\s|\s-\s", t)[0]  # fica com o primeiro trecho
    palavras = t.split()[:5]
    while len(palavras) > 2 and palavras[-1].lower().strip(",") in SOLTAS:
        palavras.pop()
    return " ".join(palavras).upper()


def _baixar_foto(termos, chave):
    for termo in termos:
        try:
            q = urllib.parse.urlencode({
                "key": chave, "q": termo, "image_type": "photo", "orientation": "horizontal",
                "min_width": 1280, "safesearch": "true", "per_page": 15})
            req = urllib.request.Request("https://pixabay.com/api/?" + q, headers={"User-Agent": "Mozilla/5.0"})
            hits = json.load(urllib.request.urlopen(req, timeout=30)).get("hits", [])
            if not hits:
                continue
            h = random.choice(hits[:10])
            req = urllib.request.Request(h.get("largeImageURL") or h["webformatURL"],
                                         headers={"User-Agent": "Mozilla/5.0"})
            return Image.open(BytesIO(urllib.request.urlopen(req, timeout=60).read())).convert("RGB")
        except Exception as e:
            print("Miniatura: foto indisponivel:", str(e)[:120])
    return None


def _fundo_liso():
    """Degrade escuro com um brilho na direita, para quando nao ha foto."""
    img = Image.new("RGB", (LARGURA, ALTURA))
    px = img.load()
    for x in range(LARGURA):
        for y in range(ALTURA):
            d = (((x - 980) / 700) ** 2 + ((y - 300) / 520) ** 2) ** 0.5
            brilho = max(0.0, 1 - d)
            px[x, y] = (int(14 + 70 * brilho), int(22 + 95 * brilho), int(48 + 150 * brilho))
    return img


def _cobrir(img):
    """Redimensiona e corta para 1280x720 sem deformar."""
    escala = max(LARGURA / img.width, ALTURA / img.height)
    img = img.resize((round(img.width * escala), round(img.height * escala)), Image.LANCZOS)
    x, y = (img.width - LARGURA) // 2, (img.height - ALTURA) // 2
    return img.crop((x, y, x + LARGURA, y + ALTURA))


def _escurecer(img):
    img = ImageEnhance.Color(img).enhance(1.2)
    img = ImageEnhance.Contrast(img).enhance(1.1)
    img = ImageEnhance.Brightness(img).enhance(0.92)
    # sombra forte a esquerda (onde fica o texto), mais leve a direita
    sombra = Image.new("L", (LARGURA, 1))
    for x in range(LARGURA):
        sombra.putpixel((x, 0), int(205 * max(0.0, 1 - max(0.0, x / LARGURA - 0.3) / 0.45)))
    sombra = sombra.resize((LARGURA, ALTURA))
    preto = Image.new("RGB", (LARGURA, ALTURA), (0, 0, 0))
    return Image.composite(preto, img, sombra)


def _quebrar(palavras, fonte, largura_max):
    linhas, atual = [], []
    for p in palavras:
        teste = " ".join(atual + [p])
        if atual and fonte.getlength(teste) > largura_max:
            linhas.append(atual)
            atual = [p]
        else:
            atual.append(p)
    if atual:
        linhas.append(atual)
    return linhas


def _desenhar_frase(img, frase):
    palavras = frase.upper().split()[:MAX_PALAVRAS]
    if not palavras:
        return img
    margem, largura_max, altura_max = 70, 800, 520
    for tamanho in range(190, 59, -6):
        fonte = _fonte(tamanho)
        linhas = _quebrar(palavras, fonte, largura_max)
        passo = int(tamanho * 1.12)
        if len(linhas) <= 3 and len(linhas) * passo <= altura_max:
            break
    contorno = max(4, tamanho // 12)
    topo = (ALTURA - len(linhas) * passo) // 2
    destaque = len(palavras) - 1          # a ultima palavra fica em amarelo
    d, indice = ImageDraw.Draw(img), 0
    for n, linha in enumerate(linhas):
        x, y = margem, topo + n * passo
        for p in linha:
            cor = AMARELO if indice == destaque else (255, 255, 255)
            d.text((x, y), p, font=fonte, fill=cor, stroke_width=contorno, stroke_fill=(0, 0, 0))
            x += fonte.getlength(p + " ")
            indice += 1
    return img


def criar_miniatura(frase, destino, termos=(), chave_pixabay=None):
    """Gera a miniatura em `destino` (JPEG 1280x720). Devolve True se deu certo."""
    try:
        foto = _baixar_foto([t for t in termos if isinstance(t, str)][:3], chave_pixabay) if chave_pixabay else None
        base = _cobrir(foto) if foto else _fundo_liso()
        img = _desenhar_frase(_escurecer(base), frase)
        img.save(destino, "JPEG", quality=92)
        return os.path.getsize(destino) < 2_000_000
    except Exception as e:
        print("Falha ao criar miniatura:", str(e)[:200])
        return False


def enviar_miniatura(youtube, link, arquivo):
    try:
        from googleapiclient.http import MediaFileUpload
        achado = re.search(r"(?:youtu\.be/|v=)([\w-]{11})", str(link))
        if not achado:
            print("Miniatura: nao achei o id do video em", link)
            return False
        youtube.thumbnails().set(
            videoId=achado.group(1),
            media_body=MediaFileUpload(str(arquivo), mimetype="image/jpeg")).execute()
        print("Miniatura enviada.")
        return True
    except Exception as e:
        print("Falha ao enviar miniatura:", str(e)[:300])
        return False


def miniatura_do_video(youtube, link, m, pasta):
    """Cria e envia a miniatura. `m` e a mensagem do agente (usa m["miniatura"] se existir)."""
    try:
        frase = (m.get("miniatura") or "").strip() or frase_da_miniatura(m["titulo"])
        termos = m.get("buscas") or []
        arquivo = Path(pasta) / "miniatura.jpg"
        if not criar_miniatura(frase, arquivo, termos, os.getenv("PIXABAY_API_KEY")):
            return False
        return enviar_miniatura(youtube, link, arquivo)
    except Exception as e:
        print("Falha na miniatura:", str(e)[:200])
        return False
