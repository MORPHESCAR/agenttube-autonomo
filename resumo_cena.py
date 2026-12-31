"""Resumo público do Cena & Level para o Escritório Virtual (só leitura: não publica nem altera canal nenhum).

Lê apenas o que qualquer pessoa vê no YouTube: inscritos, visualizações, títulos e curtidas dos vídeos já no ar.
Grava relatorios/cena/numeros.json, o relatório do dia e o índice. Vídeo programado, roteiro e estratégia não aparecem aqui.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import youtube_leitura

CANAL = "UCFPKlqmYy9Al7j0Sbe53x8Q"
PASTA = Path(__file__).parent / "relatorios" / "cena"
BRASILIA = timezone(timedelta(hours=-3))


def mil(n):
    return f"{int(n):,}".replace(",", ".")


def local(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRASILIA)


def ler(yt):
    c = yt("channels", part="snippet,statistics", id=CANAL)["items"][0]
    try:
        itens = yt("playlistItems", part="contentDetails", playlistId="UU" + CANAL[2:], maxResults=50).get("items", [])
    except youtube_leitura.NaoAchou:  # canal ainda sem vídeo público: a lista não existe
        itens = []
    ids = [i["contentDetails"]["videoId"] for i in itens]
    vs = yt("videos", part="snippet,statistics,status", id=",".join(ids)).get("items", []) if ids else []
    vs = [v for v in vs if v["status"]["privacyStatus"] == "public"]
    videos = [{"id": v["id"], "titulo": v["snippet"]["title"], "tipo": "game" if v["snippet"].get("categoryId") == "20" else "filme",
               "data": local(v["snippet"]["publishedAt"]).date().isoformat(), "publicado": v["snippet"]["publishedAt"],
               "views": int(v["statistics"].get("viewCount", 0)), "curtidas": int(v["statistics"].get("likeCount", 0))} for v in vs]
    e = c["statistics"]
    return {"versao": 1, "canal": c["snippet"]["title"], "inscritos": int(e.get("subscriberCount", 0)), "views": int(e.get("viewCount", 0)),
            "videos": sorted(videos, key=lambda v: v["publicado"], reverse=True)}


def relatorio(d, dia):
    hoje = [v for v in d["videos"] if v["data"] == dia]
    t = [f"Relatório diário de {dia[8:10]}/{dia[5:7]}/{dia[:4]}", "", "## O que saiu hoje"]
    t += [f"- {v['tipo'].capitalize()}: {v['titulo']}. {mil(v['views'])} visualizações e {mil(v['curtidas'])} curtidas até agora. https://www.youtube.com/watch?v={v['id']}" for v in hoje] or ["- Nenhum vídeo público no YouTube até a hora deste relatório."]
    t += ["", "## Canal", f"- Inscritos: {mil(d['inscritos'])}", f"- Visualizações somadas: {mil(d['views'])}", f"- Vídeos no ar: {len(d['videos'])}"]
    outros = sorted((v for v in d["videos"] if v["data"] != dia), key=lambda v: -v["views"])[:5]
    if outros:
        t += ["", "## Os mais vistos dos outros dias"] + [f"- {v['titulo']}: {mil(v['views'])} visualizações. https://www.youtube.com/watch?v={v['id']}" for v in outros]
    return "\n".join(t) + "\n"


def gravar(d, agora, pasta=PASTA):
    pasta.mkdir(parents=True, exist_ok=True)
    d = {**d, "em": agora.isoformat(timespec="minutes")}
    (pasta / "numeros.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # o agendador atrasa às vezes: rodada de madrugada ainda fecha o dia anterior
    dia, arq = (agora - timedelta(hours=6)).date().isoformat(), pasta / "indice.json"
    ind = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {"versao": 1, "relatorios": []}
    if agora.hour >= 19 or agora.hour < 6:  # o relatório do dia só nasce depois do horário do vídeo
        (pasta / f"{dia}.md").write_text(relatorio(d, dia), encoding="utf-8")
        ind["relatorios"] = [{"data": dia, "arquivo": f"{dia}.md", "gerado": f"{agora:%H:%M}"}] + [r for r in ind["relatorios"] if r["data"] != dia]
    ind["relatorios"] = [r for r in ind["relatorios"] if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", r["arquivo"])]
    arq.write_text(json.dumps(ind, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def faltou(d, agora):
    """Frase do aviso quando o vídeo das 19h não aparece. Só fato público: a Issue e o registro são abertos."""
    dia = (agora - timedelta(hours=6)).date()
    if not (agora.hour * 60 + agora.minute >= 19 * 60 + 40 or agora.hour < 6) or dia.isoformat() < "2026-12-31":
        return ""
    return "" if any(v["data"] == dia.isoformat() for v in d["videos"]) else f"O vídeo de {dia:%d/%m} do Cena & Level não apareceu no YouTube"


if __name__ == "__main__":
    dados, agora = ler(youtube_leitura.conectar()), datetime.now(BRASILIA)
    gravar(dados, agora)
    aviso = faltou(dados, agora)
    if aviso:
        (Path(__file__).parent / "aviso_cena.txt").write_text(aviso, encoding="utf-8")
        print("::warning title=Cena & Level::" + aviso)
    print(f"{dados['canal']}: {dados['inscritos']} inscritos, {dados['views']} visualizações, {len(dados['videos'])} vídeos públicos")
