"""Lê o calendário editorial (estrategia/calendario.json) e devolve o tema planejado para hoje.

Qualquer problema (arquivo ausente, JSON quebrado, dia sem tema) devolve None e o agente segue com o
rodízio de temas de sempre. Este módulo nunca interrompe a publicação.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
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


# --------------------------------------------------------------------------
# Um vídeo longo por dia (decisão do proprietário, 29/12/2026)
# --------------------------------------------------------------------------
# Em 30/12 ele antecipou o começo de 04/01 para 01/01/2027 e pediu foco nos Shorts, que passam a ter de 10 a 20 segundos.
# 10h: vídeo longo + Short dele. 22h: só um Short, com a outra série do dia (é ele que vira o Reel).
# Para voltar a dois longos por dia, basta tirar UM_LONGO_POR_DIA do video_diario.yml.
INICIO_UM_LONGO = "2027-01-01"
OUTRA_SERIE = {"salvacao": "emocoes", "emocoes": "salvacao"}


def um_longo(dia=None):
    """A regra vale nesta data? (dia no formato AAAA-MM-DD, de Brasília)"""
    return (dia or _hoje()) >= INICIO_UM_LONGO


def serie_do_longo(dia=None):
    """Série do vídeo longo do dia: a do episódio do Muse, se houver; senão alterna, começando por Salvação em 01/01/2027."""
    return _serie_do_longo(dia or _hoje())


@lru_cache(maxsize=None)
def _serie_do_longo(dia):      # a resposta não muda no meio de uma rodada, e o pacote só é conferido uma vez
    try:
        import episodio
        ep = episodio.do_turno(None, dia)
        if ep:
            return ep["serie"]
    except Exception:
        pass
    dias = datetime.fromisoformat(dia).toordinal() - datetime.fromisoformat(INICIO_UM_LONGO).toordinal()
    return "salvacao" if dias % 2 == 0 else "emocoes"


def serie_da_rodada(manha, dia=None):
    longa = serie_do_longo(dia)
    return longa if manha else OUTRA_SERIE[longa]
