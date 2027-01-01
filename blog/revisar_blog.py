#!/usr/bin/env python3
"""Revisão do blog depois de publicar: confere texto, imagem, narração e página, e corrige na hora.

Ordem: textos novos ou alterados primeiro; depois, alguns antigos por rodada, até a coleção inteira ter passado.
Correção de texto é cirúrgica: troca só o trecho errado, e só quando uma segunda consulta confirma o erro. Estilo, opinião,
aplicação e linha doutrinária não são tocados. Texto que não foi escrito pelo robô nunca é alterado, nem a foto dele: o achado vira pendência.
Imagem faltando, estragada, repetida ou que não combina é trocada por foto real, e a nova passa pela mesma conferência.
Tudo fica em blog/revisao.json. Sem o Gemini, as conferências que não dependem dele são feitas e o resto fica para a próxima rodada.

Uso: python blog/revisar_blog.py           revisa e corrige
     python blog/revisar_blog.py --no-ar   confere as páginas recentes no site publicado"""
import base64, hashlib, html, json, os, re, sys, time, urllib.request
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent)]
import estudos_diarios as ed
import foto_real

ESTADO = AQUI / "revisao.json"
NOVOS, ANTIGOS = 4, int(os.getenv("REVISAO_ANTIGOS") or 2)      # por rodada: a cota grátis do Gemini é dividida com os vídeos
NOTA_MINIMA = 6

PEDIDO = """Você é o revisor final de um blog bíblico evangélico brasileiro. O texto abaixo JÁ ESTÁ PUBLICADO, com a foto anexada. Procure só problemas reais.

TEXTO. Aponte apenas erro objetivo: trecho que contradiz a passagem bíblica citada, personagem, fato, livro ou capítulo trocado, citação bíblica errada, título, etiqueta ou resumo que falam de outro assunto, frase cortada ou repetida, palavra em outro idioma, erro de português. NÃO aponte estilo, opinião, aplicação pastoral nem interpretação que igrejas evangélicas sérias aceitam. Se não houver erro, devolva a lista vazia: isso é o normal.
Para cada erro: "trecho" é a cópia exata e curta do pedaço errado, como está no texto; "correcao" é o mesmo pedaço já corrigido, mudando o mínimo; "certeza" é "alta" só se você puder provar pela Bíblia ou pela gramática, senão "duvida".

FOTO. Dê nota de 0 a 10 para o quanto ela serve a este texto. 6 ou mais: combina com o tema ou é neutra e digna. 5 ou menos: fala de outro assunto, contradiz o texto, é sombria, tem corpo, rosto ou mão deformados, texto escrito, marca, roupa imprópria, símbolo de outra religião, ou retrata Deus ou Jesus.
"buscas": 4 buscas em inglês, de 2 ou 3 palavras comuns, para achar num banco de fotos uma foto real, clara e ligada ao tema.

Responda SOMENTE com JSON: {"erros": [{"trecho": "", "correcao": "", "problema": "", "certeza": "alta"}], "foto": {"nota": 0, "motivo": "", "buscas": []}}

"""
CONFIRMAR = """Outro revisor propôs as correções abaixo num texto bíblico evangélico já publicado. Confira cada uma com rigor, pela Bíblia e pela gramática do português do Brasil. Aprove ("sim") só se o trecho original estiver mesmo errado E a correção estiver certa, sem mudar o sentido além do erro. Na dúvida, "nao". Responda SOMENTE com um JSON: uma lista de textos "sim" ou "nao", na mesma ordem.

"""
SO_FOTO = """Esta foto vai ilustrar o texto de blog cristão "%s" (%s): %s
Dê nota de 0 a 10 com os mesmos cuidados: 6 ou mais se combina com o tema ou é neutra e digna; 5 ou menos se fala de outro assunto, é sombria, tem deformação, texto escrito, marca, roupa imprópria, símbolo de outra religião, ou retrata Deus ou Jesus. Responda SOMENTE com JSON: {"nota": 0, "motivo": ""}"""


