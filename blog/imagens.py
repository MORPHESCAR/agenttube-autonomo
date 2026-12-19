#!/usr/bin/env python3
"""Gera as imagens dos posts: ceu grande, figura pequena (estilo do canal).
Uso: python blog/imagens.py   -> escreve blog/img/<slug>.jpg
Imagens 100% originais, desenhadas por codigo (sem banco de imagens)."""
import math, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1200, 630
AQUI = Path(__file__).resolve().parent

def hexc(h):
    h = h.lstrip("#"); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def ceu(stops):
    """gradiente vertical; stops = [(pos 0-1, '#cor'), ...]"""
    ys = np.linspace(0, 1, H)
    pos = [p for p, _ in stops]; cores = np.array([hexc(c) for _, c in stops], float)
    img = np.zeros((H, W, 3), float)
    for k in range(3):
        img[:, :, k] = np.interp(ys, pos, cores[:, k])[:, None]
    return Image.fromarray(img.astype("uint8"), "RGB").convert("RGBA")

def brilho(base, x, y, raio, cor, forca=1.0):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(cam)
    d.ellipse([x - raio, y - raio, x + raio, y + raio], fill=hexc(cor) + (int(255 * forca),))
    cam = cam.filter(ImageFilter.GaussianBlur(raio * 0.6))
    return Image.alpha_composite(base, cam)

def disco(base, x, y, r, cor, alfa=255):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(cam).ellipse([x - r, y - r, x + r, y + r], fill=hexc(cor) + (alfa,))
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(1.2)))

def lua_crescente(base, x, y, r, cor="#f5f7ff"):
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    d.ellipse([x - r + r * .55, y - r - r * .12, x + r + r * .55, y + r - r * .12], fill=0)
    cam = Image.new("RGBA", (W, H), hexc(cor) + (255,)); cam.putalpha(m.filter(ImageFilter.GaussianBlur(1.0)))
    return Image.alpha_composite(base, cam)

def estrelas(base, n, rnd, ymax=0.62, forte=1.0):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    for _ in range(n):
        x = rnd.random() * W; y = rnd.random() ** 1.3 * H * ymax
        a = int(rnd.uniform(90, 255) * forte); r = rnd.choice([0.7, 0.9, 1.1, 1.4, 1.8])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 235, a))
    return Image.alpha_composite(base, cam)

def nuvens(base, n, rnd, ymin, ymax, cor, alfa=70, larg=(180, 420)):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    for _ in range(n):
        cx = rnd.random() * W; cy = rnd.uniform(ymin, ymax) * H; w = rnd.uniform(*larg)
        for _ in range(7):
            ox = rnd.uniform(-w / 2, w / 2); oy = rnd.uniform(-14, 14)
            rw = rnd.uniform(w * .25, w * .5); rh = rnd.uniform(14, 30)
            d.ellipse([cx + ox - rw, cy + oy - rh, cx + ox + rw, cy + oy + rh], fill=hexc(cor) + (alfa,))
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(18)))

def raios(base, x, y, cor, alfa=40, n=7, abertura=0.9, rnd=None):
    rnd = rnd or random.Random(1)
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    for i in range(n):
        ang = math.pi / 2 + rnd.uniform(-abertura, abertura)
        larg = rnd.uniform(0.03, 0.08)
        L = 1500
        pts = [(x, y), (x + math.cos(ang - larg) * L, y + math.sin(ang - larg) * L),
               (x + math.cos(ang + larg) * L, y + math.sin(ang + larg) * L)]
        d.polygon(pts, fill=hexc(cor) + (alfa,))
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(18)))

def colina(base, y0, amp, cor, rnd, fase=None, suave=1.0):
    fase = fase if fase is not None else rnd.random() * 6
    xs = np.arange(W)
    ys = y0 + amp * (np.sin(xs / 190 * suave + fase) * 0.6 + np.sin(xs / 83 * suave + fase * 2.1) * 0.25 + np.sin(xs / 330 + fase * .7) * 0.5)
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    d.polygon([(0, H)] + [(int(x), float(y)) for x, y in zip(xs, ys)] + [(W, H)], fill=hexc(cor) + (255,))
    return Image.alpha_composite(base, cam), ys

