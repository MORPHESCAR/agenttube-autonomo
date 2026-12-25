"""Uso único (25/12/2026): tira o rótulo "Piloto de Natal:" dos vídeos já publicados e refaz a miniatura deles."""
import agente_autonomo as a
import miniatura
import titulos

FRASES = {"Deus entrou": "Deus entrou na sua casa bagunçada", "O presente": "Presente que o dinheiro não compra"}
yt = a.conectar_youtube()
lista = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids = [i["contentDetails"]["videoId"] for i in yt.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=50).execute()["items"]]
a.SAIDA.mkdir(exist_ok=True)
for v in yt.videos().list(part="snippet", id=",".join(ids)).execute()["items"]:
    s = v["snippet"]
    if "piloto de natal:" not in (s["title"] + s["description"]).lower():
        if titulos.VETADA.search(s["title"]):
            print(f"::notice title=Outro título com a palavra::{v['id']} {s['title']}")
        continue
    novo = {"title": titulos.limpar_titulo(s["title"])[:100], "description": titulos.limpar_texto(s["description"]), "categoryId": s["categoryId"]}
    for k in ("tags", "defaultLanguage", "defaultAudioLanguage"):
        if s.get(k):
            novo[k] = s[k]
    yt.videos().update(part="snippet", body={"id": v["id"], "snippet": novo}).execute()
    mini = "não se aplica"
    if "#shorts" not in s["title"].lower():
        frase = next((f for t, f in FRASES.items() if novo["title"].startswith(t)), None)
        arquivo = a.SAIDA / f"miniatura_{v['id']}.jpg"
        ok = frase and miniatura.criar_miniatura(frase, arquivo, a.BUSCAS_MUSE[:3], a.os.getenv("PIXABAY_API_KEY"))
        mini = "refeita" if ok and miniatura.enviar_miniatura(yt, f"https://youtu.be/{v['id']}", arquivo) else "FALHOU"
    lido = yt.videos().list(part="snippet", id=v["id"]).execute()["items"][0]["snippet"]
    print(f"::notice title=Corrigido::{v['id']} | {lido['title']} | palavra ainda aparece: {bool(titulos.VETADA.search(lido['title'] + lido['description']))} | miniatura: {mini}")
