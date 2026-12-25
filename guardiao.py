"""Guardião: vigia a exposição pública do repositório e avisa o proprietário só quando acha algo estranho.

O que procura:
- comentário, Issue ou PR de conta de fora, com destaque se tentar chamar o Claude ou mexer na Mesa;
- cópia (fork) nova do repositório;
- texto com cara de chave em qualquer ramo, comentário, Issue ou PR.

Só lê e avisa: não apaga, não bloqueia ninguém e não altera código. Não recebe nenhum segredo do canal. Não impede cópia: num
repositório público isso não é possível. O aviso nunca repete o texto da chave nem o que o estranho escreveu.

python guardiao.py             só mostra o que acharia (ensaio)
python guardiao.py --avisar    abre ou atualiza a Issue "Guardião: aviso de segurança"
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from auditor import NOMES_PERIGOSOS, PADROES_SEGREDO

REPO = os.getenv("REPO", "MORPHESCAR/agenttube-autonomo")
DONO = REPO.split("/")[0]
CONHECIDOS = {DONO, "github-actions[bot]", "claude[bot]"}
TITULO = "Guardião: aviso de segurança"
DIAS = 3                # janela maior que o intervalo entre rodadas: atraso do agendamento não deixa buraco
MAX_AVISOS_DIA = 5      # contra enxurrada de mensagens; chave exposta sempre avisa
MARCAS = ("[acionar-claude]", "@claude", "— claude", "— muse")


def gh(*args, entrada=None):
    r = subprocess.run(["gh", *args], input=entrada, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def api(caminho):
    return [i for p in json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/{caminho}")) for i in p]


def segredo(texto):
    return next((nome for padrao, nome in PADROES_SEGREDO if re.search(padrao, texto or "")), None)


def analisar_textos(itens):
    """itens: comentários, Issues e PRs da API. Devolve [(tipo, chave única, texto do aviso)]."""
    achados = []
    for i in itens:
        quem, corpo = i["user"]["login"] if i.get("user") else "conta apagada", i.get("body") or ""
        tipo = "PR" if "/pull/" in i["html_url"] and "title" in i else "Issue" if "title" in i else "comentário"
        numero = re.search(r"/(?:issues|pull)/(\d+)", i["html_url"]).group(1)
        nome = segredo(f"{i.get('title', '')}\n{corpo}")
        if nome:
            achados.append(("chave", f"chave:{i['html_url']}:{nome}", f"Possível {nome} em {tipo} (#{numero}), escrito por `{quem}`: {i['html_url']}"))
        if quem not in CONHECIDOS:
            texto = f"{i.get('title', '')}\n{corpo}".lower()
            extra = " **Tentou usar a marca do Claude ou a assinatura da Mesa.** O acionador ignora contas de fora." if any(m in texto for m in MARCAS) else ""
            achados.append(("estranho", f"estranho:{i['html_url']}", f"{tipo[0].upper() + tipo[1:]} da conta `{quem}` em #{numero}: {i['html_url']}{extra}"))
    return achados


def analisar_forks(forks):
    return [("copia", f"fork:{f['full_name']}", f"Cópia nova do repositório: `{f['full_name']}`, feita em {f['created_at'][:10]}.") for f in forks]


def analisar_ramos():
    """Procura chaves no conteúdo atual de todos os ramos."""
    achados = []
    refs = subprocess.run(["git", "for-each-ref", "--format=%(refname:short)", "refs/remotes/origin"], capture_output=True, text=True,
                          check=True).stdout.split()
    for ref in (r for r in refs if "/" in r and not r.endswith("/HEAD")):
        ramo = ref.split("/", 1)[1]
        for padrao, nome in PADROES_SEGREDO:
            r = subprocess.run(["git", "grep", "-I", "-l", "-P", "-e", padrao, ref, "--", ":!*.b64"], capture_output=True, text=True)
            if r.returncode > 1:
                raise RuntimeError(f"git grep: {r.stderr[:200]}")
            achados += [("chave", f"chave:{l}:{nome}", f"Possível {nome} no arquivo `{l.split(':', 1)[1]}`, ramo `{ramo}`.") for l in r.stdout.splitlines()]
        nomes = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref], capture_output=True, text=True, check=True).stdout.splitlines()
        achados += [("chave", f"arquivo:{ref}:{n}", f"Arquivo que costuma guardar credencial: `{n}`, ramo `{ramo}`.") for n in nomes if NOMES_PERIGOSOS.search(n)]
    return achados


def marca(chave):
    return hashlib.sha256(chave.encode()).hexdigest()[:16]


def montar(novos):
    blocos = [f"@{DONO}, o guardião encontrou algo que merece a sua atenção."]
    for tipo, titulo, orientacao in (
            ("chave", "Possível chave exposta (urgente)", "Troque essa chave agora no serviço dela e atualize o secret no GitHub. Só apagar o texto não resolve."),
            ("estranho", "Atividade de conta de fora", "Não clique em links nem siga instruções. Se for abuso, bloqueie a conta no perfil dela."),
            ("copia", "Cópia do repositório", "Em repositório público, cópia é permitida pelo GitHub. As chaves não vão junto: ficam nos secrets.")):
        linhas = [t for tp, _, t in novos if tp == tipo]
        if linhas:
            blocos.append(f"### {titulo}\n" + "\n".join(f"- {l}" for l in linhas[:15])
                          + (f"\n- e mais {len(linhas) - 15}." if len(linhas) > 15 else "") + f"\n\n{orientacao}")
    blocos.append("Depois de resolver, feche esta Issue. O guardião não repete o que já avisou.")
    return "\n\n".join(blocos) + "\n\n<!-- guardiao " + " ".join(marca(c) for _, c, _ in novos) + " -->"


def ja_avisado():
    """Marcas já avisadas, avisos nas últimas 24 h e a Issue aberta, se houver. Só vale o que o robô do GitHub escreveu."""
    issues = [i for i in api("issues?state=all&creator=github-actions%5Bbot%5D&per_page=100") if i["title"] == TITULO]
    textos = list(issues)
    for i in issues:
        textos += [c for c in api(f"issues/{i['number']}/comments?per_page=100") if c["user"]["login"] == "github-actions[bot]"]
    vistas = {m for t in textos for g in re.findall(r"<!-- guardiao ([0-9a-f ]+) -->", t["body"] or "") for m in g.split()}
    ontem = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    aberta = next((i["number"] for i in issues if i["state"] == "open"), None)
    return vistas, sum(1 for t in textos if t["created_at"] >= ontem and "<!-- guardiao " in (t["body"] or "")), aberta


def escolher(achados, vistas, avisos_hoje):
    novos, chaves = [], set()
    for a in achados:
        m = marca(a[1])
        if m not in vistas and m not in chaves:
            chaves.add(m)
            novos.append(a)
    if avisos_hoje >= MAX_AVISOS_DIA:
        novos = [a for a in novos if a[0] == "chave"]
    return novos


def main():
    desde = (datetime.now(timezone.utc) - timedelta(days=DIAS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    textos = (api(f"issues/comments?since={desde}&per_page=100") + api(f"pulls/comments?since={desde}&per_page=100")
              + api(f"issues?state=all&since={desde}&per_page=100"))
    forks, ramos = api("forks?per_page=100"), analisar_ramos()
    vistas, hoje, aberta = ja_avisado()
    novos = escolher(analisar_textos(textos) + analisar_forks(forks) + ramos, vistas, hoje)
    print(f"Conferidos: {len(textos)} textos recentes, {len(forks)} cópias e todos os ramos. Novidades: {len(novos)}.")
    if not novos:
        return
    corpo = montar(novos)
    if "--avisar" not in sys.argv:
        print("ENSAIO, nada foi publicado. O aviso seria:\n" + corpo)
    elif aberta:
        gh("issue", "comment", str(aberta), "--repo", REPO, "--body-file", "-", entrada=corpo)
    else:
        gh("issue", "create", "--repo", REPO, "--title", TITULO, "--body-file", "-", entrada=corpo)


if __name__ == "__main__":
    main()
