#!/usr/bin/env python3
"""Gera as fotos realistas (IA) dos textos do blog com o FLUX no Cloudflare.
Le blog/fotos.json (slug -> descricao) e grava blog/img/<slug>.jpg (1200x630).
Sem blog/refazer.txt, gera só as que faltam: as de fotos.json e as dos textos novos que ficaram sem foto (linha "cena:").
Para refazer uma foto pronta, escreva o nome dela em blog/refazer.txt. Se uma imagem falhar, a anterior e mantida.
Precisa dos secrets CLOUDFLARE_*."""
import json, re, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cenas
import foto_real

ESTILO = ("realistic documentary photograph, bright soft daylight, a meaningful object or place in sharp focus, or people together at medium distance, "
          "natural anatomy, hands out of frame, no lone figure, nobody seen from behind, "
          "ordinary people, authentic, soft film grain, no text, no letters, no watermark")
ESTILO_PAISAGEM = "professional landscape photograph, natural light, uninhabited nature scene, sharp, no text, no letters, no watermark"
AQUI = Path(__file__).resolve().parent

def pendentes(fotos):
    """Fotos que ainda não existem. A descrição vem do fotos.json ou da linha "cena:" do próprio texto."""
    fila = dict(fotos)
    for pasta, pre in (("posts", ""), ("estudos", "estudo-")):
        for f in sorted((AQUI / pasta).glob("*.md")):
            cab = f.read_text(encoding="utf-8").partition("\n---\n")[0]
            campo = lambda k: (re.search(rf"^{k}:[ \t]*(.+)$", cab, re.M) or [None, ""])[1].strip()
            if campo("slug") and campo("cena"):
                fila.setdefault(pre + campo("slug"), campo("cena"))
    return {k: v for k, v in fila.items() if not (AQUI / "img" / f"{k}.jpg").is_file()}

def termos_de(slug):
    """Buscas de foto real do texto: as de buscas.json ou a linha "busca:" do próprio texto, separadas por ponto e vírgula."""
    try:
        prontas = json.loads((AQUI / "buscas.json").read_text(encoding="utf-8")).get(slug)
    except (OSError, ValueError):
        prontas = None
    if prontas:
        return prontas
    for pasta, pre in (("posts", ""), ("estudos", "estudo-")):
        for f in (AQUI / pasta).glob("*.md"):
            cab = f.read_text(encoding="utf-8").partition("\n---\n")[0]
            if re.search(rf"^slug:[ \t]*{re.escape(slug[len(pre):] if slug.startswith(pre) else slug)}[ \t]*$", cab, re.M):
                achada = re.search(r"^busca:[ \t]*(.+)$", cab, re.M)
                return achada[1].split(";") if achada else []
    return []

def versoes_leves(im):
    """A foto do topo do site em webp: inteira para o computador e em pé para o celular."""
    im.save(AQUI / "img" / "hero.webp", quality=78, method=6)
    w, h = im.size
    lado = int(h * 3 / 4); esq = int((w - lado) * 0.62)
    im.crop((esq, 0, esq + lado, h)).resize((900, 1200), Image.LANCZOS).save(AQUI / "img" / "hero-cel.webp", quality=74, method=6)

def main():
    fotos = json.loads((AQUI / "fotos.json").read_text(encoding="utf-8"))
    so = AQUI / "refazer.txt"
    if so.exists():
        pedidos = set(so.read_text().split())
        fotos = {k: v for k, v in fotos.items() if k in pedidos}
        so.unlink()
    else:
        fotos = pendentes(fotos)
        if not fotos:
            print("Nenhuma foto faltando."); return
    ok = 0
    for slug, desc in fotos.items():
        tmp = AQUI / f"_{slug}.png"
        r = cenas.criar(desc, ESTILO_PAISAGEM if slug == "hero" else ESTILO, tmp)
        if not r:            # sem imagem de IA: foto real. O topo do site e a página "Sobre" têm formato próprio e ficam como estão
            if slug not in ("hero", "sobre") and foto_real.garantir(slug, termos_de(slug)):
                ok += 1
            else:
                print("falhou:", slug)
            continue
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
        if slug == "hero":
            versoes_leves(im)
        tmp.unlink(); ok += 1; print("ok:", slug)
    print(f"{ok}/{len(fotos)} imagens")

if __name__ == "__main__":
    main()
