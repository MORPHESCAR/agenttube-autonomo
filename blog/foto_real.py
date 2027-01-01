#!/usr/bin/env python3
"""Foto real do Pixabay (licença gratuita, uso comercial permitido) para quando a imagem de IA não sai.

Existe para nenhum texto do blog entrar sem foto. A foto é copiada para blog/img (o Pixabay não permite usar o link direto),
e a origem de cada uma fica em blog/fotos_reais.json, que também impede repetir a mesma foto em outro texto.
Precisa do secret PIXABAY_API_KEY. Qualquer falha devolve False e a página usa a passagem em letra grande, como antes."""
import json, os, re, sys, urllib.parse, urllib.request
from io import BytesIO
from pathlib import Path
from PIL import Image

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
REGISTRO = AQUI / "fotos_reais.json"
# Claras, bonitas e neutras: servem a qualquer texto quando a busca do tema não acha nada que preste.
GERAIS = ["open bible table", "sunrise field", "path forest sunlight", "window sunlight book", "wheat field sunrise", "lake mountains morning",
          "olive tree", "country road morning", "family walking park", "hills morning light"]
AGENTE = {"User-Agent": "Mozilla/5.0"}
# Etiquetas que não servem ao blog: texto escrito na foto, montagem, preto e branco, imagem de escultura e trajes de outra fé.
FORA = {"birthday", "greeting", "card", "quote", "typography", "lettering", "text", "composing", "photomontage", "manipulation", "fantasy", "surreal",
        "monochrome", "statue", "sculpture", "figurine", "jesus", "angel", "rosary", "temple", "monk", "hijab", "muslim", "model", "fashion", "kiss"}

# Cópia própria do blog dos filtros de busca do vídeo: etiquetas de outro assunto ou sombrias. Palavras sem o "s" do plural.
FORA_DO_TEMA = set("""
    manti insect bug spider arthropod frog toad amphibian reptile snake lizard elephant cow cattle goat pig monkey macaque baboon primate
    kangaroo marsupial rhinocero rhino mammal predator wildlife zoo animal pet dog puppy cat kitten
    silhouette night dark darkness storm stormy thunderstorm tornado twister lightning horror creepy gloomy depression depressed lonely
    loneliness abandoned ruin rubble debri decay cemetery cigarette smoking gun weapon war soldier
    bikini swimwear swimsuit lingerie sexy erotic workout cardio hiit fitnes fitness gym yoga skateboard skateboarding
    bean espresso cocktail wine beer alcohol party nightclub
    mask pandemic epidemic covid lipstick makeup salon smartphone programmer bacon meat frying pancake banana soccer football stadium amusement rollercoaster fairground pool
    chess poker casino christma santa halloween buddha buddhist buddhism hindu hinduism mosque islam greenscreen chroma
""".split())
BICHO_DA_BIBLIA = {"sheep", "lamb", "dove", "bird", "sparrow", "eagle", "lion", "donkey", "horse", "camel", "deer", "fish", "fishing", "rooster",
                   "shepherd", "flock"}


def _palavras(texto):
    """Palavras em minúsculas, sem o "s" do plural."""
    return {p[:-1] if p.endswith("s") and not p.endswith("ss") else p for p in re.findall(r"[a-z]+", str(texto or "").lower())}


def _combina(termo, etiquetas):
    """Quantas palavras da busca aparecem nas etiquetas do vídeo; -1 se ele é de outro assunto."""
    palavras = _palavras(str(etiquetas or "").lower().replace("green screen", "greenscreen"))
    pedido = _palavras(termo)
    estranhas = palavras & FORA_DO_TEMA
    if pedido & palavras & BICHO_DA_BIBLIA:      # ovelha, pomba ou leão pedidos pelo nome: a etiqueta "animals" não atrapalha
        estranhas = estranhas - {"animal", "wildlife", "mammal", "predator"}
    if estranhas and not pedido & estranhas:
        return -1
    return sum(any(q.startswith(p[:4]) for q in palavras) for p in pedido if len(p) > 2)


def registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def candidatas(termo, usadas=()):
    """Fotos deitadas e grandes que combinam com o termo, as mais parecidas primeiro. Fora: ilustração, IA e assunto estranho."""
    chave = "".join(os.getenv("PIXABAY_API_KEY", "").split())
    if not chave:
        return []
    q = urllib.parse.urlencode({"key": chave, "q": termo[:100], "image_type": "photo", "orientation": "horizontal",
                                "min_width": 1600, "safesearch": "true", "per_page": 40})
    with urllib.request.urlopen(urllib.request.Request("https://pixabay.com/api/?" + q, headers=AGENTE), timeout=30) as r:
        achadas = json.load(r).get("hits", [])
    boas = []
    for h in achadas:
        etiquetas = str(h.get("tags", "")).lower()
        if h.get("isAiGenerated") or "ai generated" in etiquetas or str(h.get("id")) in usadas:
            continue
        if set(re.findall(r"[a-z]+", etiquetas)) & FORA or "black and white" in etiquetas:
            continue
        combina = _combina(termo, etiquetas)
        if combina > 0:
            boas.append((combina, h))
    return [h for _, h in sorted(boas, key=lambda c: -c[0])]


def baixar(foto):
    url = foto.get("largeImageURL") or foto["webformatURL"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=60) as r:
        return Image.open(BytesIO(r.read())).convert("RGB")


def serve(im):
    """Foto com cor e luz. Preto e branco, névoa cinza ou escura demais não entra sozinha."""
    from PIL import ImageStat
    _, cor, luz = ImageStat.Stat(im.resize((64, 64)).convert("HSV")).mean
    return cor > 45 and luz > 85


def enquadrar(im, largura=1200, altura=630):
    w, h = im.size
    alvo = int(w * altura / largura)
    if alvo <= h:
        topo = int((h - alvo) * 0.45)
        im = im.crop((0, topo, w, topo + alvo))
    else:
        alvo = int(h * largura / altura)
        im = im.crop(((w - alvo) // 2, 0, (w - alvo) // 2 + alvo, h))
    return im.resize((largura, altura), Image.LANCZOS)


def gravar(feitas):
    REGISTRO.write_text(json.dumps(feitas, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def garantir(nome, termos, numero=None, evitar=()):
    """Grava blog/img/<nome>.jpg com uma foto real do tema. 'numero' força uma foto já escolhida a olho. 'evitar': fotos já recusadas.
    Devolve True se gravou."""
    try:
        feitas = registro()
        usadas = {str(v["id"]) for k, v in feitas.items() if k != nome} | {str(x) for x in evitar}
        for termo in [str(t).strip() for t in termos if str(t).strip()] + GERAIS:
            try:
                fotos = candidatas(termo, usadas)
            except Exception as e:
                print("Foto real: busca falhou:", type(e).__name__)      # o endereço da busca leva a chave: nunca imprimir o erro inteiro
                continue
            if numero:
                fotos = [f for f in fotos if str(f["id"]) == str(numero)]
            for f in fotos[:6]:
                try:
                    im = baixar(f)
                except Exception as e:
                    print("Foto real: não baixou:", type(e).__name__)
                    continue
                im = enquadrar(im)
                if not numero and not serve(im):
                    continue
                im.save(AQUI / "img" / f"{nome}.jpg", quality=88)
                feitas[nome] = {"id": f["id"], "pagina": f.get("pageURL", ""), "autor": f.get("user", ""), "busca": termo, "fonte": "Pixabay"}
                gravar(feitas)
                print(f"ok (foto real): {nome} <- {termo}")
                return True
    except Exception as e:
        print("Foto real: falhou:", type(e).__name__)
    return False


def folhas(pasta, pedidos):
    """Folhas de contato para escolher a olho: pasta/<nome>.jpg, com o número de cada foto."""
    from PIL import ImageDraw, ImageFont
    fonte = ImageFont.truetype(str(AQUI.parent / "fontes" / "texto" / "Montserrat-Bold.ttf"), 22)
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, termos in pedidos.items():
        vistas, quadros = set(), []
        for termo in termos:
            for f in candidatas(termo, vistas)[:6]:
                vistas.add(str(f["id"]))
                with urllib.request.urlopen(urllib.request.Request(f["webformatURL"], headers=AGENTE), timeout=60) as r:
                    im = enquadrar(Image.open(BytesIO(r.read())).convert("RGB"), 480, 252)
                ImageDraw.Draw(im).text((8, 6), f"{f['id']} {termo}", font=fonte, fill="yellow", stroke_width=3, stroke_fill="black")
                quadros.append(im)
        folha = Image.new("RGB", (480 * 4, 252 * max(1, -(-len(quadros) // 4))))
        for i, q in enumerate(quadros):
            folha.paste(q, (480 * (i % 4), 252 * (i // 4)))
        folha.save(pasta / f"{nome}.jpg", quality=80)
        print(nome, len(quadros))


if __name__ == "__main__":      # python blog/foto_real.py pasta "termo um; termo dois" -> folha de contato para escolher
    folhas(Path(sys.argv[1]), {"folha": [t.strip() for t in sys.argv[2].split(";")]})
