"""Relatório diário do canal: o que foi executado no dia e o que está programado para o dia seguinte.

Grava relatorios/AAAA-MM-DD.md e refaz relatorios/indice.json, que o Escritório Virtual lê (menu Relatórios). Não envia e-mail.
O GitHub costuma atrasar a execução das 23h30 para a manhã seguinte: antes do meio-dia, o relatório cobre o dia anterior inteiro.

Usa o histórico do GitHub (execuções, commits, PRs, Issues) e, se houver credencial do YouTube no ambiente, os
envios das últimas 24 horas. Se o YouTube falhar, o relatório sai mesmo assim e avisa.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
BRASILIA = timezone(timedelta(hours=-3))
REPO = os.getenv("GITHUB_REPOSITORY", "MORPHESCAR/agenttube-autonomo")
TOKEN = os.getenv("GITHUB_TOKEN", "")
ESPERADOS = {"Claude", "github-actions[bot]", "agenttube"}


def api(caminho):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{caminho}",
                                 headers={"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
    return json.load(urllib.request.urlopen(req, timeout=30))


def hora(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRASILIA).strftime("%H:%M")


def hora_dia(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRASILIA).date()


def dia_hora(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRASILIA).strftime("%d/%m %H:%M")


def refazer_indice(pasta):
    itens = []
    for arq in pasta.glob("*.md"):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:-\d{4})?\.md$", arq.name)
        if m:
            g = re.search(r"gerado (?:em (\d{2}/\d{2}) )?às (\d{2}:\d{2})", arq.read_text(encoding="utf-8")[:300])
            itens.append({"data": m.group(1), "arquivo": arq.name, "gerado": " ".join(x for x in g.groups() if x) if g else ""})
    itens.sort(key=lambda i: (i["data"], i["arquivo"].count("-") == 2, i["arquivo"]), reverse=True)
    (pasta / "indice.json").write_text(json.dumps({"versao": 1, "relatorios": itens}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def programado(dia):
    """Títulos dos vídeos de um dia: o pacote em episodios/ vale mais que o calendário; o extra do dia vem primeiro na ordem alfabética."""
    achados = {}
    for arq in sorted((BASE / "episodios").glob(f"{dia.isoformat()}-*/episodio.json")):
        try:
            ep = json.loads(arq.read_text(encoding="utf-8"))
            quando = datetime.fromisoformat(ep["publicar_em"]).astimezone(BRASILIA)
            if quando.date() == dia:
                achados.setdefault(quando.hour, ep["longo"]["titulo"])
        except (KeyError, ValueError, TypeError):
            continue
    try:
        cal = json.loads((BASE / "estrategia" / "calendario.json").read_text(encoding="utf-8"))["dias"].get(dia.isoformat()) or {}
    except (OSError, KeyError, ValueError):
        cal = {}
    try:
        sys.path.insert(0, str(BASE))
        import planejamento
        novo = planejamento.um_longo(dia.isoformat())
        longa = planejamento.serie_do_longo(dia.isoformat()) if novo else "salvacao"
    except Exception:
        novo, longa = False, "salvacao"
    if novo:      # um longo por dia: o episódio do Muse sai às 10h, e às 22h só o Short da outra série
        achados = {10: next(iter(achados.values()))} if achados else {}   # o mesmo que o agente escolhe: o primeiro em ordem alfabética
    for h, campo in ((10, longa), (22, "emocoes" if longa == "salvacao" else "salvacao")):
        if cal.get(campo):
            achados.setdefault(h, cal[campo])
    if novo:
        achados = {h: t + (" (vídeo longo e Short)" if h == 10 else " (só Short)") for h, t in achados.items()}
    return achados


def main():
    agora = datetime.now(BRASILIA)
    hoje = agora.date() - timedelta(days=1 if agora.hour < 12 else 0)   # o dia que o relatório cobre
    seguinte = hoje + timedelta(days=1)
    plano = programado(seguinte)
    inicio = datetime(hoje.year, hoje.month, hoje.day, tzinfo=BRASILIA).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fim = datetime(seguinte.year, seguinte.month, seguinte.day, tzinfo=BRASILIA).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    L = [f"Relatório diário de {hoje.strftime('%d/%m/%Y')} (gerado em {agora.strftime('%d/%m')} às {agora.strftime('%H:%M')} de Brasília).", ""]

    # 1) YouTube
    L.append("### Publicado no canal")
    try:
        sys.path.insert(0, str(BASE))
        import agente_autonomo as a
        yt = a.conectar_youtube()
        lista = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids = [i["contentDetails"]["videoId"] for i in yt.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=12).execute()["items"]]
        vids = yt.videos().list(part="snippet,contentDetails,statistics", id=",".join(ids)).execute()["items"]
        achou = False
        for v in sorted(vids, key=lambda x: x["snippet"]["publishedAt"]):
            if hora_dia(v["snippet"]["publishedAt"]) != hoje:
                continue
            achou = True
            tipo = "Short" if a.eh_short(v["snippet"]["title"], v["contentDetails"].get("duration")) else "Vídeo"
            L.append(f"- {dia_hora(v['snippet']['publishedAt'])} · {tipo}: {v['snippet']['title']} · {v['statistics'].get('viewCount', '0')} visualizações · https://youtu.be/{v['id']}")
        if not achou:
            L.append("- Nenhum envio no dia.")
    except Exception as e:
        L.append(f"- Não consegui consultar o YouTube ({type(e).__name__}).")

    # 2) fluxos do GitHub
    L += ["", "### Fluxos executados"]
    try:
        runs = []
        for pagina in range(1, 5):
            lote = api(f"actions/runs?per_page=100&page={pagina}&created=%3E%3D{inicio[:10]}")["workflow_runs"]
            runs += lote
            if len(lote) < 100:
                break
        runs = [r for r in runs if inicio <= r["created_at"] < fim]
        resumo = {}
        for r in runs:
            if r["conclusion"] in ("success", "failure"):
                resumo.setdefault(r["name"], {"success": 0, "failure": 0})[r["conclusion"]] += 1
        for nome, c in sorted(resumo.items()):
            L.append(f"- {nome}: {c['success']} ok" + (f", {c['failure']} FALHA(S)" if c["failure"] else ""))
        if not resumo:
            L.append("- Nenhum fluxo terminou no dia.")
    except Exception as e:
        L.append(f"- Não consegui ler as execuções ({type(e).__name__}).")

    # 3) mudanças no repositório
    L += ["", "### Mudanças no repositório"]
    try:
        commits = api(f"commits?sha=main&since={inicio}&until={fim}&per_page=100")
        humanos = [c for c in commits if "[skip ci]" not in c["commit"]["message"]]
        for c in humanos[:15]:
            L.append(f"- {hora(c['commit']['author']['date'])} · {c['commit']['author']['name']}: {c['commit']['message'].splitlines()[0][:110]}")
        L.append(f"- (mais {len(commits) - len(humanos)} registros automáticos de rotina)" if len(commits) > len(humanos) else "")
        estranhos = [c for c in commits if c["commit"]["author"]["name"] not in ESPERADOS and not re.search(r"\(#\d+\)$", c["commit"]["message"].splitlines()[0])]
        if estranhos:
            L.append("- ATENÇÃO: commit(s) na main de autor fora do combinado (Claude, robô do GitHub, agenttube): "
                     + ", ".join(f"{c['sha'][:7]} ({c['commit']['author']['name']})" for c in estranhos))
        prs = api("pulls?state=all&sort=updated&direction=desc&per_page=20")
        for p in prs:
            if inicio <= p["updated_at"] < fim or inicio <= (p.get("merged_at") or "") < fim:
                estado = "mesclado" if p.get("merged_at") else p["state"]
                L.append(f"- PR #{p['number']} ({estado}): {p['title'][:90]}")
    except Exception as e:
        L.append(f"- Não consegui ler os commits ({type(e).__name__}).")

    # 4) programado
    L += ["", f"### Programado para {seguinte.strftime('%d/%m')}"]
    L += [f"- {h}h: {titulo}" for h, titulo in sorted(plano.items())] or ["- O dia não está no calendário editorial: o agente usa o rodízio de temas."]

    # 4b) Instagram
    L += ["", "### Instagram (@mentesinspiradoras72026)"]
    try:
        reg = json.loads((BASE / "instagram" / "registro.json").read_text(encoding="utf-8"))
        itens = reg.get("itens", [])
        pub = [i for i in itens if i["estado"] in ("publicado", "enviado", "agendado") and i.get("quando")
               and datetime.fromisoformat(i["quando"]).astimezone(BRASILIA).date() == hoje]
        rotulo = {"publicado": "publicado", "enviado": "enviado pelo Buffer", "agendado": "na fila do Buffer"}
        L += [f"- {datetime.fromisoformat(i['quando']).astimezone(BRASILIA):%H:%M}, {rotulo[i['estado']]}: {i['tipo']} \"{i['titulo'][:70]}\"" for i in pub] or ["- Nada publicado no dia."]
        aguardando = [i for i in itens if i["estado"] == "montado"]
        if aguardando:
            L.append(f"- Montado e aguardando publicação: {len(aguardando)} item(ns) ({', '.join(i['tipo'] for i in aguardando)}).")
        for i in itens:
            if i["estado"] in ("barrado", "falhou", "vencido") and i["data"] == hoje.isoformat():
                L.append(f"- {i['tipo']} {i['estado']}: {i.get('motivo', '')[:140]}")
        if reg.get("bloqueio"):
            L.append(f"- BLOQUEIO: {reg['bloqueio']}")
        desde = reg.get("token", {}).get("desde")
        if desde and reg.get("token", {}).get("tipo") != "buffer" and (hoje - datetime.fromisoformat(desde).date()).days >= 50:
            L.append("- Atenção: o token do Instagram dura 60 dias e está perto de vencer; gere outro e cadastre no mesmo segredo.")
        if plano.get(22):
            L.append(f"- Programado para {seguinte.strftime('%d/%m')}: Reel das 22h ({plano[22]}).")
    except FileNotFoundError:
        L.append("- Ainda sem registro: o fluxo do Instagram ainda não rodou.")
    except Exception as e:
        L.append(f"- Não consegui ler o registro do Instagram ({type(e).__name__}).")

    # 5) pendências
    L += ["", "### Agentes de apoio"]
    try:
        runs_a = api("actions/runs?per_page=100")["workflow_runs"]
        for nome, funcao in (("Plantão técnico", "procura falhas, inclusive em execução verde, e refaz o que é seguro"),
                             ("Vigia de publicação", "confere se o vídeo das 10h e das 22h foi disparado"),
                             ("Auditor do repositório", "confere logo, tela final, trava e calendário"),
                             ("Guardião", "vigia estranhos, cópias e chaves expostas; só avisa quando acha algo"),
                             ("Diretor de Alcance", "lê o alcance e ajusta o rodízio de temas")):
            do = [x for x in runs_a if x["name"].startswith(nome)]
            L.append(f"- {nome} ({funcao}): " + (f"última execução {dia_hora(do[0]['created_at'])}, {do[0]['conclusion'] or do[0]['status']}." if do else "ainda sem execução."))
        L.append("- Revisor editorial (regras de saúde, denominação, pedido de dinheiro): roda antes de montar cada item do Instagram; "
                 "itens barrados aparecem na seção do Instagram.")
    except Exception as e:
        L.append(f"- Não consegui listar os agentes ({str(e)[:80]}).")

    L += ["", "### Mesa Muse–Claude"]
    try:
        achadas = [i for i in api("issues?state=open&per_page=50") if i["title"].startswith("Mesa Muse")
                   and "pull_request" not in i]
        if not achadas:
            L.append("- A Issue da Mesa ainda não existe.")
        else:
            mesa = achadas[0]
            cs = api(f"issues/{mesa['number']}/comments?per_page=100")
            hoje_cs = [c for c in cs if hora_dia(c["created_at"]) == hoje]
            ultimo = cs[-1]["body"].strip().splitlines()[-1] if cs else ""
            pendente = bool(cs) and "— Claude" not in ultimo
            L.append(f"- Issue #{mesa['number']}: {len(cs)} comentário(s) no total, {len(hoje_cs)} no dia.")
            L.append("- Resposta pendente do Claude: " + ("sim, a última mensagem é do Muse." if pendente else "não."))
    except Exception as e:
        L.append(f"- Não consegui ler a Mesa ({str(e)[:80]}).")

    L += ["", "### O que precisa de você"]
    try:
        pend = []
        for i in api("issues?state=open&per_page=30"):
            if "pull_request" not in i and ("falhou" in i["title"] or "Trava contra duplicação" in i["title"]
                                              or i["title"].startswith("Guardião")):
                pend.append(f"- Issue #{i['number']}: {i['title']}")
            if i["title"] == "Plantão técnico":
                import plantao
                pend += [f"- {v['t']}: {v['d'].strip()}" for v in plantao.ler_estado(i["body"]).get("abertos", {}).values() if "Kleber" in v["q"]]
        espera = [p for p in api("pulls?state=open&per_page=30") if any(l["name"] == "revisar-claude" for l in p["labels"])]
        try:
            if json.loads((BASE / "instagram" / "registro.json").read_text(encoding="utf-8")).get("bloqueio", "").startswith("Falta cadastrar"):
                pend.append("- Instagram: falta o passo único do token. O passo a passo está em instagram/PASSO_UNICO.md.")
        except Exception:
            pass
        L += pend or ["- Nada. Direção, gasto, credencial nova e ação irreversível seguem sendo decisões suas; nenhuma apareceu."]
        L += [f"- (aguardando revisão do Claude, não sua) PR #{p['number']}: {p['title'][:80]}" for p in espera]
    except Exception as e:
        L.append(f"- Não consegui ler as pendências ({type(e).__name__}).")
    texto = "\n".join(x for x in L if x is not None) + "\n"
    pasta = BASE / "relatorios"
    pasta.mkdir(exist_ok=True)
    (pasta / f"{hoje.isoformat()}.md").write_text(texto, encoding="utf-8")
    refazer_indice(pasta)
    print(texto)


if __name__ == "__main__":
    main()
