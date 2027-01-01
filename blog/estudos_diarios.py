#!/usr/bin/env python3
"""Escreve o estudo biblico do dia (proximo capitulo, a partir de Genesis) com o Gemini
e grava em blog/estudos/. Pula se ja existe estudo de hoje (use FORCAR=1 para ignorar)."""
import json, os, re, sys, time, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import imagem_ia
import foto_real

PASTA = RAIZ / "blog" / "estudos"
LIVROS = [("Gênesis",50),("Êxodo",40),("Levítico",27),("Números",36),("Deuteronômio",34),("Josué",24),("Juízes",21),("Rute",4),
("1 Samuel",31),("2 Samuel",24),("1 Reis",22),("2 Reis",25),("1 Crônicas",29),("2 Crônicas",36),("Esdras",10),("Neemias",13),("Ester",10),
("Jó",42),("Salmos",150),("Provérbios",31),("Eclesiastes",12),("Cantares",8),("Isaías",66),("Jeremias",52),("Lamentações",5),("Ezequiel",48),
("Daniel",12),("Oseias",14),("Joel",3),("Amós",9),("Obadias",1),("Jonas",4),("Miqueias",7),("Naum",3),("Habacuque",3),("Sofonias",3),
("Ageu",2),("Zacarias",14),("Malaquias",4),("Mateus",28),("Marcos",16),("Lucas",24),("João",21),("Atos",28),("Romanos",16),
("1 Coríntios",16),("2 Coríntios",13),("Gálatas",6),("Efésios",6),("Filipenses",4),("Colossenses",4),("1 Tessalonicenses",5),
("2 Tessalonicenses",3),("1 Timóteo",6),("2 Timóteo",4),("Tito",3),("Filemom",1),("Hebreus",13),("Tiago",5),("1 Pedro",5),
("2 Pedro",3),("1 João",5),("2 João",1),("3 João",1),("Judas",1),("Apocalipse",22)]

def slug(t):
    t = t.lower()
    for a, b in zip("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc"):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")

def proximo():
    """Devolve (indice_livro, livro, capitulo, ordem) do proximo capitulo ainda sem estudo."""
    feitos = set()
    for f in PASTA.glob("*.md"):
        m = re.search(r"^ordem:\s*(\d+)", f.read_text(encoding="utf-8"), re.M)
        if m:
            feitos.add(int(m.group(1)))
    for i, (livro, n) in enumerate(LIVROS, 1):
        for c in range(1, n + 1):
            if i * 1000 + c not in feitos:
                return i, livro, c, i * 1000 + c
    return None

PROMPT = """Você é um pastor evangélico brasileiro, estudioso da Bíblia, escrevendo um estudo para um blog. Escreva o estudo do capítulo {livro} {cap}.

Regras de conteúdo:
- Comece o corpo com a linha "Texto base: {livro} {cap}." e siga com o estudo.
- O estudo tem três movimentos, sempre em parágrafos corridos e sem rótulos: (1) contexto histórico e literário do capítulo (autoria tradicional, destinatários, época, costumes, o que o texto diz de fato); (2) leitura escatológica e cristológica: como o capítulo se liga a Cristo e ao desfecho da história bíblica (Novo Testamento, Apocalipse), apontando apenas ligações que o texto sustenta, sem forçar. Se o capítulo não tiver ligação direta, mostre o fio do plano de Deus; (3) aplicação para os dias de hoje, concreta e cotidiana.
- Feche com uma pergunta ao leitor, de modo natural, sem resumo redondo.
- Entre 900 e 1300 palavras. Português do Brasil, ortografia correta. Voz de pastor conversando com o leitor, como no púlpito: use "você" e "nós", frases curtas misturadas com algumas mais longas, uma imagem do cotidiano ou uma pergunta no meio do texto. Linguagem simples: evite palavras pomposas ou rebuscadas (outorgar, sublime, ardentemente, constituir, outrora, perfeita harmonia, rica tipologia) e evite abrir parágrafos com "Ao..." ou "Nesse sentido".
- A aplicação para hoje deve ter peso real, com situações concretas de trabalho, família, emoções, dinheiro ou fé.
- O ÚLTIMO parágrafo precisa terminar com uma pergunta ao leitor.
- Não invente fatos, datas, estatísticas, citações de autores, nem versículos. Citações da Bíblia só curtas e fiéis, ou paráfrases claras. Quando houver mais de uma interpretação séria, diga isso. Evite polêmicas denominacionais.
- Proibido: marcadores, listas, numeração, negrito, itálico, títulos, travessão (—), a construção "não só... mas também", frases como "é importante ressaltar" ou "vale destacar", enumerações sempre de três itens.

Responda SOMENTE com um JSON com estas chaves:
"titulo": o título completo no formato "{livro} {cap}: <tema curto em português>";
"tema": o tema curto, em 2 a 4 palavras;
"resumo": uma frase de até 200 caracteres;
"cena": descrição em inglês, até 35 palavras, de uma fotografia realista e humanizada que ilustre o tema do título: pessoas reais em uma situação concreta ligada ao capítulo (roupas simples da época bíblica nas cenas históricas, ou pessoas de hoje quando o tema for de aplicação), em um cenário natural ou cotidiano, luz natural. Rostos de costas, de perfil ou distantes. Nunca represente Deus nem Jesus, sem texto escrito;
"busca": lista com 4 buscas em inglês, de 2 ou 3 palavras comuns cada, para achar num banco de fotos uma foto real, clara e bonita ligada ao tema (ex.: "fishing boat lake", "wheat field sunrise"), sem nada sombrio;
"corpo": o texto do estudo."""

