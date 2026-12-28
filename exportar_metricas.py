"""Exporta as métricas do canal para metricas/metricas.json (só leitura: não publica nem altera o canal).

Alimenta o painel de métricas do Visualizador de Agentes. Sem segredo no arquivo: só números públicos do
canal e do Analytics. Rodada diária (ver .github/workflows/exportar_metricas.yml).

Formato (versao 1):
  gerado_em, canal{inscritos, visualizacoes_total, videos_total},
  diario[{data, views, minutos, inscritos_ganhos, inscritos_perdidos}]  (últimos 28 dias),
  envios[{id, titulo, tipo, publicado, views, minutos, retencao_media_pct, inscritos_ganhos,
          ctr_miniatura_pct, retencao_30s_pct}]
ctr_miniatura_pct e retencao_30s_pct ficam null quando a API não entrega; "disponibilidade" diz o motivo.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import medir

SAIDA = Path(__file__).parent / "metricas" / "metricas.json"
BASE_METRICAS = "views,estimatedMinutesWatched,averageViewPercentage,subscribersGained"


def consultar(analytics, **kw):
    r = analytics.reports().query(ids="channel==MINE", **kw).execute()
    nomes = [c["name"] for c in r.get("columnHeaders", [])]
    return [dict(zip(nomes, l)) for l in (r.get("rows") or [])]


def retencao_30s(analytics, video_id, inicio, fim, duracao_s):
    """% da audiência ainda assistindo aos 30s, pela curva de retenção (null se curta demais)."""
    if not duracao_s or duracao_s <= 30:
        return None
    linhas = consultar(analytics, startDate=inicio, endDate=fim, metrics="audienceWatchRatio",
                       dimensions="elapsedVideoTimeRatio", filters=f"video=={video_id}")
    if not linhas:
        return None
    alvo = 30 / duracao_s
    melhor = min(linhas, key=lambda l: abs(l["elapsedVideoTimeRatio"] - alvo))
    return round(melhor["audienceWatchRatio"] * 100, 1)


def duracao_segundos(iso):
    import re
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return None
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def main():
    import agente_autonomo as agente
    from googleapiclient.discovery import build

    youtube = agente.conectar_youtube()
    analytics = build("youtubeAnalytics", "v2", credentials=youtube._http.credentials)
    canal = youtube.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
    inscritos, videos = medir.listar_envios(youtube)
    agora = datetime.now(timezone.utc)
    hoje = agora.astimezone(medir.BRASILIA).date()
    disp = {"ctr_miniatura": "ok", "retencao_30s": "ok"}

    diario = consultar(analytics, startDate=(hoje - timedelta(days=28)).isoformat(), endDate=hoje.isoformat(),
                       metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost", dimensions="day",
                       sort="day")
    diario = [{"data": d["day"], "views": int(d["views"]), "minutos": round(d["estimatedMinutesWatched"]),
               "inscritos_ganhos": int(d["subscribersGained"]), "inscritos_perdidos": int(d["subscribersLost"])}
              for d in diario]

    detalhes = {}
    for i in range(0, len(videos), 50):
        ids = ",".join(v["id"] for v in videos[i:i + 50])
        for v in youtube.videos().list(part="contentDetails", id=ids).execute()["items"]:
            detalhes[v["id"]] = duracao_segundos(v["contentDetails"].get("duration"))

    envios = []
    for v in videos:
        publicado = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        inicio, fim = publicado.date().isoformat(), hoje.isoformat()
        titulo = v["snippet"]["title"]
        linha = {"id": v["id"], "titulo": titulo, "tipo": "short" if "#Shorts" in titulo else "video",
                 "publicado": publicado.isoformat(), "views": 0, "minutos": 0, "retencao_media_pct": None,
                 "inscritos_ganhos": 0, "ctr_miniatura_pct": None, "retencao_30s_pct": None}
        try:
            r = consultar(analytics, startDate=inicio, endDate=fim, metrics=BASE_METRICAS,
                          filters=f"video=={v['id']}")
            if r:
                linha.update(views=int(r[0]["views"]), minutos=round(r[0]["estimatedMinutesWatched"]),
                             inscritos_ganhos=int(r[0]["subscribersGained"]),
                             retencao_media_pct=round(r[0]["averageViewPercentage"], 1))
        except Exception as e:
            print(f"Sem números de {v['id']} ({type(e).__name__})")
        if disp["ctr_miniatura"] == "ok":
            try:
                r = consultar(analytics, startDate=inicio, endDate=fim, metrics="videoThumbnailImpressionsClickRate",
                              filters=f"video=={v['id']}")
                if r:
                    linha["ctr_miniatura_pct"] = round(r[0]["videoThumbnailImpressionsClickRate"] * 100, 2)
            except Exception as e:
                disp["ctr_miniatura"] = f"indisponível com a credencial atual ({type(e).__name__})"
        if disp["retencao_30s"] == "ok":
            try:
                linha["retencao_30s_pct"] = retencao_30s(analytics, v["id"], inicio, fim, detalhes.get(v["id"]))
            except Exception as e:
                disp["retencao_30s"] = f"indisponível com a credencial atual ({type(e).__name__})"
        envios.append(linha)

    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps({
        "versao": 1, "gerado_em": agora.isoformat(),
        "canal": {"inscritos": inscritos, "visualizacoes_total": int(canal.get("viewCount", 0)),
                  "videos_total": int(canal.get("videoCount", 0))},
        "diario": diario, "envios": envios, "disponibilidade": disp,
        "observacao": "Analytics demora 2 a 3 dias para fechar os números recentes. Reel (Buffer): ainda não exportado."},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Salvo em {SAIDA.relative_to(SAIDA.parent.parent)}: {len(envios)} envios, {len(diario)} dias. {disp}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Falhou: {type(e).__name__}: {str(e)[:300]}")
        sys.exit(1)
