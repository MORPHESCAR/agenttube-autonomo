"""Lê o calendário editorial (estrategia/calendario.json) e devolve o tema planejado para hoje.

Qualquer problema (arquivo ausente, JSON quebrado, dia sem tema) devolve None e o agente segue com o
rodízio de temas de sempre. Este módulo nunca interrompe a publicação.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent / "estrategia" / "calendario.json"


def _hoje(agora=None):
    # DATA_EDITORIAL só serve para ensaiar um dia futuro em teste manual; a produção não define essa variável
    forcada = os.getenv("DATA_EDITORIAL", "").strip()
    if forcada:
        return forcada
    brasilia = timezone(timedelta(hours=-3))
    return (agora or datetime.now(brasilia)).astimezone(brasilia).date().isoformat()


def roteiro_do_dia(serie, agora=None):
    """Roteiro do Muse (estrategia/roteiros/AAAA-MM-DD-10h.md ou -22h.md), já validado.

    Devolve {"titulo", "paragrafos"} ou None se não houver roteiro, ele for inválido ou qualquer coisa falhar:
    nesse caso o agente usa o Gemini como reserva e a publicação segue."""
    try:
        import sys
        sys.path.insert(0, str(ARQUIVO.parent))
        import validar
        horario = {"salvacao": "10h", "emocoes": "22h"}[serie]
        arquivo = ARQUIVO.parent / "roteiros" / f"{_hoje(agora)}-{horario}.md"
        if not arquivo.exists():
            return None
        dados, erros = validar.validar_roteiro(arquivo)
        if erros:
            print(f"::warning::Roteiro do Muse ignorado ({arquivo.name}): {'; '.join(erros)[:300]}", flush=True)
            return None
        return {"titulo": dados["titulo"], "paragrafos": dados["paragrafos"], "arquivo": arquivo.name}
    except Exception:
        return None


def tema_planejado(serie, agora=None):
    """serie: 'salvacao' (vídeo das 10h) ou 'emocoes' (vídeo das 22h). Usa a data de Brasília."""
    try:
        brasilia = timezone(timedelta(hours=-3))
        hoje = _hoje(agora)
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        tema = dados["dias"][hoje][serie]
        return tema.strip() if isinstance(tema, str) and tema.strip() else None
    except Exception:
        return None