REVISAO = """Você é revisor de um blog bíblico evangélico brasileiro. Abaixo está um estudo de {livro} {cap}. Corrija: erros de português (ortografia brasileira, concordância, pontuação), qualquer afirmação histórica, bíblica ou teológica imprecisa ou inventada (remova ou corrija), e trechos com marcas de texto de máquina. Troque palavras rebuscadas por simples e deixe a voz de pastor falando ao leitor. Garanta que o último parágrafo termine com uma pergunta ao leitor. Mantenha a estrutura em parágrafos corridos e o tamanho. Não use marcadores, negrito, títulos nem travessão. Responda SOMENTE com um JSON {{"corpo": "..."}}.

{corpo}"""

def _post(url, chave, corpo, tentativas=3):
    for t in range(tentativas):
        req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"),
                                     headers={"x-goog-api-key": chave, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or t == tentativas - 1:
                raise
            time.sleep(10 * (t + 1))

def lista_modelos(chave, com_leves=False):
    """Modelos na ordem de tentativa. Os Flash atendem 20 pedidos por dia cada um, somando o vídeo; os Pro não têm cota grátis.
    com_leves: acrescenta os Flash Lite, que têm cota própria. Só para conferir: texto novo não é escrito por eles."""
    reserva = ["gemini-flash-latest", "gemini-3.6-flash"] + (["gemini-flash-lite-latest"] if com_leves else [])
    try:
        req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": chave})
        dados = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
    except Exception as e:
        print("lista de modelos falhou:", str(e)[:100]); return reserva
    evitar = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "vision", "learnlm", "preview", "exp")
    def ver(n):
        m = re.search(r"(\d+(?:\.\d+)*)", n); return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    ok = [m["name"].replace("models/", "") for m in dados.get("models", [])
          if "generateContent" in m.get("supportedGenerationMethods", []) and m["name"].replace("models/", "").startswith("gemini")
          and not any(x in m["name"] for x in evitar)]
    flash = sorted((n for n in ok if "flash" in n and "lite" not in n), key=lambda n: tuple(-x for x in ver(n)))
    leves = sorted((n for n in ok if "flash" in n and "lite" in n), key=lambda n: tuple(-x for x in ver(n)))
    return (flash[:3] + (leves[:2] if com_leves else [])) or reserva

def gemini(prompt, temperatura):
    chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not chave:
        raise RuntimeError("Sem GEMINI_API_KEY")
    modelos = [os.getenv("MODELO_TEXTO")] if os.getenv("MODELO_TEXTO") else lista_modelos(chave)
    ultimo = None
    for modelo in modelos:
        try:
            r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                {"contents": [{"parts": [{"text": prompt}]}],
                 "generationConfig": {"responseMimeType": "application/json", "temperature": temperatura}})
            txt = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip())
        except Exception as e:
            ultimo = e
            print(f"{modelo} falhou: {str(e)[:120]}")
    raise RuntimeError(f"Gemini indisponivel: {ultimo}")

