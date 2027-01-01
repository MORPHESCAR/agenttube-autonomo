#!/usr/bin/env python3
"""Escreve o texto (reflexao) do dia para a aba Textos, com o Gemini, e grava em blog/posts/.
Alterna entre as series do canal. Pula se ja existe texto de hoje (FORCAR=1 ignora)."""
import json, os, re, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estudos_diarios as ed
import imagem_ia
import foto_real
from PIL import Image

RAIZ = ed.RAIZ
PASTA = RAIZ / "blog" / "posts"
SERIES = ["Fé e emoções", "Salvação e seguir a Cristo"]

PROMPT = """Você é um pastor evangélico brasileiro, estudioso da Bíblia e atento à psicologia, escrevendo uma reflexão para o blog Mentes Inspiradoras. Série de hoje: "{serie}".

Escolha UMA passagem bíblica específica (um episódio, parábola ou trecho curto) e um tema da vida real que ela ilumine (por exemplo ansiedade, culpa, solidão, perdão, medo, cansaço, esperança, família, dinheiro, decisões, recomeço; na série "Salvação e seguir a Cristo": graça, arrependimento, nascer de novo, cruz, discipulado, perseverança). Reflexões já publicadas, que NÃO podem ser repetidas nem muito parecidas:
{usados}

Regras do texto:
- A primeira linha do corpo é "Texto base: <referência>." e depois o texto. Escreva as referências no padrão brasileiro com ponto entre capítulo e versículo (Marcos 10.17-22), nunca com dois-pontos.
- Reflexão em parágrafos corridos, entre 700 e 1000 palavras: explique o contexto da passagem sem forçar o sentido, mostre Cristo no centro, e dê um olhar para a mente (o que a psicologia ajuda a entender sobre o tema, sem substituir cuidado profissional). Termine de forma natural ligada ao texto, sem resumo redondo, com uma pergunta ao leitor.
- Voz de pastor conversando com o leitor: use "você" e "nós", frases curtas misturadas com algumas longas, uma imagem do cotidiano. Português do Brasil, ortografia correta, linguagem simples, sem palavras rebuscadas.
- Não invente fatos, estatísticas, estudos, citações de autores nem versículos. Citações bíblicas só curtas e fiéis, ou paráfrases claras. Quando for ilustração, deixe claro que é ilustração.
- Proibido: marcadores, listas, numeração, negrito, itálico, títulos, travessão (—), "não só... mas também", "é importante ressaltar", "vale destacar", "em suma", enumerações sempre de três itens.

Responda SOMENTE com um JSON com as chaves:
"titulo": título atraente em português, sem dois-pontos longos, até 80 caracteres;
"tags": no formato "Livro capítulo · Tema" (ex.: "Mateus 6 · Ansiedade");
"resumo": uma frase de até 200 caracteres;
"cena": descrição em inglês, até 35 palavras, de uma fotografia realista e humanizada que ilustre o tema do título: pessoas reais em situação concreta, luz natural, rostos de costas, de perfil ou distantes, nunca Deus nem Jesus, sem texto escrito;
"busca": lista com 4 buscas em inglês, de 2 ou 3 palavras comuns cada, para achar num banco de fotos uma foto real, clara e bonita ligada ao tema (ex.: "fishing boat lake", "wheat field sunrise"), sem nada sombrio;
"corpo": o texto."""

REVISAO = """Você é revisor de um blog bíblico evangélico brasileiro. Abaixo está uma reflexão. Corrija erros de português (ortografia brasileira, concordância, pontuação), qualquer afirmação bíblica, histórica ou psicológica imprecisa ou inventada (corrija ou remova) e marcas de texto de máquina. Troque palavras rebuscadas por simples. Garanta que o último parágrafo termine com uma pergunta ao leitor. Mantenha a voz de pastor, os parágrafos corridos, a primeira linha "Texto base: ..." e o tamanho. Sem marcadores, negrito, títulos nem travessão. Responda SOMENTE com um JSON {{"corpo": "..."}}.

{corpo}"""

