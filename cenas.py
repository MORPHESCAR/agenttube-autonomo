"""Mistura vídeos reais com imagens de IA nos momentos principais, no estilo "figura pequena diante de um céu imenso".

Usa o FLUX.1 schnell no Cloudflare Workers AI (há cota diária gratuita). Secrets necessários:
  CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN
Sem eles, ou se algo falhar, devolve None e o agente segue com os vídeos do Pixabay.
"""
import base64
import json
import os
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image

MODELO = "@cf/black-forest-labs/flux-1-schnell"
ESTILO = ("photorealistic cinematic photograph, immense real clouds, one tiny lone human silhouette seen "
          "from far behind, epic sense of scale, natural volumetric light, deep teal and warm gold tones, "
          "nothing artificial, no text, no letters, no watermark")
ESTILO_REAL = ("realistic documentary photograph, ordinary people in a real everyday place, natural light, "
               "natural anatomy and hands, one clear subject, no surgical masks, no text, no letters, "
               "no watermark")

_PRONTAS = {}      # trecho -> imagem (o Short reaproveita as do vídeo completo)
_DESCRICOES = {}   # trecho -> descrição da cena em inglês


def _secret(nome):
    """Lê o secret sem espaços, quebras de linha, aspas ou "Bearer" que tenham vindo na colagem."""
    partes = [p.strip("\"'") for p in os.getenv(nome, "").split()]
    return "".join(p for p in partes if p and p != "Bearer")


def ativo():
    return bool(_secret("CLOUDFLARE_ACCOUNT_ID") and _secret("CLOUDFLARE_API_TOKEN"))


def planejar(agente, mensagem, trechos):
    """Pede ao Gemini, numa única chamada, uma cena para cada trecho narrado. Falha sem derrubar nada."""
    if not ativo():
        return
    # Reserva caso o Gemini falhe: imagem na abertura, no fechamento e a cada três trechos.
    ultimo = len(trechos) - 1
    for i, t in enumerate(trechos):
        if not (i % 3 == 0 or i == ultimo):
            _DESCRICOES[t] = ""      # "" = este trecho fica com vídeo real
    prompt = (
        "These are consecutive narration lines, in Portuguese, of a short Christian sermon video titled "
        f"'{mensagem['titulo']}' ({mensagem['referencia']}). The video mixes real stock footage (everyday life, "
        "people, concrete actions) with symbolic artwork (the opening, the Bible passage, the turn toward hope "
        "and the closing). Choose artwork for between one third and one half of the lines, always including "
        "the first and the last. For each artwork line, describe in English, in at most 25 words, a vast "
        "landscape of sky, clouds, sea, desert or mountains with a single tiny person that expresses its "
        "meaning, starting darker and ending brighter. Never depict God, Jesus or faces, and no written words. "
        "For each real footage line, use an empty string. Answer only with a JSON array of exactly "
        f"{len(trechos)} strings.\n\n" + json.dumps(trechos, ensure_ascii=False))
    try:
        chave = agente._chave_gemini()
        for modelo in agente.modelos_de_texto(chave):
            try:
                r = agente._http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}})
                cenas = agente._parse_json(r["candidates"][0]["content"]["parts"][0]["text"])
                if isinstance(cenas, list) and len(cenas) == len(trechos):
                    _DESCRICOES.update(zip(trechos, (str(c) for c in cenas)))
                    return
            except Exception as e:
                print(f"Cenas: {modelo} falhou ({str(e)[:100]})")
    except Exception as e:
        print(f"Cenas: sem roteiro visual ({str(e)[:100]})")


def gerar(trecho, termo, destino):
    """Devolve o caminho da imagem da cena, ou None se não der para criar."""
    if trecho in _PRONTAS:
        return _PRONTAS[trecho]
    descricao = _DESCRICOES.get(trecho, termo)
    if not ativo() or not descricao:
        return None
    imagem = criar(descricao, ESTILO, destino)
    if imagem:
        _PRONTAS[trecho] = imagem
    return imagem


def criar(descricao, estilo, destino):
    """Gera uma imagem no Cloudflare. Devolve o caminho, ou None se falhar."""
    if not ativo():
        return None
    url = (f"https://api.cloudflare.com/client/v4/accounts/{_secret('CLOUDFLARE_ACCOUNT_ID')}"
           f"/ai/run/{MODELO}")
    corpo = json.dumps({"prompt": f"{descricao}. {estilo}"[:2048], "steps": 4}).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=corpo, headers={
            "Authorization": f"Bearer {_secret('CLOUDFLARE_API_TOKEN')}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            dados = json.loads(r.read().decode("utf-8"))
        imagem = (dados.get("result") or dados)["image"]
        Image.open(BytesIO(base64.b64decode(imagem))).convert("RGB").save(destino)
    except Exception as e:
        print(f"Cenas: imagem não criada ({str(e)[:150]})")
        return None
    return Path(destino)


def movimento(indice, duracao, largura, altura):
    """Filtro do ffmpeg: a câmera se move devagar sobre a imagem, alternando a direção a cada cena."""
    quadros = max(2, int(duracao * 30) + 1)
    p = f"(on/{quadros})"
    meio_x, meio_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z, x, y = (
        (f"1+0.14*{p}", meio_x, meio_y),                          # aproxima
        ("1.14", f"(iw-iw/zoom)*{p}", meio_y),                    # desliza para a direita
        (f"1.14-0.14*{p}", meio_x, meio_y),                       # afasta
        ("1.14", meio_x, f"(ih-ih/zoom)*(1-{p})"),                # sobe
    )[indice % 4]
    # amplia antes do zoompan para o movimento não tremer
    return (f"scale={largura * 2}:{altura * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={largura * 2}:{altura * 2},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={quadros}:s={largura}x{altura}:fps=30,setsar=1")