def limpar(t):
    t = t.replace(" — ", ", ").replace("—", ", ").replace(" – ", ", ")
    t = re.sub(r"\*\*|__|^#+\s*|^[-*•]\s+|^\d+\.\s+", "", t, flags=re.M)
    return "\n\n".join(p.strip() for p in re.split(r"\n\s*\n", t.strip()) if p.strip())

def main():
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    PASTA.mkdir(parents=True, exist_ok=True)
    if not os.getenv("FORCAR") and any(f"data: {hoje}" in f.read_text(encoding="utf-8") for f in PASTA.glob("*.md")):
        print("Ja existe estudo de hoje."); return
    prox = proximo()
    if not prox:
        print("Bíblia inteira concluída."); return
    i, livro, cap, ordem = prox
    print(f"Escrevendo {livro} {cap}")
    r = gemini(PROMPT.format(livro=livro, cap=cap), 0.7)
    corpo = limpar(r["corpo"])
    try:
        rev = gemini(REVISAO.format(livro=livro, cap=cap, corpo=corpo), 0.2)
        novo = limpar(rev["corpo"])
        if len(novo.split()) >= 0.8 * len(corpo.split()):
            corpo = novo
    except Exception as e:
        print("Revisao ignorada:", str(e)[:120])
    palavras = len(corpo.split())
    if "Texto base" not in corpo[:60]:
        corpo = f"Texto base: {livro} {cap}.\n\n" + corpo
    if palavras < 650:
        print(corpo[:300])
        sys.exit(f"Estudo reprovado na checagem ({palavras} palavras). Nada publicado.")
    nome = f"{slug(livro)}-{cap}"
    img = ""
    buscas = r.get("busca") if isinstance(r.get("busca"), list) else str(r.get("busca") or "").split(";")
    buscas = [re.sub(r"[^A-Za-z ]", " ", str(b)).strip()[:60] for b in buscas][:5]
    destino = RAIZ / "blog" / "img" / f"estudo-{nome}.jpg"
    from PIL import Image
    tmp = destino.with_suffix(".png")
    if imagem_ia.criar(r.get("cena", ""), "realistic documentary photograph, natural light, ordinary people, natural anatomy and hands, faces turned away or distant, fully clothed, soft film grain, no text, no letters, no watermark", tmp):
        im = Image.open(tmp).convert("RGB"); w, h = im.size
        alvo = int(w * 630 / 1200); topo = int((h - alvo) * 0.45)
        im.crop((0, topo, w, topo + alvo)).resize((1200, 630), Image.LANCZOS).save(destino, quality=88)
        tmp.unlink(); img = f"/img/estudo-{nome}.jpg"
    elif foto_real.garantir(f"estudo-{nome}", buscas):      # sem imagem de IA: o texto já entra com uma foto real
        img = f"/img/estudo-{nome}.jpg"
    titulo = re.sub(r"\s+", " ", str(r["titulo"])).strip()
    if not titulo.startswith(f"{livro} {cap}"):
        titulo = f"{livro} {cap}: {r.get('tema', 'estudo')}"
    resumo = re.sub(r"\s+", " ", str(r.get("resumo", ""))).strip()[:220]
    cab = [f"titulo: {titulo}", f"slug: {nome}", f"data: {hoje}", f"serie: {livro}", f"livro: {livro}", f"capitulo: {cap}",
           f"ordem: {ordem}", f"tags: {livro} {cap} · {r.get('tema', '')}".rstrip(" ·"), f"resumo: {resumo}"]
    if img:
        cab.append(f"imagem: {img}")
    elif r.get("cena"):          # sem cota agora: a descrição fica guardada e o fluxo "Fotos do blog" tenta de madrugada
        cab.append("cena: " + re.sub(r"\s+", " ", str(r["cena"])).strip()[:400])
        if any(buscas):
            cab.append("busca: " + "; ".join(b for b in buscas if b))
    ordem_arq = f"{i:02d}-{cap:03d}"
    (PASTA / f"{ordem_arq}-{nome}.md").write_text("\n".join(cab) + "\n---\n" + corpo + "\n", encoding="utf-8")
    print(f"ok: {titulo} ({palavras} palavras)")

if __name__ == "__main__":
    main()

