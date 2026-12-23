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
LIVRE = re.compile(r"^[\wÀ-ÿ ,.:;?!'’\"“”()\-–/%]+$")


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
    return erros


if __name__ == "__main__":
    problemas = validar()
    for p in problemas:
        print("ERRO:", p)
    print("calendário válido" if not problemas else f"{len(problemas)} problema(s)")
    sys.exit(1 if problemas else 0)
