"""Baixa faixas instrumentais CC0 do Freesound e organiza por clima em musicas/.

Roda uma vez (ou quando quiser renovar a biblioteca). Nao roda a cada video.
Precisa da variavel de ambiente FREESOUND_KEY.
"""
import json
import os
import re
import sys
import time

import requests

API = "https://freesound.org/apiv2/search/text/"
PASTA = "musicas"
POR_CLIMA = 4
DURACAO = "[60 TO 240]"
EXCLUIR = "-vocals -voice -speech -singing -choir"

CLIMAS = {
    "salvacao": ["solemn piano", "emotional cinematic strings", "slow emotional piano"],
    "esperanca": ["hopeful piano", "healing ambient", "soft uplifting piano"],
    "reflexao": ["sad cello", "reflective piano", "melancholic ambient piano"],
    "vitoria": ["uplifting orchestral", "inspirational cinematic", "epic hopeful orchestral"],
    "oracao": ["peaceful acoustic guitar", "prayer ambient", "calm meditation ambient"],
    "louvor": ["gentle worship instrumental", "bright soft piano", "warm acoustic uplifting"],
}


def slug(texto):
    texto = re.sub(r"[^a-zA-Z0-9]+", "-", texto).strip("-").lower()
    return texto[:40] or "faixa"


def buscar(sessao, termo, com_tag):
    filtro = f'license:"Creative Commons 0" duration:{DURACAO}'
    if com_tag:
        filtro += " tag:music"
    params = {
        "query": f"{termo} {EXCLUIR}",
        "filter": filtro,
        "sort": "downloads_desc",
        "page_size": 30,
        "fields": "id,name,username,license,duration,previews,url",
    }
    for tentativa in range(2):
        r = sessao.get(API, params=params, timeout=30)
        if r.status_code in (401, 403):
            sys.exit("Freesound recusou a chave (401/403). Confira o secret FREESOUND_KEY.")
        if r.status_code == 429 and tentativa == 0:
            print("Limite de requisicoes, aguardando 30s...")
            time.sleep(30)
            continue
        r.raise_for_status()
        return r.json().get("results", [])
    return []


def baixar(url, destino):
    r = requests.get(url, timeout=90)
    r.raise_for_status()
    if len(r.content) < 50_000:
        return False
    with open(destino, "wb") as f:
        f.write(r.content)
    return True


def carregar_catalogo():
    caminho = os.path.join(PASTA, "catalogo.json")
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    return []


def salvar_catalogo(catalogo):
    with open(os.path.join(PASTA, "catalogo.json"), "w", encoding="utf-8") as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=2)
    linhas = ["# Musicas CC0 (Freesound)", ""]
    for clima in CLIMAS:
        faixas = [x for x in catalogo if x["clima"] == clima]
        if not faixas:
            continue
        linhas.append(f"## {clima}")
        for x in faixas:
            linhas.append(
                f"- {x['nome']} ({x['autor']}, {int(x['duracao'])}s): {x['pagina']} | {x['arquivo']}"
            )
        linhas.append("")
    with open(os.path.join(PASTA, "catalogo.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))


def main():
    chave = os.environ.get("FREESOUND_KEY", "").strip()
    if not chave:
        sys.exit("Variavel FREESOUND_KEY nao encontrada.")

    sessao = requests.Session()
    sessao.headers["Authorization"] = f"Token {chave}"
    os.makedirs(PASTA, exist_ok=True)

    catalogo = carregar_catalogo()
    usados = {x["id"] for x in catalogo}

    for clima, termos in CLIMAS.items():
        pasta = os.path.join(PASTA, clima)
        os.makedirs(pasta, exist_ok=True)
        tem = sum(1 for x in catalogo if x["clima"] == clima)
        print(f"[{clima}] ja tem {tem} de {POR_CLIMA}")

        for termo in termos:
            for com_tag in (True, False):
                if tem >= POR_CLIMA:
                    break
                try:
                    resultados = buscar(sessao, termo, com_tag)
                except requests.RequestException as e:
                    print(f"  erro na busca '{termo}': {e}")
                    continue
                time.sleep(1)

                for r in resultados:
                    if tem >= POR_CLIMA:
                        break
                    if r["id"] in usados:
                        continue
                    if "publicdomain/zero" not in r.get("license", ""):
                        continue
                    url = (r.get("previews") or {}).get("preview-hq-mp3")
                    if not url:
                        continue
                    arquivo = os.path.join(pasta, f"{r['id']}_{slug(r['name'])}.mp3")
                    try:
                        if not baixar(url, arquivo):
                            continue
                    except requests.RequestException as e:
                        print(f"  falha ao baixar {r['id']}: {e}")
                        continue
                    catalogo.append({
                        "id": r["id"],
                        "clima": clima,
                        "nome": r["name"],
                        "autor": r["username"],
                        "licenca": r["license"],
                        "duracao": r["duration"],
                        "pagina": r.get("url", f"https://freesound.org/s/{r['id']}/"),
                        "arquivo": arquivo.replace("\\", "/"),
                    })
                    usados.add(r["id"])
                    tem += 1
                    print(f"  + {r['name']} ({int(r['duration'])}s)")
            if tem >= POR_CLIMA:
                break

    salvar_catalogo(catalogo)
    print(f"Pronto. {len(catalogo)} faixas no total. Veja {PASTA}/catalogo.md")


if __name__ == "__main__":
    main()
