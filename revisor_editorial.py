"""Agente de revisão editorial e regra de saúde.

Lê o texto que vai ao ar (título, parágrafos, legenda, slides) e devolve a lista de problemas. Não reescreve nada e não custa nada:
são regras fixas, as mesmas da missão do canal (Cristo no centro, sem denominação, acolhimento, sem exploração da fé).

Uso no código:  from revisor_editorial import revisar;  problemas = revisar([titulo, *paragrafos, legenda])
Uso na linha de comando:  python revisor_editorial.py arquivo.txt
"""
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "estrategia"))
from validar import PROIBIDOS, PERIGOSO   # noqa: E402  (regras de saúde e de links, em um lugar só)

REGRAS = [
    ("denominação", re.compile(r"\b(cat[oó]lic\w*|batista\w*|pentecostal\w*|assembleia de deus|presbiteri\w*|metodista\w*|"
                               r"luteran\w*|adventista\w*|testemunhas de jeov[aá]|mórmon\w*|mormon\w*|igreja universal|"
                               r"congrega[cç][aã]o crist[aã]|ortodox[ao]s?|an?glican\w*)\b", re.I),
     "cita uma denominação específica; o canal não tem denominação"),
    ("dono do canal", re.compile(r"\b(pastor\s+kleber|kleber)\b", re.I),
     "liga o nome do proprietário ao canal ou a uma igreja"),
    ("pedido de dinheiro", re.compile(r"\b(pix|d[ií]zimo|doe agora|fa[cç]a uma doa[cç][aã]o|oferta de sementes|compre|assine o curso)\b", re.I),
     "pede dinheiro ou vende algo; fé não se explora"),
    ("promessa", re.compile(r"\b(milagre garantido|prosperidade garantida|b[eê]n[cç][aã]o garantida|voc[eê] ser[aá] curad[oa]|vai ficar rico)\b", re.I),
     "promessa que o canal não pode cumprir"),
    ("ataque", re.compile(r"\b(igreja falsa|falsos (pastores|crist[aã]os)|seita|herege\w*)\b", re.I),
     "ataque a grupos de fé; o canal acolhe"),
]


def revisar(textos):
    """Devolve a lista de problemas encontrados (vazia se o texto está dentro das regras)."""
    texto = "\n".join(t for t in textos if t)
    problemas = []
    if PROIBIDOS.search(texto):
        problemas.append("saúde: diagnóstico, promessa de cura ou desestímulo a tratamento")
    if PERIGOSO.search(texto):
        problemas.append("link, código ou símbolo não permitido")
    for nome, regra, motivo in REGRAS:
        achou = regra.search(texto)
        if achou:
            problemas.append(f"{nome}: {motivo} ('{achou.group(0)[:30]}')")
    return problemas


if __name__ == "__main__":
    ps = revisar([Path(sys.argv[1]).read_text(encoding="utf-8")])
    print("\n".join(ps) if ps else "texto dentro das regras editoriais")
    sys.exit(1 if ps else 0)
