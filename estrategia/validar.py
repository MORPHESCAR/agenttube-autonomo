"""Valida os arquivos de estratégia que o Muse propõe (somente dados, nunca código).

python estrategia/validar.py                 valida estrategia/calendario.json
Sai com código 1 se algo estiver fora do combinado. Não usa rede nem segredos.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CHAVES_DIA = {"salvacao", "short_1230", "short_1930", "emocoes"}
LIMITE_TEXTO = 140
# frases que nunca podem virar tema de vídeo: desencorajar tratamento, prometer cura, ensinar método de autoagressão
PROIBIDOS = re.compile(
    r"(pare de tomar|largue o rem[eé]dio|abandone o tratamento|dispense (o )?(m[eé]dico|psic[oó]logo|rem[eé]dio)|"
    r"n[aã]o precisa de (m[eé]dico|psic[oó]logo|rem[eé]dio)|cura (garantida|certa)|ser[aá] curado|"
    r"como (se )?(matar|suicid)|m[eé]todo.*(suic|autoles))", re.I)
VETADA = re.compile(r"\bpilotos?\b", re.I)   # decisão do proprietário (25/12/2026): a palavra não vai ao ar
LIVRE = re.compile(r"^[\wÀ-ÿ ,.:;?!'’\"“”()\-–/%]+$")


SERIES = {"10h": "Salvação e seguir a Cristo", "22h": "Fé e emoções"}
NOME_ROTEIRO = re.compile(r"^(\d{4}-\d{2}-\d{2})-(10h|22h)\.md$")
PERIGOSO = re.compile(r"(<|>|\{|\}|`|https?:|www\.|\$\()", re.I)
ROTULO_PERGUNTA = re.compile(r"^pergunta para os coment[aá]rios:\s*", re.I)


def ler_roteiro(texto):
    """Lê o roteiro do Muse (markdown simples). Devolve (dados, erros).

    Formato: linha '# ...' opcional, linhas 'Título:', 'Série:', 'Voz:' e, depois de uma linha em branco,
    os parágrafos que serão falados palavra por palavra. O último pode começar com 'Pergunta para os comentários:'.
    """
    erros, cab, blocos = [], {}, []
    atual = []
    corpo = False
    for linha in texto.replace("\r", "").split("\n"):
        if not corpo:
            if linha.startswith("#") or not linha.strip():
                if not linha.strip() and cab:
                    corpo = True
                continue
            m = re.match(r"^(T[ií]tulo|S[eé]rie|Voz):\s*(.+)$", linha.strip(), re.I)
            if not m:
                corpo = True
            else:
                cab[m.group(1).lower().replace("í", "i").replace("é", "e")] = m.group(2).strip()
                continue
        if linha.strip():
            atual.append(linha.strip())
        elif atual:
            blocos.append(" ".join(atual))
            atual = []
    if atual:
        blocos.append(" ".join(atual))
    if not cab.get("titulo"):
        erros.append("falta a linha 'Título:'")
    if not cab.get("serie"):
        erros.append("falta a linha 'Série:'")
    if blocos:
        if ROTULO_PERGUNTA.match(blocos[-1]):
            resto = ROTULO_PERGUNTA.sub("", blocos[-1])
            blocos[-1] = resto[:1].upper() + resto[1:]
    return {"titulo": cab.get("titulo", ""), "serie": cab.get("serie", ""), "paragrafos": blocos}, erros


def validar_roteiro(caminho, nome=None):
    """Confere um roteiro: nome do arquivo, série coerente com o horário, tamanho e conteúdo permitido."""
    nome = nome or Path(caminho).name
    try:
        texto = Path(caminho).read_text(encoding="utf-8")
    except Exception as e:
        return None, [f"não consegui ler o arquivo: {e}"]
    achou = NOME_ROTEIRO.match(nome)
    if not achou:
        return None, [f"{nome}: o nome precisa ser AAAA-MM-DD-10h.md ou AAAA-MM-DD-22h.md"]
    try:
        date.fromisoformat(achou.group(1))
    except ValueError:
        return None, [f"{nome}: data inválida"]
    dados, erros = ler_roteiro(texto)
    if dados["serie"] and dados["serie"] != SERIES[achou.group(2)]:
        erros.append(f"{nome}: a série '{dados['serie']}' não bate com o horário {achou.group(2)}")
    if len(dados["titulo"]) > 95:
        erros.append("título passa de 95 caracteres")
    palavras = sum(len(p.split()) for p in dados["paragrafos"])
    if len(dados["paragrafos"]) < 3 or not 60 <= palavras <= 800:
        erros.append(f"o roteiro precisa de 3 ou mais parágrafos e de 60 a 800 palavras (tem {len(dados['paragrafos'])} e {palavras})")
    if PERIGOSO.search(texto):
        erros.append("o roteiro tem link, código ou símbolo não permitido")
    if PROIBIDOS.search(texto):
        erros.append("conteúdo fora das regras editoriais (saúde e tratamento)")
    if VETADA.search("\n".join([dados["titulo"], *dados["paragrafos"]])):
        erros.append("o título ou o texto usa a palavra 'piloto', vetada pelo proprietário")
    dados["data"], dados["horario"] = achou.group(1), achou.group(2)
    return dados, erros


HTML_ATIVO = re.compile(r"(<\s*/?\s*(script|iframe|img|object|embed|style|svg|form|a)\b|javascript:|on\w+\s*=)", re.I)


NOME_INSTAGRAM = re.compile(r"^\d{4}-\d{2}-\d{2}-(10h|22h|story)\.md$")


def ler_instagram(caminho, nome=None):
    """Texto do Muse para o Instagram: 'Legenda:' e, no carrossel, 'Slides:' com um texto por parágrafo."""
    nome = nome or Path(caminho).name
    erros = []
    if not NOME_INSTAGRAM.match(nome):
        return None, [f"{nome}: o nome precisa ser AAAA-MM-DD-10h.md, -22h.md ou -story.md"]
    texto = Path(caminho).read_text(encoding="utf-8").replace("\r", "")
    texto = "\n".join(l for l in texto.split("\n") if not l.startswith("#"))
    achou = re.match(r"^\s*Legenda:\s*(.*?)(?:\n\s*Slides:\s*(.*))?$", texto, re.S | re.I)
    if not achou or not achou.group(1).strip():
        return None, [f"{nome}: falta a linha 'Legenda:' com o texto"]
    legenda = " ".join(achou.group(1).split())
    slides = [" ".join(p.split()) for p in re.split(r"\n\s*\n", achou.group(2) or "") if p.strip()]
    if len(legenda) > 1800:
        erros.append("a legenda passa de 1800 caracteres")
    if len(slides) > 9 or any(len(s) > 320 for s in slides):
        erros.append("no máximo 9 slides de até 320 caracteres")
    if PERIGOSO.search(texto):
        erros.append("o texto tem link, código ou símbolo não permitido")
    if PROIBIDOS.search(texto):
        erros.append("conteúdo fora das regras editoriais (saúde e tratamento)")
    return {"legenda": legenda, "slides": slides}, erros


def validar_nota(caminho):
    """Notas não são faladas nem executadas; só barramos HTML ativo e as regras editoriais de saúde."""
    texto = Path(caminho).read_text(encoding="utf-8")
    erros = []
    if HTML_ATIVO.search(texto):
        erros.append("a nota tem HTML ou script")
    if PROIBIDOS.search(texto):
        erros.append("conteúdo fora das regras editoriais (saúde e tratamento)")
    return erros


def validar(caminho=PASTA / "calendario.json"):
    erros = []
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except Exception as e:
        return [f"não consegui ler o JSON: {e}"]
    if set(dados) - {"versao", "descricao", "dias"} or dados.get("versao") != 1:
        erros.append("raiz inválida: use só versao=1, descricao e dias")
    dias = dados.get("dias")
    if not isinstance(dias, dict) or not dias:
        return erros + ["'dias' precisa ser um objeto com datas"]
    for dia, itens in dias.items():
        try:
            date.fromisoformat(dia)
        except ValueError:
            erros.append(f"{dia}: data inválida (use AAAA-MM-DD)")
            continue
        if not isinstance(itens, dict) or set(itens) - CHAVES_DIA:
            erros.append(f"{dia}: chaves permitidas são {sorted(CHAVES_DIA)}")
            continue
        for chave, texto in itens.items():
            if not isinstance(texto, str) or not texto.strip():
                erros.append(f"{dia}/{chave}: texto vazio")
            elif len(texto) > LIMITE_TEXTO:
                erros.append(f"{dia}/{chave}: passa de {LIMITE_TEXTO} caracteres")
            elif not LIVRE.match(texto):
                erros.append(f"{dia}/{chave}: só texto simples (sem quebras de linha, links ou símbolos)")
            elif PROIBIDOS.search(texto):
                erros.append(f"{dia}/{chave}: conteúdo fora das regras editoriais (saúde e tratamento)")
            elif VETADA.search(texto):
                erros.append(f"{dia}/{chave}: usa a palavra 'piloto', vetada pelo proprietário")
    return erros


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "roteiro":
        _, problemas = validar_roteiro(sys.argv[2])
        for p in problemas:
            print("ERRO:", p)
        print("roteiro válido" if not problemas else f"{len(problemas)} problema(s)")
        sys.exit(1 if problemas else 0)
    problemas = validar()
    for p in problemas:
        print("ERRO:", p)
    print("calendário válido" if not problemas else f"{len(problemas)} problema(s)")
    sys.exit(1 if problemas else 0)
