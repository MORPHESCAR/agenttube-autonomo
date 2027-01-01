"""Cópia própria do blog. Prepara o texto para a voz: citações bíblicas viram fala por extenso.

A voz lê "Lucas 18:9-14" como horário ("Lucas 18 horas e 9 minutos"). Aqui a citação vira
"Lucas, capítulo 18, versículos 9 ao 14" antes de ir para a síntese. Só mexe em citação
com nome de livro bíblico; horário de verdade ("às 18:30") não é tocado.
"""
import re

LIVROS = [
    "Gênesis", "Êxodo", "Levítico", "Números", "Deuteronômio", "Josué", "Juízes", "Rute",
    "Samuel", "Reis", "Crônicas", "Esdras", "Neemias", "Ester", "Jó", "Salmos", "Salmo",
    "Provérbios", "Eclesiastes", "Cantares", "Cântico dos Cânticos", "Isaías", "Jeremias",
    "Lamentações", "Ezequiel", "Daniel", "Oseias", "Oséias", "Joel", "Amós", "Obadias",
    "Jonas", "Miqueias", "Miquéias", "Naum", "Habacuque", "Sofonias", "Ageu", "Zacarias",
    "Malaquias", "Mateus", "Marcos", "Lucas", "João", "Atos", "Romanos", "Coríntios",
    "Gálatas", "Efésios", "Filipenses", "Colossenses", "Tessalonicenses", "Timóteo", "Tito",
    "Filemom", "Filemon", "Hebreus", "Tiago", "Pedro", "Judas", "Apocalipse",
]
ORDINAIS = {"1": "Primeira", "2": "Segunda", "3": "Terceira"}
TRACO = r"\s*[-–—]\s*"
NUM = r"\d{1,3}"

_livro = "|".join(sorted((re.escape(l) for l in LIVROS), key=len, reverse=True))
CITACAO = re.compile(
    rf"(?<![\w])(?:(?P<ord>[123])\s*[ºo]?\s+)?(?P<livro>{_livro})\s*,?\s+"
    rf"(?P<cap>{NUM})\s*[:.]\s*(?P<vers>{NUM}(?:(?:{TRACO}|\s*,\s*|\s+e\s+){NUM})*)(?!\d)",
    re.IGNORECASE,
)
ABREV = re.compile(rf"\b(vv?)\.\s*(?P<vers>{NUM}(?:(?:{TRACO}|\s*,\s*|\s+e\s+){NUM})*)", re.IGNORECASE)


def _versiculos(trecho):
    """'9-14' -> 'versículos 9 ao 14'; '9' -> 'versículo 9'; '9,11,14' -> 'versículos 9, 11 e 14'."""
    if re.search(TRACO, trecho) and not re.search(r",|\se\s", trecho):
        a, b = [n for n in re.split(TRACO, trecho.strip()) if n]
        return f"versículos {a} ao {b}"
    nums = re.findall(NUM, trecho)
    if len(nums) == 1:
        return f"versículo {nums[0]}"
    return "versículos " + ", ".join(nums[:-1]) + " e " + nums[-1]


def _citacao(m):
    livro = m.group("livro")
    ordinal = ORDINAIS.get(m.group("ord") or "")
    nome = f"{ordinal} {livro}" if ordinal else livro
    if livro.lower().startswith("salmo"):  # salmo se fala pelo número: "Salmo 23, versículo 1"
        return f"{nome} {m.group('cap')}, {_versiculos(m.group('vers'))}"
    return f"{nome}, capítulo {m.group('cap')}, {_versiculos(m.group('vers'))}"


def _abreviacao(m):
    if m.group(1).lower() == "vv":
        return _versiculos(m.group("vers"))
    return f"versículo {re.findall(NUM, m.group('vers'))[0]}"


def para_a_voz(texto):
    texto = CITACAO.sub(_citacao, texto)
    return ABREV.sub(_abreviacao, texto)


def abertura(referencia, paragrafos):
    """Frase de abertura do vídeo completo, dita uma vez: "A palavra de hoje está em Lucas, capítulo 18...".

    Devolve "" se a referência não puder ser lida com segurança ou se a mensagem já cita a passagem.
    """
    ref = (referencia or "").strip().rstrip(".")
    if not ref:
        return ""
    achou = CITACAO.search(ref)
    if not achou and not re.fullmatch(rf"(?:[123]\s*)?(?:{_livro})\s+{NUM}", ref, re.IGNORECASE):
        return ""  # só abre com passagem que o programa sabe ler: livro conhecido, com capítulo e versículo
    livro = achou.group("livro") if achou else ref.split()[0]
    if any(livro.lower() in p.lower() for p in paragrafos):
        return ""
    falada = para_a_voz(ref)
    return f"A palavra de hoje está em {falada}."
