"""Mede o antes e o depois do experimento de uma semana. Não publica nem altera nada no canal.

Mudanças que entram juntas em 20-21/12/2026: imagens de transição mais naturais, rodízio de temas com
reforço dos que mais renderam e os ajustes de alcance (comentário fixado, mais Shorts, playlists).
Por isso a medição avalia o pacote, não cada mudança sozinha.

Para comparar vídeos de idades diferentes em condições iguais, vale só o que aconteceu nos 4 primeiros
dias de cada envio (o dia da publicação e os 3 seguintes): visualizações, retenção e inscritos ganhos.
  antes:      publicados de 13/12 a 19/12
  transição:  20/12 (dia em que as mudanças entram; fica de fora)
  depois:     publicados de 21/12 a 27/12
Só entram envios com pelo menos 6 dias de vida, porque o Analytics demora 2 a 3 dias para fechar os números.
A leitura completa fica pronta em 02/01/2027, quando o último vídeo da semana de teste completa 6 dias.

Salva experimento/medicao_AAAA-MM-DD.json e mostra o resumo no log.
"""
import json
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
PASTA = BASE / "experimento"
BRASILIA = timezone(timedelta(hours=-3))

ANTES = (date(2026, 12, 13), date(2026, 12, 19))
TRANSICAO = date(2026, 12, 20)
DEPOIS = (date(2026, 12, 21), date(2026, 12, 27))
JANELA_DIAS = 4
ESPERA_DIAS = 6


def grupo_de(dia):
    if ANTES[0] <= dia <= ANTES[1]:
        return "antes"
    if dia == TRANSICAO:
        return "transicao"
    if DEPOIS[0] <= dia <= DEPOIS[1]:
        return "depois"
    return None


def listar_envios(youtube):
    """Devolve (inscritos do canal, lista de vídeos e Shorts com título e data de publicação)."""
    canal = youtube.channels().list(part="contentDetails,statistics", mine=True).execute()["items"][0]
    lista = canal["contentDetails"]["relatedPlaylists"]["uploads"]
    inscritos = int(canal.get("statistics", {}).get("subscriberCount", 0))
    ids, pagina = [], None
    for _ in range(4):  # até 200 envios
        itens = youtube.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=50,
                                             pageToken=pagina).execute()
        ids += [i["contentDetails"]["videoId"] for i in itens["items"]]
        pagina = itens.get("nextPageToken")
        if not pagina:
            break
    videos = []
    for i in range(0, len(ids), 50):
        videos += youtube.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()["items"]
    return inscritos, videos


def primeiros_dias(analytics, video_id, publicado):
    """Números do envio nos primeiros dias, pelo YouTube Analytics."""
    inicio = publicado.date()
    fim = inicio + timedelta(days=JANELA_DIAS - 1)
    r = analytics.reports().query(
        ids="channel==MINE", startDate=inicio.isoformat(), endDate=fim.isoformat(),
        metrics="views,estimatedMinutesWatched,averageViewPercentage,subscribersGained",
        filters=f"video=={video_id}").execute()
    linhas = r.get("rows") or []
    if not linhas:
        return {"views": 0, "estimatedMinutesWatched": 0, "averageViewPercentage": None, "subscribersGained": 0}
    nomes = [c["name"] for c in r["columnHeaders"]]
    return dict(zip(nomes, linhas[0]))


def resumir(linhas):
    """Médias de um grupo de envios. Devolve None se o grupo estiver vazio."""
    if not linhas:
        return None
    views = [l["views_4d"] for l in linhas]
    retencao = [l["retencao_pct"] for l in linhas if l.get("retencao_pct") is not None and l["views_4d"] >= 10]
    inscritos = sum(l["inscritos_4d"] for l in linhas)
    return {"envios": len(linhas), "views_media": round(sum(views) / len(views), 1),
            "views_mediana": statistics.median(views),
            "retencao_media_pct": round(sum(retencao) / len(retencao), 1) if retencao else None,
            "inscritos_ganhos": inscritos, "inscritos_por_envio": round(inscritos / len(linhas), 2)}