def figura(base, x, ys, cor="#070b18", escala=1.0, cajado=False, lanterna=None):
    y = float(ys[int(min(max(x, 0), W - 1))]) + 2
    e = escala
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    c = hexc(cor) + (255,)
    d.ellipse([x - 5.5 * e, y - 40 * e, x + 5.5 * e, y - 29 * e], fill=c)
    d.polygon([(x - 8 * e, y - 28 * e), (x + 8 * e, y - 28 * e), (x + 12 * e, y), (x - 12 * e, y)], fill=c)
    if cajado:
        d.line([(x + 14 * e, y), (x + 15 * e, y - 46 * e)], fill=c, width=max(2, int(2.2 * e)))
    out = Image.alpha_composite(base, cam)
    if lanterna:
        out = brilho(out, x - 16 * e, y - 15 * e, 22 * e, "#ffb05a", 0.9)
        out = disco(out, x - 16 * e, y - 15 * e, 2.6 * e, "#ffe2a8")
    return out

def passaros(base, n, rnd, area, cor="#10162e"):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    x0, y0, x1, y1 = area
    for _ in range(n):
        x = rnd.uniform(x0, x1); y = rnd.uniform(y0, y1); s = rnd.uniform(7, 15)
        d.arc([x - s, y - s * .6, x, y + s * .5], 200, 340, fill=hexc(cor) + (230,), width=2)
        d.arc([x, y - s * .6, x + s, y + s * .5], 200, 340, fill=hexc(cor) + (230,), width=2)
    return Image.alpha_composite(base, cam)

def bruma(base, y, alfa=70, cor="#d9e2ee"):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    d.rectangle([0, y - 25, W, y + 60], fill=hexc(cor) + (alfa,))
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(38)))

def agua(base, y_h, corA, corB, reflexo=None, rnd=None):
    rnd = rnd or random.Random(3)
    g = ceu([(0, corA), (1, corB)]).crop((0, 0, W, H - y_h))
    base.paste(g, (0, y_h))
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    if reflexo:
        rx, cor = reflexo
        for i in range(24):
            yy = y_h + 6 + i * (H - y_h) / 26
            ww = 14 + i * 5 + rnd.uniform(-6, 6)
            d.rounded_rectangle([rx - ww, yy, rx + ww, yy + 3], 2, fill=hexc(cor) + (int(190 - i * 6),))
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(2.2)))

def casa(base, x, y, cor="#0a0e1c", luz="#ffc468"):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    c = hexc(cor) + (255,)
    d.rectangle([x - 22, y - 26, x + 22, y + 2], fill=c)
    d.polygon([(x - 28, y - 26), (x + 28, y - 26), (x, y - 50)], fill=c)
    d.rectangle([x - 5, y - 18, x + 5, y - 6], fill=hexc(luz) + (255,))
    out = Image.alpha_composite(base, cam)
    return brilho(out, x, y - 12, 38, luz, 0.55)

def estrada(base, pontos, cor="#d8a867", alfa=120):
    cam = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cam)
    d.line(pontos, fill=hexc(cor) + (alfa,), width=9, joint="curve")
    return Image.alpha_composite(base, cam.filter(ImageFilter.GaussianBlur(2.4)))

def vinheta(base):
    ys, xs = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xs - W / 2) / (W / 2)) ** 2 + ((ys - H / 2) / (H / 2)) ** 2)
    f = np.clip(1 - 0.28 * np.clip(d - 0.55, 0, 1), 0, 1)
    arr = np.array(base.convert("RGB"), float) * f[:, :, None]
    return Image.fromarray(arr.astype("uint8"))

# ---------- cenas ----------
def cena_ansiedade(r):
    b = ceu([(0, "#17224f"), (.45, "#6a5188"), (.72, "#e08f5c"), (1, "#f0b878")])
    b = brilho(b, 760, 390, 220, "#ffb870", .85); b = disco(b, 760, 395, 30, "#fff1d0")
    b = nuvens(b, 6, r, .18, .5, "#c88aa0", 80)
    b = passaros(b, 7, r, (180, 90, 560, 230))
    b, ys = colina(b, 505, 22, "#1a1830", r, 1.2); b, ys2 = colina(b, 560, 20, "#0b0b1c", r, 3.4)
    return figura(b, 470, ys2, escala=1.15)

