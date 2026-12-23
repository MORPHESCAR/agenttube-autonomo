"""Lê o calendário editorial (estrategia/calendario.json) e devolve o tema planejado para hoje.

Qualquer problema (arquivo ausente, JSON quebrado, dia sem tema) devolve None e o agente segue com o
rodízio de temas de sempre. Este módulo nunca interrompe a publicação.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent / "estrategia" / "calendario.json"


def tema_planejado(serie, agora=None):
    """serie: 'salvacao' (vídeo das 10h) ou 'emocoes' (vídeo das 22h). Usa a data de Brasília."""
    try:
        brasilia = timezone(timedelta(hours=-3))
        hoje = (agora or datetime.now(brasilia)).astimezone(brasilia).date().isoformat()
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        tema = dados["dias"][hoje][serie]
        return tema.strip() if isinstance(tema, str) and tema.strip() else None
    except Exception:
        return None