def montar_resumo(linhas):
    resumo = {}
    for tipo in ("video", "short"):
        resumo[tipo] = {g: resumir([l for l in linhas if l["tipo"] == tipo and l["grupo"] == g])
                        for g in ("antes", "depois")}
    return resumo


def variacao(antes, depois):
    if antes in (None, 0) or depois is None:
        return "sem base de comparação"
    return f"{(depois - antes) / antes * 100:+.0f}%"


def imprimir(resumo, inscritos, aguardando):
    print(f"Inscritos do canal agora: {inscritos}")
    for tipo, rotulo in (("video", "VÍDEOS COMPLETOS"), ("short", "SHORTS")):
        a, d = resumo[tipo]["antes"], resumo[tipo]["depois"]
        print(f"\n{rotulo}")
        for nome, g in (("antes ", a), ("depois", d)):
            if g is None:
                print(f"  {nome}: sem envios medidos ainda")
            else:
                print(f"  {nome}: {g['envios']} envios | views (4 dias) média {g['views_media']}, mediana "
                      f"{g['views_mediana']} | retenção {g['retencao_media_pct']}% | "
                      f"{g['inscritos_ganhos']} inscritos ({g['inscritos_por_envio']} por envio)")
        if a and d:
            print(f"  variação das views médias: {variacao(a['views_media'], d['views_media'])} | "
                  f"inscritos por envio: {variacao(a['inscritos_por_envio'], d['inscritos_por_envio'])}")
    pendentes = {g: n for g, n in aguardando.items() if n}
    if pendentes:
        print(f"\nAinda sem 6 dias de vida (não entraram): {pendentes}. Rode de novo mais tarde.")
    print("\nLembrete: as mudanças entram juntas, então isto mede o pacote. Poucos envios por grupo "
          "dão resultado instável; a oscilação de um vídeo só já mexe na média.")


def main():
    import agente_autonomo as agente
    from googleapiclient.discovery import build

    youtube = agente.conectar_youtube()
    analytics = build("youtubeAnalytics", "v2", credentials=youtube._http.credentials)
    inscritos, videos = listar_envios(youtube)
    agora = datetime.now(timezone.utc)
    linhas, aguardando = [], {"antes": 0, "depois": 0}
    for v in videos:
        publicado = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        grupo = grupo_de(publicado.astimezone(BRASILIA).date())
        if grupo is None:
            continue
        if (agora - publicado).total_seconds() / 86400 < ESPERA_DIAS:
            if grupo in aguardando:
                aguardando[grupo] += 1
            continue
        try:
            d = primeiros_dias(analytics, v["id"], publicado)
        except Exception as e:
            print(f"Sem números de {v['id']} ({type(e).__name__}: {str(e)[:100]})")
            continue
        titulo = v["snippet"]["title"]
        retencao = d.get("averageViewPercentage")
        linhas.append({"id": v["id"], "titulo": titulo, "tipo": "short" if "#Shorts" in titulo else "video",
                       "publicado": publicado.isoformat(), "grupo": grupo, "views_4d": int(d.get("views", 0)),
                       "minutos_4d": round(d.get("estimatedMinutesWatched", 0)),
                       "retencao_pct": round(retencao, 1) if retencao is not None else None,
                       "inscritos_4d": int(d.get("subscribersGained", 0))})
    resumo = montar_resumo(linhas)
    imprimir(resumo, inscritos, aguardando)
    PASTA.mkdir(exist_ok=True)
    saida = PASTA / f"medicao_{agora.astimezone(BRASILIA):%Y-%m-%d}.json"
    saida.write_text(json.dumps({"gerado_em": agora.isoformat(), "inscritos_do_canal": inscritos,
                                 "resumo": resumo, "ainda_sem_6_dias": aguardando, "envios": linhas},
                                ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSalvo em experimento/{saida.name}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Falhou: {type(e).__name__}: {str(e)[:300]}")
        sys.exit(1)