def cena_culpa(r):
    b = ceu([(0, "#0a1030"), (.5, "#1e3a5c"), (1, "#5f8a9a")])
    b = estrelas(b, 120, r, .35, .7); b = nuvens(b, 5, r, .08, .3, "#37506e", 120, (300, 560))
    b = raios(b, 700, 40, "#fff2cf", 30, 8, .55, r)
    b, ys = colina(b, 520, 20, "#0c1a26", r, 2.0); b, ys2 = colina(b, 575, 14, "#050b12", r, 4.0)
    return figura(b, 640, ys2, escala=1.2)

def cena_luto(r):
    b = ceu([(0, "#2a3850"), (.5, "#7f93ab"), (.8, "#d8c9b2"), (1, "#e9d7b6")])
    b = brilho(b, 900, 400, 200, "#fff0cc", .6); b = nuvens(b, 6, r, .1, .45, "#aeb9c8", 110, (260, 520))
    b, ys = colina(b, 500, 18, "#52617a", r, .8); b = bruma(b, 520, 95)
    b, ys2 = colina(b, 565, 14, "#1f2a3a", r, 2.7)
    return figura(b, 320, ys2, escala=1.1)

def cena_solidao(r):
    b = ceu([(0, "#050a1e"), (.6, "#10204a"), (1, "#27406e")])
    b = estrelas(b, 360, r, .8); b = brilho(b, 930, 150, 170, "#cfe0ff", .55); b = disco(b, 930, 150, 38, "#f3f6ff")
    b, ys = colina(b, 530, 16, "#060c1c", r, 1.7)
    return figura(b, 250, ys, escala=1.25)

def cena_descanso(r):
    b = ceu([(0, "#31407a"), (.45, "#b2789a"), (.7, "#f2b46c"), (1, "#ffd9a0")])
    yh = 430
    b = brilho(b, 600, yh - 10, 260, "#ffc27a", .8); b = disco(b, 600, yh - 22, 44, "#fff3d6")
    b = nuvens(b, 5, r, .15, .5, "#e8a58c", 90)
    b = agua(b, yh, "#6c5a86", "#1d2748", (600, "#ffd9a0"), r)
    b, ys = colina(b, 585, 10, "#0f1428", r, 5.0, .6)
    return figura(b, 880, ys, escala=1.1)

def cena_perdao(r):
    b = ceu([(0, "#243263"), (.5, "#a86d8a"), (.78, "#f1b55e"), (1, "#ffe0a0")])
    b = raios(b, 600, 380, "#fff0c0", 44, 9, 1.2, r); b = brilho(b, 600, 395, 260, "#ffd27a", .9); b = disco(b, 600, 398, 36, "#fffbe8")
    b = nuvens(b, 4, r, .2, .45, "#f0b090", 90)
    b, ys = colina(b, 500, 16, "#2a2438", r, 1.0); b, ys2 = colina(b, 560, 14, "#120f1c", r, 3.1)
    return figura(b, 430, ys2, escala=1.1)

def cena_nicodemos(r):
    b = ceu([(0, "#04081a"), (.55, "#14244c"), (.85, "#6a5a86"), (1, "#e6a878")])
    b = estrelas(b, 260, r, .6); b = brilho(b, 980, 470, 240, "#ffb878", .55)
    b, ys = colina(b, 520, 20, "#0b1124", r, 2.3); b, ys2 = colina(b, 572, 12, "#04070f", r, .4)
    return figura(b, 330, ys2, escala=1.15, lanterna=True)

def cena_prodigo(r):
    b = ceu([(0, "#2a2f66"), (.45, "#a2587e"), (.72, "#f0985a"), (1, "#ffc784")])
    b = brilho(b, 900, 380, 230, "#ffb264", .8); b = disco(b, 900, 385, 30, "#fff0c8")
    b = nuvens(b, 5, r, .2, .48, "#e18f86", 90)
    b, ys = colina(b, 455, 14, "#2c2038", r, .6, .7); b = casa(b, 930, float(ys[930]) + 2)
    b, ys2 = colina(b, 565, 16, "#120c1e", r, 2.4)
    b = estrada(b, [(260, 600), (420, 548), (610, 520), (790, 492), (905, 470)])
    return figura(b, 255, ys2, escala=1.2)