# ---------------------------------------------------------------- leitura
def ler_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ler(arquivo):
    cab, _, corpo = arquivo.read_text(encoding="utf-8").partition("\n---\n")
    campo = lambda k: (re.search(rf"^{k}:[ \t]*(.*)$", cab, re.M) or [None, ""])[1].strip()
    estudo = arquivo.parent.name == "estudos"
    p = {k: campo(k) for k in ("titulo", "slug", "data", "tags", "resumo", "imagem", "serie")}
    numero = re.match(r"(\d+)-", arquivo.name)
    p.update(arquivo=arquivo, cab=cab, corpo=corpo.strip(), estudo=estudo, nome=("estudo-" if estudo else "") + p["slug"],
             # os dez primeiros textos e os "extra" vieram do proprietário: aqui só se aponta, não se mexe
             robo=estudo or bool(numero and int(numero[1]) > 10))
    p["foto"] = AQUI / p["imagem"].lstrip("/") if p["imagem"].startswith("/img/") and (AQUI / p["imagem"].lstrip("/")).is_file() \
        else AQUI / "img" / f"{p['nome']}.jpg"
    return p


def todos():
    return [ler(f) for pasta in ("posts", "estudos") for f in sorted((AQUI / pasta).glob("*.md"))]


def assinatura(p):
    foto = p["foto"].read_bytes() if p["foto"].is_file() else b""
    return hashlib.sha256((p["titulo"] + p["tags"] + p["resumo"] + p["corpo"]).encode() + foto).hexdigest()[:16]


# ---------------------------------------------------------------- conferências que não dependem de IA
def passagem(t):
    m = re.search(r"((?:[123]\s)?[A-ZÀ-Ú][a-zà-ú]+)\s+(\d{1,3})", t or "")
    return (m[1].rstrip("s"), m[2]) if m else None      # "Salmo 42" e "Salmos 42" são o mesmo


def defeito_da_foto(p, colecao):
    if not p["foto"].is_file():
        return "faltando"
    try:
        im = Image.open(p["foto"]); im.load()
    except Exception:
        return "arquivo estragado"
    if im.width < 600:
        return "pequena demais"
    dados = p["foto"].read_bytes()
    gemeas = [o for o in colecao if o["nome"] != p["nome"] and o["foto"].is_file() and o["foto"].stat().st_size == len(dados)
              and o["foto"].read_bytes() == dados]
    if any(o["data"] <= p["data"] for o in gemeas):
        return f"repetida ({gemeas[0]['nome']})"
    return ""


def defeitos_do_texto(p):
    ruins = []
    base = re.search(r"Texto base:([^\n]*)", p["corpo"])
    etiqueta = passagem(p["tags"])
    if base and etiqueta and f"{etiqueta[0]}" not in base[1]:
        ruins.append(f"a etiqueta diz {' '.join(etiqueta)} e o texto base diz{base[1]}")
    if p["estudo"] and passagem(p["titulo"]) != etiqueta:
        ruins.append("o título e a etiqueta falam de capítulos diferentes")
    paragrafos = [x.strip() for x in p["corpo"].split("\n\n") if len(x) > 80]
    if len(paragrafos) != len(set(paragrafos)):
        ruins.append("parágrafo repetido")
    if p["robo"]:
        if len(p["corpo"].split()) < 450:
            ruins.append("texto curto demais, pode ter sido cortado")
        if p["corpo"][-1:] not in ".?!”\"":
            ruins.append("o texto termina no meio de uma frase")
    for k in ("titulo", "tags", "resumo"):
        if not p[k]:
            ruins.append(f"sem {k}")
    return ruins


