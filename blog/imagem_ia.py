"""Imagem de IA do blog (FLUX no Cloudflare). Cópia própria do blog: mudança no gerador do vídeo não mexe aqui, e vice-versa.

Secrets: CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN. Sem eles ou sem cota, devolve None e o blog usa foto real (foto_real.py)."""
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
_COTA = {"acabou": False, "espera": 0}
ESPERA_MAXIMA = 60


def _secret(nome):
    """Lê o secret sem espaços, quebras de linha, aspas ou "Bearer" que tenham vindo na colagem."""
    partes = [p.strip("\"'") for p in os.getenv(nome, "").split()]
    return "".join(p for p in partes if p and p != "Bearer")


def ativo():
    return bool(_secret("CLOUDFLARE_ACCOUNT_ID") and _secret("CLOUDFLARE_API_TOKEN"))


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
    if not ativo() or _COTA["acabou"]:
        return None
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
                    print(f"Cenas: cota diária de imagens esgotada ({motivo}); o blog usa foto real.")
                    return None
                espera = 5 * (tentativa + 1)
                if e.code not in (429, 500, 502, 503, 504) or tentativa == 2 or _COTA["espera"] + espera > ESPERA_MAXIMA:
                    raise RuntimeError(f"HTTP {e.code} {motivo}".strip()) from None
                _COTA["espera"] += espera
                time.sleep(espera)
        imagem = (dados.get("result") or dados)["image"]
        Image.open(BytesIO(base64.b64decode(imagem))).convert("RGB").save(destino)
    except Exception as e:
        print(f"Cenas: imagem não criada ({str(e)[:150]})")
        return None
    return Path(destino)