def cena_marta(r):
    b = ceu([(0, "#1f4a62"), (.5, "#74a3a0"), (.78, "#f1d08a"), (1, "#fff0c4")])
    b = raios(b, 300, 330, "#fff6d6", 46, 8, 1.0, r); b = brilho(b, 300, 345, 230, "#ffe9a8", .85); b = disco(b, 300, 350, 34, "#fffdf0")
    b = nuvens(b, 5, r, .12, .4, "#d7e9e3", 90)
    b, ys = colina(b, 505, 18, "#2f5a58", r, 1.6); b, ys2 = colina(b, 565, 14, "#10302f", r, 3.6)
    return figura(b, 740, ys2, escala=1.1)

def cena_oracao(r):
    b = ceu([(0, "#02040d"), (.55, "#0c1634"), (1, "#25356a")])
    b = estrelas(b, 520, r, .85); b = brilho(b, 360, 130, 150, "#dfe8ff", .4)
    b = lua_crescente(b, 360, 130, 32)
    b, ys = colina(b, 545, 14, "#050913", r, 2.9)
    return figura(b, 780, ys, escala=1.3)

CENAS = {
    "ansiedade-e-o-olhar-de-jesus": cena_ansiedade, "culpa-e-vergonha-a-cruz": cena_culpa,
    "jesus-chorou-luto": cena_luto, "getsemani-solidao": cena_solidao,
    "vinde-a-mim-descanso": cena_descanso, "servo-que-nao-perdoou": cena_perdao,
    "nicodemos-nascer-de-novo": cena_nicodemos, "filho-prodigo-e-irmao-mais-velho": cena_prodigo,
    "marta-maria-perfeccionismo": cena_marta, "oracao-sem-resposta": cena_oracao,
}

def cena_hero(r):
    # 1920x1080: ceu imenso, figura minuscula
    b = ceu([(0, "#060b22"), (.42, "#262e6c"), (.66, "#9c5a7e"), (.84, "#ee9f5c"), (1, "#ffd28c")])
    b = estrelas(b, 220, r, .36, .65)
    b = nuvens(b, 9, r, .12, .52, "#c88aa0", 70, (320, 700))
    b = brilho(b, 1360, 800, 430, "#ffb870", .85); b = brilho(b, 1360, 805, 150, "#ffe7b8", .9)
    b = disco(b, 1360, 808, 46, "#fff6dc")
    b, ys = colina(b, 868, 30, "#2a1f3f", r, .9, .55)
    b, ys2 = colina(b, 955, 26, "#0f0b21", r, 2.8, .5)
    b, ys3 = colina(b, 1030, 16, "#07050f", r, 4.4, .5)
    return figura(b, 1180, ys2, escala=2.3)

def cena_sobre(r):
    # retrato vertical 900x1125: caminho ate a luz
    b = ceu([(0, "#1b2858"), (.42, "#7d6a9c"), (.7, "#f0b274"), (1, "#ffe6b0")])
    b = nuvens(b, 5, r, .1, .45, "#f2c0a0", 80, (240, 460))
    b = brilho(b, 450, 700, 330, "#ffd68a", .9); b = disco(b, 450, 706, 38, "#fffbea")
    b, ys = colina(b, 770, 26, "#3a3050", r, 1.4, .8)
    b, ys2 = colina(b, 900, 30, "#150f24", r, 3.3, .8)
    b = estrada(b, [(450, 800), (470, 860), (420, 940), (460, 1030), (430, 1125)], "#e6b878", 150)
    b, ys3 = colina(b, 1090, 14, "#0a0716", r, 5.0, .8)
    return figura(b, 440, ys2, escala=2.2)

def gerar_extra(destino):
    global W, H
    destino.mkdir(parents=True, exist_ok=True)
    for nome, fn, (w, h) in [("hero", cena_hero, (1920, 1080)), ("sobre", cena_sobre, (900, 1125))]:
        W, H = w, h
        vinheta(fn(random.Random(nome))).save(destino / f"{nome}.jpg", quality=86, optimize=True)
        print("imagem:", nome)
    W, H = 1200, 630

def gerar(destino, so=None):
    destino.mkdir(parents=True, exist_ok=True)
    for slug, fn in CENAS.items():
        if so and slug not in so:
            continue
        img = vinheta(fn(random.Random(slug)))
        img.save(destino / f"{slug}.jpg", quality=88, optimize=True)
        print("imagem:", slug)

if __name__ == "__main__":
    gerar(AQUI / "img")
    gerar_extra(AQUI / "img")
