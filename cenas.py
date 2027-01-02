"""Mistura vídeos reais com imagens de IA nos momentos principais (abertura, texto bíblico, virada e fechamento).

O estilo é de foto natural e humana: pessoas comuns em lugares reais, luz suave e clima calmo. Nada de céu
escuro, tempestade ou silhueta solitária, que deixavam parte do público desconfortável.

Usa o FLUX.1 schnell no Cloudflare Workers AI (há cota diária gratuita). Secrets necessários:
  CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN
Sem eles, ou se algo falhar, devolve None e o agente segue com os vídeos do Pixabay.
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image

MODELO = "@cf/black-forest-labs/flux-1-schnell"
# O revisor reprova figura solitária, de costas ou escura. O pedido precisa dizer o mesmo: até 31/12/2026 ele
# pedia "de costas". E este modelo deforma mãos: por isso elas ficam fora do quadro, e objetos e lugares vêm primeiro.
ESTILO = ("natural candid photograph taken with a real camera, real everyday place in bright soft daylight, "
          "a meaningful object or place in sharp focus, or people together at medium distance, calm and "
          "welcoming mood, gentle natural colors, natural anatomy, arms relaxed, hands out of frame, one clear subject, "
          "nothing dark, nothing ominous, no lone figure, nobody seen from behind, no silhouette, no dramatic sky, "
          "no storm, no text, no letters, no watermark")
ESTILO_REAL = ("realistic documentary photograph, ordinary people in a real everyday place, natural light, "
               "natural anatomy, hands out of frame, one clear subject, no surgical masks, no text, no letters, "
               "no watermark")

_COTA = {"acabou": False, "espera": 0, "feitas": 0, "pedidas": 0, "limite": None, "travadas": 0}    # por execução: para de pedir quando a cota do dia acaba
TRAVADAS_MAXIMO = 6                       # pedidos sem resposta (40 s cada): depois disso a rodada segue com vídeos reais
ESPERA_MAXIMA = 60                        # segundos somados de novas tentativas numa execução inteira

_PRONTAS = {}      # trecho -> imagem (o Short reaproveita as do vídeo completo)
_DESCRICOES = {}   # trecho -> descrição da cena em inglês


def _secret(nome):
    """Lê o secret sem espaços, quebras de linha, aspas ou "Bearer" que tenham vindo na colagem."""
    partes = [p.strip("\"'") for p in os.getenv(nome, "").split()]
    return "".join(p for p in partes if p and p != "Bearer")


def limitar(quantas):
    """Ensaio: cria no máximo estas imagens, para não gastar a cota grátis que a próxima publicação vai precisar."""
    _COTA["limite"] = max(0, quantas)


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
        "the first and the last. For each artwork line, describe in English, in at most 25 words, a natural, "
        "realistic, warm photograph of ordinary life that expresses its meaning: everyday people, an object or a "
        "real place (a family at a kitchen table, friends talking, a sunlit window, a park path, a quiet street, "
        "an open field, an open Bible resting on a wooden table), at a medium distance, in bright soft "
        "daylight and a calm mood. Prefer meaningful objects and places, or two or more people talking or walking. The image "
        "model draws hands badly: never describe hands, holding, praying hands or toasts. Keep the light clear from "
        "start to end. Never a lone figure, nobody seen from behind, never dark, stormy, gloomy or ominous, no "
        "silhouettes, no dramatic skies, and no close-up faces. "
        "Never depict God or Jesus, and no written words. "
        "For each real footage line, use an empty string. Answer only with a JSON array of exactly "
        f"{len(trechos)} strings.\n\n" + json.dumps(trechos, ensure_ascii=False))
    try:
        chave = agente._chave_gemini()
        for modelo in agente.modelos_no_prazo(chave, agente.PRAZO_DE_APOIO, agente.APOIO_ATE):
            try:
                r = agente._http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                    {"contents": [{"parts": [{"text": prompt}]}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}}, tentativas=2)
                cenas = agente._parse_json(r["candidates"][0]["content"]["parts"][0]["text"])
                if isinstance(cenas, list) and len(cenas) == len(trechos):
                    _DESCRICOES.update(zip(trechos, (str(c) for c in cenas)))
                    return
            except Exception as e:
                print(f"Cenas: {modelo} falhou ({str(e)[:100]})")
    except Exception as e:
        print(f"Cenas: sem roteiro visual ({str(e)[:100]})")


def usar_prontas(imagens, paragrafos, trechos, dividir):
    """Imagens que o Muse mandou, por parágrafo. Valem para o vídeo completo e para o Short; o revisor ainda confere cada uma."""
    for pi, caminho in (imagens or {}).items():
        for t in dividir(paragrafos[pi]):       # o Short corta o parágrafo sem a abertura da passagem
            _PRONTAS[t] = Path(caminho)
    for pi, t in trechos:
        if pi in (imagens or {}):
            _PRONTAS[t] = Path(imagens[pi])
    return sum(t in _PRONTAS for _, t in trechos)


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


def _motivo(erro):
    """O que o Cloudflare respondeu, curto e sem endereço nem identificador de conta."""
    try:
        erros = json.loads(erro.read().decode("utf-8", errors="replace")).get("errors") or []
        t = "; ".join(f"{e.get('code', '')} {e.get('message', '')}".strip() for e in erros)
    except Exception:
        t = ""
    t = re.sub(r"https?://\S+|[0-9a-f]{24,}", "", t)
    return " ".join(t.split())[:140]


def criar(descricao, estilo, destino):
    """Gera uma imagem no Cloudflare. Devolve o caminho, ou None se falhar.

    Cota do dia esgotada: avisa uma vez e não pede mais nesta execução. Excesso de pedidos ou serviço instável: espera um pouco e
    tenta de novo, com limite de espera somada, para nunca atrasar a publicação."""
    if not ativo() or _COTA["acabou"] or _COTA["travadas"] >= TRAVADAS_MAXIMO:
        return None
    if _COTA["limite"] is not None and _COTA["pedidas"] >= _COTA["limite"]:
        return None
    _COTA["pedidas"] += 1
    url = (f"https://api.cloudflare.com/client/v4/accounts/{_secret('CLOUDFLARE_ACCOUNT_ID')}"
           f"/ai/run/{MODELO}")
    corpo = json.dumps({"prompt": f"{descricao}. {estilo}"[:2048], "steps": 4}).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=corpo, headers={
            "Authorization": f"Bearer {_secret('CLOUDFLARE_API_TOKEN')}", "Content-Type": "application/json"})
        for tentativa in range(3):
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    dados = json.loads(r.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                motivo = _motivo(e)
                if e.code == 429 and re.search(r"daily|neurons|allocation|quota", motivo, re.I):
                    _COTA["acabou"] = True
                    print(f"Cenas: cota diária de imagens esgotada ({motivo}); o restante segue com vídeos reais.")
                    return None
                espera = 5 * (tentativa + 1)
                if e.code not in (429, 500, 502, 503, 504) or tentativa == 2 or _COTA["espera"] + espera > ESPERA_MAXIMA:
                    raise RuntimeError(f"HTTP {e.code} {motivo}".strip()) from None
                _COTA["espera"] += espera
                time.sleep(espera)
        imagem = (dados.get("result") or dados)["image"]
        Image.open(BytesIO(base64.b64decode(imagem))).convert("RGB").save(destino)
        _COTA["feitas"] += 1
    except Exception as e:
        if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
            _COTA["travadas"] += 1
        print(f"Cenas: imagem não criada ({str(e)[:150]})"
              + ("; o serviço não responde, o restante segue com vídeos reais." if _COTA["travadas"] >= TRAVADAS_MAXIMO else ""))
        return None
    return Path(destino)


def _degrau(duracao, corte, quadro):
    """Expressão do ffmpeg: 0 ou 1, trocando a cada 'corte' segundos. Cena curta não troca, para não piscar."""
    if not corte or duracao < corte * 1.6:
        return "0"
    vezes = max(2, round(duracao / corte))
    return f"mod(floor({quadro}/{max(1, int(duracao * 30 / vezes) + 1)}),2)"


def reenquadrar(duracao, largura, altura, corte):
    """Filtro do ffmpeg para vídeo real: aproxima e volta a cada poucos segundos, como troca de câmera."""
    degrau = _degrau(duracao, corte, "on")
    if degrau == "0":
        return "null"
    return (f"zoompan=z='1+0.16*{degrau}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.38':d=1:s={largura}x{altura}:fps=30,setsar=1")


def movimento(indice, duracao, largura, altura, corte=0):
    """Filtro do ffmpeg: a câmera se move devagar sobre a imagem, alternando a direção a cada cena.
    Com 'corte', o enquadramento também muda a cada tantos segundos, para a cena longa não ficar parada."""
    quadros = max(2, int(duracao * 30) + 1)
    p = f"(on/{quadros})"
    meio_x, meio_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    z, x, y = (
        (f"1+0.14*{p}", meio_x, meio_y),                          # aproxima
        ("1.14", f"(iw-iw/zoom)*{p}", meio_y),                    # desliza para a direita
        (f"1.14-0.14*{p}", meio_x, meio_y),                       # afasta
        ("1.14", meio_x, f"(ih-ih/zoom)*(1-{p})"),                # sobe
    )[indice % 4]
    degrau = _degrau(duracao, corte, "on")
    if degrau != "0":
        z = f"{z}+0.16*{degrau}"
    # amplia antes do zoompan para o movimento não tremer
    return (f"scale={largura * 2}:{altura * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={largura * 2}:{altura * 2},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={quadros}:s={largura}x{altura}:fps=30,setsar=1")