def lidos():
    posts = []
    for f in sorted(PASTA.glob("*.md")):
        txt = f.read_text(encoding="utf-8")
        g = lambda k: (re.search(rf"^{k}:\s*(.*)$", txt, re.M) or [None, ""])[1].strip()
        posts.append({"arq": f, "titulo": g("titulo"), "tags": g("tags"), "serie": g("serie"), "data": g("data"), "slug": g("slug")})
    return posts

def main():
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    posts = lidos()
    if not os.getenv("FORCAR") and any(p["data"] == hoje for p in posts):
        print("Ja existe texto de hoje."); return
    ultimo = max(posts, key=lambda p: (p["data"], p["arq"].name)) if posts else None
    serie = SERIES[0] if not ultimo or ultimo["serie"] != SERIES[0] else SERIES[1]
    usados = "\n".join(f"- {p['titulo']} ({p['tags']})" for p in posts)
    r = ed.gemini(PROMPT.format(serie=serie, usados=usados), 0.85)
    corpo = ed.limpar(r["corpo"])
    try:
        rev = ed.gemini(REVISAO.format(corpo=corpo), 0.2)
        novo = ed.limpar(rev["corpo"])
        if len(novo.split()) >= 0.8 * len(corpo.split()):
            corpo = novo
    except Exception as e:
        print("Revisao ignorada:", str(e)[:120])
    if "Texto base" not in corpo[:60]:
        sys.exit("Texto sem 'Texto base'. Nada publicado.")
    if len(corpo.split()) < 500:
        sys.exit("Texto curto demais. Nada publicado.")
    titulo = re.sub(r"\s+", " ", str(r["titulo"])).strip()
    nome = ed.slug(titulo)[:70]
    if any(p["slug"] == nome for p in posts):
        sys.exit("Titulo repetido. Nada publicado.")
    n = max([int(m.group(1)) for p in posts if (m := re.match(r"(\d+)-", p["arq"].name))] + [0]) + 1
    img = ""
    buscas = r.get("busca") if isinstance(r.get("busca"), list) else str(r.get("busca") or "").split(";")
    buscas = [re.sub(r"[^A-Za-z ]", " ", str(b)).strip()[:60] for b in buscas][:5]
    destino = RAIZ / "blog" / "img" / f"{nome}.jpg"
    tmp = destino.with_suffix(".png")
    estilo = "realistic documentary photograph, natural light, ordinary people, natural anatomy and hands, faces turned away or distant, fully clothed, soft film grain, no text, no letters, no watermark"
    if imagem_ia.criar(r.get("cena", ""), estilo, tmp):
        im = Image.open(tmp).convert("RGB"); w, h = im.size
        alvo = int(w * 630 / 1200); topo = int((h - alvo) * 0.45)
        im.crop((0, topo, w, topo + alvo)).resize((1200, 630), Image.LANCZOS).save(destino, quality=88)
        tmp.unlink(); img = f"/img/{nome}.jpg"
    elif foto_real.garantir(nome, buscas):      # sem imagem de IA: o texto já entra com uma foto real
        img = f"/img/{nome}.jpg"
    resumo = re.sub(r"\s+", " ", str(r.get("resumo", ""))).strip()[:220]
    tags = re.sub(r"\s+", " ", str(r.get("tags", ""))).strip()
    cab = [f"titulo: {titulo}", f"slug: {nome}", f"data: {hoje}", f"serie: {serie}", f"tags: {tags}", f"resumo: {resumo}"]
    if img:
        cab.append(f"imagem: {img}")
    elif r.get("cena"):          # sem cota agora: a descrição fica guardada e o fluxo "Fotos do blog" tenta de madrugada
        cab.append("cena: " + re.sub(r"\s+", " ", str(r["cena"])).strip()[:400])
        if any(buscas):
            cab.append("busca: " + "; ".join(b for b in buscas if b))
    (PASTA / f"{n:02d}-{nome}.md").write_text("\n".join(cab) + "\n---\n" + corpo + "\n", encoding="utf-8")
    print(f"ok: {titulo} ({len(corpo.split())} palavras)")

if __name__ == "__main__":
    main()