# ---------------------------------------------------------------- Gemini
def perguntar(pedido, foto=None, com_leves=True):
    """Uma consulta, com ou sem foto. Devolve o JSON, ou None se o Gemini não atender. Os modelos leves só entram como reserva."""
    chave = os.getenv("GEMINI_API_KEY")
    if not chave:
        return None
    partes = [{"text": pedido}]
    if foto:
        im = Image.open(foto).convert("RGB"); im.thumbnail((900, 900))
        b = BytesIO(); im.save(b, "JPEG", quality=82)
        partes.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}})
    for modelo in ed.lista_modelos(chave, com_leves=com_leves):
        try:
            r = ed._post(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                         {"contents": [{"parts": partes}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}, tentativas=2)
            t = r["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(re.sub(r"^```(?:json)?|```$", "", t.strip(), flags=re.M).strip())
        except Exception as e:
            print(f"  {modelo} não atendeu ({str(e)[:80]})")
    return None


def nota(x):
    try:
        return float((x or {}).get("nota"))
    except (TypeError, ValueError, AttributeError):
        return None


# ---------------------------------------------------------------- correções
def valida(p, erro):
    """A troca precisa ser pequena, exata e sem ambiguidade. O texto base e o cabeçalho não mudam por aqui."""
    if not isinstance(erro, dict):
        return False
    antes, depois = str(erro.get("trecho") or ""), ed.limpar(str(erro.get("correcao") or ""))
    # espaço na ponta do trecho: a correção vem aparada e colaria as palavras vizinhas
    return (antes and depois and antes != depois and antes == antes.strip() and 3 <= len(antes) <= 400 and "\n" not in antes + depois
            and (p["corpo"] + "\n" + p["resumo"]).count(antes) == 1 and not antes.startswith("Texto base")
            and abs(len(depois) - len(antes)) <= max(40, len(antes) // 2))


def corrigir_texto(p, erros):
    """Aplica o que foi confirmado. Devolve (feitas, pendentes, ainda_falta_confirmar)."""
    erros = [e for e in erros if isinstance(e, dict) and str(e.get("problema") or e.get("trecho") or "").strip()][:12]
    certos = [e for e in erros if str(e.get("certeza")).lower() == "alta" and p["robo"] and valida(p, e)]
    pendentes = [e for e in erros if e not in certos]
    feitas = []
    if certos:
        votos = perguntar(CONFIRMAR + f"Texto: {p['titulo']} ({p['tags']})\n" + json.dumps(
            [{"original": e["trecho"], "correcao": e["correcao"], "motivo": e.get("problema", "")} for e in certos], ensure_ascii=False),
            com_leves=False)                    # mudar texto publicado exige um modelo principal; sem ele, fica para a próxima rodada
        if not isinstance(votos, list) or len(votos) != len(certos):
            return [], pendentes, True
        corpo, resumo, mudou = p["corpo"], p["resumo"], 0
        for e, v in zip(certos, votos):
            depois = ed.limpar(str(e["correcao"]))
            mudou += len(e["trecho"])
            if str(v).strip().lower() == "sim" and (corpo + "\n" + resumo).count(e["trecho"]) == 1 and mudou <= 0.15 * len(p["corpo"]):
                corpo, resumo = corpo.replace(e["trecho"], depois), resumo.replace(e["trecho"], depois)
                feitas.append({"antes": e["trecho"], "depois": depois, "motivo": str(e.get("problema", ""))[:200]})
            else:
                pendentes.append(e)
        if feitas:
            if resumo != p["resumo"]:
                p["cab"] = re.sub(r"^resumo:.*$", lambda _: f"resumo: {resumo}", p["cab"], count=1, flags=re.M)
            p["arquivo"].write_text(p["cab"] + "\n---\n" + corpo + "\n", encoding="utf-8")
            p["corpo"], p["resumo"] = corpo, resumo
    return feitas, [f"{str(e.get('problema', ''))[:160]}: “{str(e.get('trecho', ''))[:120]}”" for e in pendentes], False


def trocar_foto(p, buscas, motivo):
    """Troca por foto real e confere a nova. Só fica com ela se for melhor que a anterior. Devolve a nota final, ou None."""
    destino = AQUI / "img" / f"{p['nome']}.jpg"
    anterior = destino.read_bytes() if destino.is_file() else None
    registro = foto_real.registro()
    recusadas, melhor = set(), None
    if p["nome"] in registro:
        recusadas.add(str(registro[p["nome"]]["id"]))
    termos = [re.sub(r"[^A-Za-z ]", " ", str(b)).strip()[:60] for b in (buscas or [])][:5]
    for _ in range(3):
        if not foto_real.garantir(p["nome"], termos, evitar=recusadas):
            break
        escolha = foto_real.registro()[p["nome"]]
        r = perguntar(SO_FOTO % (p["titulo"], p["tags"], p["resumo"]), destino)
        n = nota(r)
        if n is None and motivo == "nota":      # havia foto e não dá para provar que a nova é melhor: volta a anterior
            break
        if melhor is None or (n or 0) > (melhor[0] or 0):
            melhor = (n, destino.read_bytes(), escolha)
        if n is None or n >= NOTA_MINIMA:
            break
        recusadas.add(str(escolha["id"]))
    feitas = foto_real.registro()
    if melhor and (motivo != "nota" or (melhor[0] or 0) >= NOTA_MINIMA):
        destino.write_bytes(melhor[1]); feitas[p["nome"]] = melhor[2]
        foto_real.gravar(feitas)
        cab = re.sub(r"^(imagem|cena|busca):.*\n?", "", p["cab"] + "\n", flags=re.M).rstrip("\n") + f"\nimagem: /img/{p['nome']}.jpg"
        p["arquivo"].write_text(cab + "\n---\n" + p["corpo"] + "\n", encoding="utf-8")
        p["cab"], p["foto"] = cab, destino
        return melhor[0], True
    if anterior is not None:                      # nada melhor: fica a que estava
        destino.write_bytes(anterior)
        feitas.pop(p["nome"], None)
        if p["nome"] in registro:
            feitas[p["nome"]] = registro[p["nome"]]
        foto_real.gravar(feitas)
    return None, False


def revisar(p, colecao):
    """Revisa um texto e devolve a ficha dele."""
    print(f"- {p['nome']}")
    ficha = {"data": datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d %H:%M"), "correcoes": [], "pendencias": defeitos_do_texto(p), "completa": True}
    quebrada = defeito_da_foto(p, colecao)
    r = perguntar(PEDIDO + f"Título: {p['titulo']}\nEtiqueta: {p['tags']}\nResumo: {p['resumo']}\n\n{p['corpo'][:30000]}"
                  + ("\n\n(Sem foto para avaliar: dê nota 0.)" if quebrada in ("faltando", "arquivo estragado") else ""),
                  None if quebrada in ("faltando", "arquivo estragado") else p["foto"])
    if not isinstance(r, dict):
        r, ficha["completa"] = {}, False
    erros = r.get("erros") if isinstance(r.get("erros"), list) else []
    feitas, duvidas, falta = corrigir_texto(p, erros)
    ficha["pendencias"] += duvidas
    ficha["correcoes"] += [{"texto": f} for f in feitas]
    if falta:
        ficha["completa"] = False
    foto = r.get("foto") if isinstance(r.get("foto"), dict) else {}
    n = nota(foto)
    if quebrada or (n is not None and n < NOTA_MINIMA):
        motivo = f"imagem {quebrada}" if quebrada else f"não combina: {str(foto.get('motivo', ''))[:160]}"
        nova, trocou = trocar_foto(p, foto.get("buscas"), "quebrada" if quebrada else "nota") if p["robo"] else (None, False)
        if trocou:
            ficha["correcoes"].append({"imagem": {"motivo": motivo, "nota_antes": n, "nota_depois": nova}})
            n = nova
        else:
            ficha["pendencias"].append(f"foto: {motivo}")
    ficha["nota_da_foto"] = n
    ficha["assinatura"] = assinatura(p)
    for c in ficha["correcoes"]:
        print("  corrigido:", json.dumps(c, ensure_ascii=False)[:300])
    for d in ficha["pendencias"]:
        print("  pendente:", d[:300])
    if not ficha["completa"]:
        print("  o Gemini não atendeu: volta na próxima rodada")
    return ficha


def perto_do_video(agora):
    """A cota grátis do Gemini é a mesma do vídeo das 10h e das 22h: a revisão não começa logo antes nem durante a montagem."""
    minuto = agora.hour * 60 + agora.minute
    return 8 * 60 + 50 <= minuto < 10 * 60 + 30 or 20 * 60 + 50 <= minuto < 22 * 60 + 50


def main():
    if perto_do_video(datetime.now(ZoneInfo("America/Sao_Paulo"))):
        print("Hora do vídeo: a revisão fica para a próxima rodada."); return
    estado, colecao = ler_estado(), todos()
    def falta(p):
        f = estado.get(p["nome"])
        return not f or not f.get("completa") or f.get("assinatura") != assinatura(p)
    fila = sorted((p for p in colecao if falta(p)), key=lambda p: p["data"], reverse=True)
    corte = datetime.now(ZoneInfo("America/Sao_Paulo")).timestamp() - 3 * 86400
    recente = lambda p: p["data"] >= datetime.fromtimestamp(corte).date().isoformat()
    quebrados = [p for p in fila if defeito_da_foto(p, colecao)]
    novos = quebrados + [p for p in fila if recente(p) and p not in quebrados]
    vez = novos[:NOVOS] + [p for p in fila if p not in novos][:ANTIGOS]
    print(f"{len(colecao)} textos, {len(fila)} por revisar, {len(vez)} nesta rodada")
    for p in vez:
        try:
            estado[p["nome"]] = revisar(p, colecao)
        except Exception as e:                     # um texto com problema não impede os outros
            print("  falhou:", type(e).__name__, str(e)[:120])
            estado[p["nome"]] = {"completa": False, "pendencias": ["a revisão falhou; tenta de novo na próxima rodada"], "correcoes": []}
        ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- o que o leitor vê
def no_ar():
    """Abre as páginas recentes no site publicado: título certo, foto e narração que respondem. Espera o site atualizar."""
    dominio = json.loads((AQUI / "site.json").read_text(encoding="utf-8"))["dominio"]
    abrir = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (revisao do blog)", "Cache-Control": "no-cache"}), timeout=40)
    def problema(p):
        try:
            url = f"https://{dominio}/{'estudos' if p['estudo'] else 'blog'}/{p['slug']}/"
            with abrir(url) as r:
                pagina = html.unescape(r.read().decode("utf-8"))
            if p["titulo"] not in pagina:
                return "a página não mostra o título"
            fim = re.sub(r"[*_`]", "", p["corpo"].split("\n\n")[-1])[-60:]
            if fim not in re.sub(r"<[^>]+>", "", pagina):
                return "a página está com uma versão antiga ou cortada do texto"
            if p["foto"].is_file():                # texto sem foto é avisado pelo Plantão: repetir esta rodada não resolveria
                if f"/img/{p['foto'].name}" not in pagina:
                    return "a página está sem a foto"
                with abrir(f"https://{dominio}/img/{p['foto'].name}") as r:
                    if len(r.read()) != p["foto"].stat().st_size:
                        return "a foto publicada é outra"
            som = re.search(r'src="(/audio/[^"]+\.mp3[^"]*)"', pagina)
            if som:
                with abrir(f"https://{dominio}{som[1]}") as r:
                    r.read(1000)
            return ""
        except Exception as e:
            return f"não abriu ({type(e).__name__} {getattr(e, 'code', '')})".strip()
    fila = sorted(todos(), key=lambda p: p["data"], reverse=True)[:6]
    for tentativa in range(8):
        ruins = [(p, m) for p in fila if (m := problema(p))]
        if not ruins:
            print(f"No ar: {len(fila)} páginas recentes conferidas, todas certas."); return
        fila_ruim = "; ".join(f"{p['nome']}: {m}" for p, m in ruins)
        print(f"ainda não: {fila_ruim}"); time.sleep(45)
    sys.exit("O site publicado não está igual ao conteúdo: " + fila_ruim)


if __name__ == "__main__":
    no_ar() if "--no-ar" in sys.argv else main()
