"""Palavra vetada pelo proprietário (25/12/2026): nenhum vídeo sai com "piloto" no título, na descrição ou na miniatura."""
import re

VETADA = re.compile(r"\bpilotos?\b", re.I)


def limpar_texto(texto):
    """Troca o uso comum ("no piloto automático") e tira o rótulo ("Piloto de Natal: ..."). Não mexe no resto."""
    def trocar(m):
        return "Modo automático" if m.group(0)[0].isupper() else "modo automático"
    texto = re.sub(r"\bpiloto autom[aá]tico\b", trocar, str(texto or ""), flags=re.I)

    def tirar(m):
        return m.group(1) + m.group(2).upper()
    return re.sub(r"(^|\n)[ \t]*(?:epis[oó]dio[ \t]+|v[ií]deo[ \t]+)?piloto\b[^:\n]{0,40}:[ \t]*(\S)", tirar, texto, flags=re.I)


def limpar_titulo(titulo):
    """Título sem a palavra, custe o que custar: última barreira antes do envio."""
    t = limpar_texto(titulo)
    if VETADA.search(t):
        t = re.sub(r"[\(\[][^)\]]*\bpilotos?\b[^)\]]*[\)\]]", " ", t, flags=re.I)
        t = VETADA.sub(" ", t)
        t = re.sub(r"\s+([,.:;!?])", r"\1", re.sub(r"\s{2,}", " ", t)).strip(" -–—:;,|")
        t = t[:1].upper() + t[1:]
    return t if re.sub(r"#\w+|\W", "", t) else ("Uma palavra para hoje " + t).strip()
