"""Gera a narração (mp3) de cada texto e estudo do blog, com a voz Antonio (edge-tts).

Os arquivos ficam em blog/audio/ e o build.py os copia para docs/audio/ e coloca o player
na página. Só gera o que falta ou o que mudou (compara um resumo do texto em
blog/audio/indice.json). Se a voz falhar num texto, a página sai sem player e a próxima
execução tenta de novo. Uso: python blog/narrar_blog.py
"""
import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
import edge_tts
import leitura_biblica
from build import ler_post

VOZ = os.environ.get("BLOG_VOZ", "pt-BR-AntonioNeural")
VELOCIDADE = os.environ.get("BLOG_VELOCIDADE", "-14%")
TOM = os.environ.get("BLOG_TOM", "-6Hz")
POR_EXECUCAO = int(os.environ.get("BLOG_MAX_AUDIOS", "30"))
PASTA = AQUI / "audio"
INDICE = PASTA / "indice.json"


def nome_audio(p):
    return f"{'estudo' if p['tipo'] == 'estudo' else 'blog'}-{p['slug']}.mp3"


def texto_falado(p):
    corpo = re.sub(r"\{\{[^}]*\}\}", "", p["corpo"])
    corpo = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", corpo)
    corpo = re.sub(r"[*_#>`]+", "", corpo)
    corpo = re.sub(r"[ \t]+", " ", corpo)
    corpo = re.sub(r"\n{2,}", "\n\n", corpo).strip()
    texto = f"{p['titulo']}.\n\n{corpo}"
    return leitura_biblica.para_a_voz(texto)


def assinatura(texto):
    return hashlib.sha256(f"{VOZ}|{VELOCIDADE}|{TOM}|{texto}".encode("utf-8")).hexdigest()[:16]


async def narrar(texto, destino):
    tmp = destino.with_suffix(".tmp.mp3")
    for tentativa in (1, 2, 3):
        try:
            await edge_tts.Communicate(texto, VOZ, rate=VELOCIDADE, pitch=TOM).save(str(tmp))
            if tmp.stat().st_size > 20000:
                tmp.replace(destino)
                return True
            print("  áudio pequeno demais, tentando de novo")
        except Exception as e:
            print(f"  tentativa {tentativa} falhou: {str(e)[:120]}")
        await asyncio.sleep(4 * tentativa)
    tmp.unlink(missing_ok=True)
    return False


async def main():
    PASTA.mkdir(exist_ok=True)
    indice = json.loads(INDICE.read_text(encoding="utf-8")) if INDICE.exists() else {}
    itens = []
    for pasta, tipo in (("posts", "blog"), ("estudos", "estudo")):
        for arq in sorted((AQUI / pasta).glob("*.md")):
            p = ler_post(arq)
            p["tipo"] = "estudo" if tipo == "estudo" else "blog"
            itens.append(p)
    feitos = falhas = 0
    for p in itens:
        nome = nome_audio(p)
        texto = texto_falado(p)
        sig = assinatura(texto)
        destino = PASTA / nome
        if destino.exists() and indice.get(nome) == sig:
            continue
        if feitos >= POR_EXECUCAO:
            print("limite por execução atingido; o resto fica para a próxima")
            break
        print(f"narrando {nome} ({len(texto)} caracteres)")
        if await narrar(texto, destino):
            indice[nome] = sig
            feitos += 1
            INDICE.write_text(json.dumps(indice, indent=1, sort_keys=True), encoding="utf-8")
        else:
            falhas += 1
    total = sum(f.stat().st_size for f in PASTA.glob("*.mp3")) / 1e6
    print(f"ok: {feitos} novo(s), {falhas} falha(s), pasta de áudio com {total:.1f} MB")

asyncio.run(main())
