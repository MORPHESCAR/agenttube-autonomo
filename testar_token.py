"""Confere um token do YouTube sem expor nada: mostra só escopos, nome do canal e números agregados."""
import json, os, datetime as dt
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

dados = json.loads(os.environ["TOKEN_TESTE"])
print("escopos do token:", dados.get("scopes"))
cred = Credentials.from_authorized_user_info(dados)
cred.refresh(Request())

yt = build("youtube", "v3", credentials=cred)
canal = yt.channels().list(part="snippet,statistics", mine=True).execute()["items"][0]
print("canal:", canal["snippet"]["title"], "| inscritos:", canal["statistics"].get("subscriberCount"),
      "| videos:", canal["statistics"].get("videoCount"), "| views:", canal["statistics"].get("viewCount"))

hoje = dt.date.today()
ini = (hoje - dt.timedelta(days=28)).isoformat()
try:
    an = build("youtubeAnalytics", "v2", credentials=cred)
    r = an.reports().query(ids="channel==MINE", startDate=ini, endDate=hoje.isoformat(),
                           metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained").execute()
    print("ANALYTICS OK (28 dias):", dict(zip([c["name"] for c in r["columnHeaders"]], r["rows"][0] if r.get("rows") else [])))
except Exception as e:
    print("ANALYTICS FALHOU:", str(e)[:300])
