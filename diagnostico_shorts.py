"""Só leitura: por que os Shorts pararam de ser distribuídos desde 21/12? Não publica, não altera, não grava no repositório."""
from datetime import date, datetime, timedelta, timezone
import medir
from exportar_metricas import consultar


def tenta(nome, f):
    try:
        return f()
    except Exception as e:
        print(f"[{nome}] indisponível: {type(e).__name__} {str(e)[:160]}")
        return []


def main():
    import agente_autonomo as agente
    from googleapiclient.discovery import build
    yt = agente.conectar_youtube()
    an = build("youtubeAnalytics", "v2", credentials=yt._http.credentials)
    c = yt.channels().list(part="status,statistics", mine=True).execute()["items"][0]
    print("CANAL", {k: c["status"].get(k) for k in ("privacyStatus", "isLinked", "longUploadsStatus", "madeForKids", "selfDeclaredMadeForKids")}, c["statistics"])
    _, vs = medir.listar_envios(yt)
    corte = datetime(2026, 12, 12, tzinfo=timezone.utc)
    ids = [v["id"] for v in vs if datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")) >= corte]
    print("VIDEOS (data | tipo | vis. agora | dur | situação | recusa | restrição | tamanho | processamento | título)")
    for i in range(0, len(ids), 50):
        for v in tenta("videos", lambda: yt.videos().list(part="snippet,status,contentDetails,statistics,fileDetails,processingDetails", id=",".join(ids[i:i+50])).execute()["items"]):
            s, d, f = v["status"], v["contentDetails"], (v.get("fileDetails", {}).get("videoStreams") or [{}])[0]
            t = v["snippet"]["title"]
            print(v["snippet"]["publishedAt"][:16], "S" if "#Shorts" in t else "L", v["statistics"].get("viewCount"), d.get("duration"),
                  s.get("privacyStatus"), s.get("uploadStatus"), s.get("rejectionReason"), s.get("failureReason"), "kids" if s.get("madeForKids") else "-", "IA" if s.get("containsSyntheticMedia") else "-",
                  d.get("regionRestriction"), d.get("contentRating"), d.get("licensedContent"), f.get("widthPixels"), f.get("heightPixels"),
                  v.get("processingDetails", {}).get("processingStatus"), t[:45], sep=" | ")
    hoje = date.today()
    for nome, a, b in (("01 a 20/12", "2026-12-01", "2026-12-20"), ("21 a 30/12", "2026-12-21", hoje.isoformat())):
        print("==", nome)
        print(" tipo de conteúdo", tenta("tipo", lambda: consultar(an, startDate=a, endDate=b, metrics="views,averageViewPercentage", dimensions="creatorContentType")))
        for l in tenta("origem", lambda: consultar(an, startDate=a, endDate=b, metrics="views,estimatedMinutesWatched", dimensions="insightTrafficSourceType", sort="-views")):
            print("  origem", l)
        for l in tenta("origem por tipo", lambda: consultar(an, startDate=a, endDate=b, metrics="views", dimensions="insightTrafficSourceType", filters="creatorContentType==SHORTS", sort="-views")):
            print("  só Shorts, origem", l)
        for l in tenta("engajadas", lambda: consultar(an, startDate=a, endDate=b, metrics="views,engagedViews", dimensions="creatorContentType")):
            print("  engajadas", l)
        print(" países", tenta("países", lambda: consultar(an, startDate=a, endDate=b, metrics="views", dimensions="country", sort="-views", maxResults=6)))
        print(" inscritos", tenta("insc", lambda: consultar(an, startDate=a, endDate=b, metrics="views", dimensions="subscribedStatus")))
    print("== Shorts por dia (feed)")
    for l in tenta("dia", lambda: consultar(an, startDate="2026-11-25", endDate=hoje.isoformat(), metrics="views", dimensions="day,creatorContentType", sort="day")):
        print(" ", l)


main()
