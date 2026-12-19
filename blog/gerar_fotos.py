#!/usr/bin/env python3
"""Gera as fotos realistas (IA) dos textos do blog com o FLUX no Cloudflare.
Le blog/fotos.json (slug -> descricao) e grava blog/img/<slug>.jpg (1200x630).
Se uma imagem falhar, a anterior e mantida. Precisa dos secrets CLOUDFLARE_*."""
import json, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cenas

ESTILO = ("realistic documentary photograph, natural light, natural anatomy and hands, faces not in focus or turned away, "
          "ordinary people, authentic, soft film grain, no text, no letters, no watermark")
ESTILO_PAISAGEM = "professional landscape photograph, natural light, uninhabited nature scene, sharp, no text, no letters, no watermark"
AQUI = Path(__file__).resolve().parent

def main():
    if not cenas.ativo():
        sys.exit("Sem secrets do Cloudflare.")
    fotos = json.loads((AQUI / "fotos.json").read_text(encoding="utf-8"))
    so = AQUI / "refazer.txt"
    if so.exists():
        pedidos = set(so.read_text().split())
        fotos = {k: v for k, v in fotos.items() if k in pedidos}
        so.unlink()
    ok = 0
    for slug, desc in fotos.items():
        tmp = AQUI / f"_{slug}.png"
        r = cenas.criar(desc, ESTILO_PAISAGEM if (slug == "hero" or slug.startswith("estudo-")) else ESTILO, tmp)
        if not r:
            print("falhou:", slug); continue
        im = Image.open(tmp).convert("RGB")
        w, h = im.size
        LW, LH = {"hero": (1920, 1080), "sobre": (900, 1125)}.get(slug, (1200, 630))
        alvo_h = int(w * LH / LW)
        if alvo_h <= h:
            topo = int((h - alvo_h) * 0.45)
            im = im.crop((0, topo, w, topo + alvo_h))
        else:
            alvo_w = int(h * LW / LH)
            esq = (w - alvo_w) // 2
            im = im.crop((esq, 0, esq + alvo_w, h))
        im = im.resize((LW, LH), Image.LANCZOS)
        im.save(AQUI / "img" / f"{slug}.jpg", quality=88)
        tmp.unlink(); ok += 1; print("ok:", slug)
    print(f"{ok}/{len(fotos)} imagens")

if __name__ == "__main__":
    main()
