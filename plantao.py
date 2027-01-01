"""Plantão técnico: procura falhas, conserta sozinho o que é seguro refazer e mantém uma única Issue com o que está aberto.

Os outros vigias olham se um fluxo rodou. Este olha também o que aconteceu DENTRO de uma execução que terminou verde: Short que não saiu,
trava que não conseguiu conferir, imagem que não foi criada, post que falhou no Buffer, site fora do ar, Shorts sem exibição.

Conserta sozinho (uma vez por falha, nunca em laço): refaz fluxo de leitura, blog e Instagram que falhou ou atrasou. O Instagram tem trava
própria e só envia o que ficou montado. A publicação do YouTube NUNCA é refeita aqui: disso cuidam o vigia de publicação e o diretor.

O que não dá para refazer fica na Issue "Plantão técnico", com quem resolve. Falha grave nova gera um comentário marcando o dono; a mesma
falha não é avisada duas vezes. Não usa nenhuma chave do canal: só o GITHUB_TOKEN do próprio fluxo. O repositório é público, então nada
de resposta crua de serviço, dado pessoal ou assunto de outro projeto aqui.

  python plantao.py            confere, conserta e atualiza a Issue
  python plantao.py --ensaio   só mostra o que encontrou e o que faria
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = os.getenv("GITHUB_REPOSITORY", "MORPHESCAR/agenttube-autonomo")
DONO = REPO.split("/")[0]
BRASILIA = timezone(timedelta(hours=-3))
SITE = "https://mentesinspiradoras.com.br"
TITULO = "Plantão técnico"
GRAVE, ATENCAO = "grave", "atenção"
ENSAIO = "--ensaio" in sys.argv

# arquivo: (nome, horas sem sucesso até virar atraso, pode refazer sozinho?)
FLUXOS = {
    "video_diario.yml": ("publicação do YouTube", 15, False),
    "instagram.yml": ("envio ao Instagram", 14, True),
    "estudo_diario.yml": ("estudo e texto do blog", 36, True),
    "exportar_metricas.yml": ("leitura das métricas", 36, True),
    "relatorio_diario.yml": ("relatório diário", 38, True),
    "diretor_alcance.yml": ("diretor de alcance", 26, True),
    "fotos_blog.yml": ("fotos do blog", 48, True),
    "revisao_blog.yml": ("revisão do blog", 30, True),
    "guardiao.yml": ("guardião", 26, True),
    "auditor.yml": ("auditor semanal", 24 * 9, True),
    "medir_experimento.yml": ("medição do experimento", None, True),
}
RUINS = {"failure", "timed_out", "startup_failure", "cancelled"}
achados, feitos = {}, []


def agora():
    return datetime.now(timezone.utc)


def quando(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def gh(*args, texto=False):
    """gh api. O gh segue o endereço dos registros sem mandar a chave para fora do GitHub."""
    r = subprocess.run(["gh", "api", *args], capture_output=True, timeout=120)
    if r.returncode and b"--allow-escape-sequences" in r.stderr:   # gh novo: registro com cores só sai com esta opção; o antigo não a conhece
        r = subprocess.run(["gh", "api", "--allow-escape-sequences", *args], capture_output=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[:160])
    s = r.stdout.decode("utf-8", errors="replace")
    return s if texto else json.loads(s or "null")


def achar(chave, gravidade, titulo, detalhe, quem="Claude"):
    achados[chave] = {"g": gravidade, "t": titulo, "d": detalhe, "q": quem}


def agir(estado, chave, descricao, *args, espera_h=6):
    """Um conserto por falha a cada espera_h horas. O horário fica no estado, para nunca virar laço."""
    ultimo = estado.setdefault("acoes", {}).get(chave)
    if ultimo and agora() - quando(ultimo) < timedelta(hours=espera_h):
        return False
    if not ENSAIO:
        gh("-X", "POST", *args, texto=True)
    estado["acoes"][chave] = agora().isoformat()
    feitos.append(descricao)
    return True


# ---------------------------------------------------------------- fluxos
def conferir_fluxos(estado):
    for arq, (nome, limite, refaz) in FLUXOS.items():
        runs = gh(f"repos/{REPO}/actions/workflows/{arq}/runs?branch=main&per_page=15")["workflow_runs"]
        if any(r["status"] != "completed" for r in runs):
            continue                                              # ainda andando: a próxima conferência decide
        fins = [r for r in runs if r["conclusion"] not in (None, "skipped")]
        if not fins:
            continue
        ultimo = fins[0]
        bom = next((r for r in fins if r["conclusion"] == "success"), None)
        idade = agora() - quando(bom["created_at"]) if bom else timedelta(days=99)
        if ultimo["conclusion"] in RUINS:
            refeito = refaz and ultimo.get("run_attempt", 1) == 1 and agora() - quando(ultimo["created_at"]) < timedelta(hours=20) and \
                agir(estado, f"refazer:{ultimo['id']}", f"refiz: {nome}", f"repos/{REPO}/actions/runs/{ultimo['id']}/rerun-failed-jobs", espera_h=999)
            achar(f"falha:{arq}", GRAVE if arq in ("video_diario.yml", "instagram.yml") else ATENCAO, f"Falhou: {nome}",
                  "Última execução não terminou bem. " + ("Mandei refazer uma vez." if refeito else "Precisa de correção: refazer não resolve ou não é seguro."),
                  "robô" if refeito else "Claude")
        elif limite and idade > timedelta(hours=limite):
            pedido = refaz and agir(estado, f"disparar:{arq}", f"disparei: {nome}", f"repos/{REPO}/actions/workflows/{arq}/dispatches", "-f", "ref=main")
            achar(f"atraso:{arq}", GRAVE if arq == "video_diario.yml" else ATENCAO, f"Atrasado: {nome}",
                  f"Sem execução boa há {idade.total_seconds() / 3600:.0f} horas. " + ("Disparei de novo." if pedido else ""), "robô" if pedido else "Claude")


# ---------------------------------------------------------------- o que aconteceu dentro das publicações
def ler_publicacao(log, inicio):
    """Lê o registro de uma publicação verde. Devolve [(sufixo, gravidade, título, detalhe, quem)]."""
    r = []
    local = inicio.astimezone(BRASILIA)
    saiu = len(re.findall(r"Publicado no canal: https", log))
    so_short = local.date().isoformat() >= "2027-01-01" and not 5 <= local.hour < 17
    esperado = 1 if so_short else 2
    if "trava contra duplicação" not in log.lower() and saiu < esperado:
        r.append(("faltou", GRAVE, "Publicação verde, mas incompleta", f"Saíram {saiu} de {esperado} envios nesta rodada.", "Claude"))
    if "seguindo sem a trava" in log:
        r.append(("trava", GRAVE, "Publicou sem conseguir conferir a repetição", "A consulta ao canal falhou e a rodada seguiu. Conferir se há vídeo repetido.", "Claude"))
    if "não pôde ser montado" in log:
        r.append(("episodio", GRAVE, "Episódio pronto não foi montado", "O canal usou a reserva no lugar do episódio do Muse.", "Claude"))
    sem = len(re.findall(r"imagem não criada", log))
    if "cota diária de imagens esgotada" in log:
        r.append(("cota", ATENCAO, "Cota diária de imagens acabou no meio da rodada", "O restante saiu com vídeos reais, sem prejuízo para a publicação.", "Claude"))
    elif sem >= 10:
        r.append(("imagens", ATENCAO, "Muitas imagens não foram criadas", f"{sem} pedidos recusados na rodada. O restante saiu com vídeos reais.", "Claude"))
    # o número entre parênteses são cenas cobertas com um fundo repetido: não contam como imagem aprovada
    notas = [(int(a), int(b) - int(c or 0)) for a, b, c in
             re.findall(r"Revisor: (\d+) cenas conferidas, (\d+) aprovadas(?: no resultado final \((\d+) com fundo)?", log)]
    if any(a >= 4 and b / a < 0.5 for a, b in notas):
        a, b = min(notas, key=lambda x: x[1] / max(1, x[0]))
        r.append(("cenas", ATENCAO, "Imagens fracas passaram para o vídeo", f"O revisor aprovou só {b} de {a} cenas; as outras repetiram um fundo aprovado ou saíram como estavam.", "Claude e Muse"))
    sem_nota = [(int(a), int(b)) for a, b in re.findall(r"Revisor: (\d+) de (\d+) cenas foram ao vídeo sem conferência", log)]
    if sem_nota:
        r.append(("semrevisao", ATENCAO, "Cenas foram ao vídeo sem conferência", " e ".join(f"{a} de {b}" for a, b in sem_nota)
                  + " cenas: o Gemini não deu nota a elas, ou o vídeo passou do limite de cenas por revisão.", "Claude"))
    return r


def conferir_publicacoes():
    runs = gh(f"repos/{REPO}/actions/workflows/video_diario.yml/runs?branch=main&status=success&per_page=4")["workflow_runs"]
    for x in runs:
        ini = quando(x["created_at"])
        if agora() - ini > timedelta(hours=26):
            continue
        job = gh(f"repos/{REPO}/actions/runs/{x['id']}/jobs")["jobs"][0]["id"]
        rotulo = f"{ini.astimezone(BRASILIA):%d/%m %Hh}"
        for suf, g, t, d, q in ler_publicacao(gh(f"repos/{REPO}/actions/jobs/{job}/logs", texto=True), ini):
            achar(f"pub:{x['id']}:{suf}", g, f"{t} ({rotulo})", d, q)


# ---------------------------------------------------------------- blog
def cabecalho(f):
    return dict(l.split(":", 1) for l in f.read_text(encoding="utf-8").partition("\n---\n")[0].splitlines() if ":" in l)


def conferir_blog(estado):
    local = agora().astimezone(BRASILIA)
    sem_foto, sem_audio, datas = [], [], {"posts": set(), "estudos": set()}
    for pasta, pre in (("posts", "blog"), ("estudos", "estudo")):
        for f in sorted((BASE / "blog" / pasta).glob("*.md")):
            c = {k.strip(): v.strip() for k, v in cabecalho(f).items()}
            slug = c.get("slug", "")
            nome = slug if pre == "blog" else f"estudo-{slug}"
            if not (BASE / "blog" / "img" / f"{nome}.jpg").is_file():
                sem_foto.append(nome)
            if not (BASE / "blog" / "audio" / f"{pre}-{slug}.mp3").is_file():
                sem_audio.append(slug)
            datas[pasta].add(c.get("data"))
    if sem_foto:
        # a cota de imagens zera às 21h de Brasília; antes disso, pedir de novo só gasta tentativa
        pedido = agora().hour < 12 and agir(estado, "disparar:fotos_blog.yml", "disparei: fotos do blog",
                                            f"repos/{REPO}/actions/workflows/fotos_blog.yml/dispatches", "-f", "ref=main", espera_h=5)
        achar("blog:fotos", ATENCAO, f"{len(sem_foto)} página(s) do blog sem foto", "A página mostra a passagem em letra grande enquanto isso. "
              + ("Pedi as fotos de novo." if pedido else "O sistema tenta de novo quando a cota de imagens zera."), "robô")
    if sem_audio:
        achar("blog:audio", ATENCAO, f"{len(sem_audio)} página(s) do blog sem narração", "A próxima rodada do estudo diário grava o que falta.", "robô")
    try:
        fichas = json.loads((BASE / "blog" / "revisao.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fichas = {}
    # os dez primeiros textos e os "extra" são do dono: o Claude só aponta, não corrige (a mesma regra de revisar_blog.py)
    do_dono = {c.get("slug", "").strip() for f in (BASE / "blog" / "posts").glob("*.md") for c in [cabecalho(f)]
               if not (f.name[:2].isdigit() and int(f.name[:2]) > 10)}
    for chave, quem, grupo in (("blog:revisao", "Claude", [n for n in fichas if n not in do_dono]), ("blog:revisao-dono", "Kleber", [n for n in fichas if n in do_dono])):
        duvidas = [f"{nome}: {d}" for nome in grupo for d in fichas[nome].get("pendencias", [])]
        if duvidas:
            achar(chave, ATENCAO, f"Revisão do blog: {len(duvidas)} ponto(s) que o robô não corrige sozinho"
                  + (" em texto do Kleber" if quem == "Kleber" else ""), " | ".join(duvidas)[:900], quem)
    # O relógio do GitHub atrasa o blog das 6h para o começo da tarde, e uma rodada verde pode sair só com o estudo (em 25/12 o texto
    # do dia não saiu e ninguém viu). Por isso a primeira conferência da manhã já dispara a rodada. O que já existe não é repetido.
    hoje = local.date().isoformat()
    falta = [nome for pasta, nome in (("estudos", "estudo"), ("posts", "texto")) if hoje not in datas[pasta]]
    if falta and local.hour >= 6:
        pedido = agir(estado, "disparar:estudo_diario.yml", f"disparei o blog do dia (faltava: {' e '.join(falta)})",
                      f"repos/{REPO}/actions/workflows/estudo_diario.yml/dispatches", "-f", "ref=main", espera_h=4)
        if local.hour >= 19:
            achar("blog:estudo", ATENCAO, f"Blog de hoje incompleto: falta {' e '.join(falta)}",
                  "Disparei a rodada do blog. O que já existe não é repetido." if pedido else "A rodada do blog já foi disparada e não resolveu.", "robô" if pedido else "Claude")
    for caminho in ("/", "/estudos/", "/sitemap.xml"):
        erro = None
        for t in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(SITE + caminho, headers={"User-Agent": "PlantaoTecnico"}), timeout=25) as r:
                    erro = None if r.status == 200 and len(r.read(4000)) > 300 else "página vazia"
            except Exception as e:
                erro = type(e).__name__
            if not erro:
                break
            time.sleep(5 * (t + 1))
        if erro:
            achar("site", GRAVE, "Site fora do ar ou com erro", f"{caminho} não respondeu como devia em 3 tentativas ({erro}).")
            break


# ---------------------------------------------------------------- Instagram, métricas e alcance
def conferir_instagram(reg=None):
    reg = reg or json.loads((BASE / "instagram" / "registro.json").read_text(encoding="utf-8"))
    hoje = agora().astimezone(BRASILIA).date()
    if reg.get("bloqueio"):
        achar("ig:bloqueio", GRAVE, "Buffer não respondeu", "O último envio ao Instagram parou antes de agendar. Conferir a conexão da conta no Buffer.", "Claude")
    for i in reg.get("itens", []):
        if i["estado"] in ("falhou", "barrado", "vencido") and (hoje - datetime.fromisoformat(i["data"]).date()).days <= 3:
            achar(f"ig:{i['chave']}", GRAVE if i["estado"] != "barrado" else ATENCAO, f"Instagram: {i['tipo']} de {i['data'][8:]}/{i['data'][5:7]} {i['estado']}",
                  "Conferir no Buffer antes de tentar de novo, para não repetir o post.", "Claude")
        if i["estado"] == "montado" and agora() - quando(i["criado"]) > timedelta(hours=5):
            achar(f"ig:{i['chave']}", ATENCAO, f"Instagram: {i['tipo']} montado e parado", "Está pronto há mais de 5 horas sem ser agendado.", "Claude")
    ontem = (hoje - timedelta(days=1)).isoformat()
    if not any(i["data"] == ontem and i["estado"] in ("enviado", "agendado", "publicado") for i in reg.get("itens", [])):
        achar("ig:ontem", GRAVE, f"Instagram sem Reel em {ontem[8:]}/{ontem[5:7]}", "Nenhum post do dia foi enviado.", "Claude")


def conferir_metricas(m=None):
    m = m or json.loads((BASE / "metricas" / "metricas.json").read_text(encoding="utf-8"))
    horas = (agora() - quando(m["gerado_em"])).total_seconds() / 3600
    if horas > 40:
        achar("metricas", ATENCAO, "Números do canal parados", f"A última leitura tem {horas:.0f} horas.", "Claude")
    shorts = [e.get("views") or 0 for e in m["envios"] if e["tipo"] == "short" and 3 <= (agora() - quando(e["publicado"])).days <= 8]
    if len(shorts) >= 5 and sum(shorts) < 2 * len(shorts):
        achar("shorts", GRAVE, "Shorts quase sem exibição", f"{len(shorts)} Shorts com 3 a 8 dias somam {sum(shorts)} visualizações. O YouTube confirmou uma falha geral em 21/12; "
              "ver no Studio se há restrição e relatar no tópico oficial. Não apagar nem reenviar.", "Kleber")


def conferir_calendario():
    dias = json.loads((BASE / "estrategia" / "calendario.json").read_text(encoding="utf-8"))["dias"]
    hoje = agora().astimezone(BRASILIA).date()
    falta = [d for d in ((hoje + timedelta(days=k)).isoformat() for k in range(1, 4))
             if d not in dias and not any((BASE / "episodios").glob(f"{d}-*/episodio.json"))]
    if falta:
        achar("calendario", ATENCAO, "Dias próximos sem tema planejado", ", ".join(f"{d[8:]}/{d[5:7]}" for d in falta) + ". Sem tema, o agente usa o rodízio.", "Muse")


# ---------------------------------------------------------------- Issue única
def arrumar_issues(todas):
    """Fecha aviso velho de robô: relatório e auditoria antigos, e alerta de horário que já passou. Nada é apagado."""
    auditorias = sorted((i["number"] for i in todas if i["title"].startswith("Auditoria do repositório")), reverse=True)
    n = 0
    for i in todas:
        if i["user"]["login"] != "github-actions[bot]" or agora() - quando(i["created_at"]) < timedelta(days=2):
            continue
        if i["title"].startswith(("Relatório diário de", "Vigia: o vídeo", "Trava contra duplicação acionada")) or i["number"] in auditorias[1:]:
            if not ENSAIO:
                gh("-X", "PATCH", f"repos/{REPO}/issues/{i['number']}", "-f", "state=closed", "-f", "state_reason=completed")
            n += 1
    if n:
        feitos.append(f"fechei {n} aviso(s) antigo(s)")


def ler_estado(corpo):
    m = re.search(r"<!-- estado: (\{.*\}) -->", corpo or "", re.S)
    try:
        e = json.loads(m.group(1)) if m else {}
        return e if isinstance(e, dict) else {}
    except ValueError:
        return {}


def montar(estado):
    """Compara com a conferência anterior e devolve (corpo da Issue, graves novas)."""
    antes, ja = estado.get("abertos", {}), agora().isoformat()
    abertos = {k: {**v, "desde": antes.get(k, {}).get("desde", ja)} for k, v in achados.items()}
    resolvidos = {k: v for k, v in estado.get("resolvidos", {}).items() if agora() - quando(v["em"]) < timedelta(days=2) and k not in abertos}
    resolvidos.update({k: {"t": v["t"], "em": ja} for k, v in antes.items() if k not in abertos})
    novas = [v for k, v in abertos.items() if v["g"] == GRAVE and antes.get(k, {}).get("g") != GRAVE]
    estado.update(abertos=abertos, resolvidos=resolvidos)
    estado["acoes"] = {k: v for k, v in estado.get("acoes", {}).items() if agora() - quando(v) < timedelta(days=3)}
    hora = lambda s: quando(s).astimezone(BRASILIA).strftime("%d/%m %Hh%M")
    L = [f"Conferido em {agora().astimezone(BRASILIA):%d/%m/%Y às %Hh%M} (Brasília). Este quadro é reescrito a cada conferência.", ""]
    for g, nome in ((GRAVE, "Graves"), (ATENCAO, "Atenção")):
        itens = [v for v in abertos.values() if v["g"] == g]
        if itens:
            L += [f"## {nome} ({len(itens)})", ""] + [f"- **{v['t']}**. {v['d'].strip()} Quem resolve: {v['q']}. Desde {hora(v['desde'])}." for v in itens] + [""]
    if not abertos:
        L += ["**Tudo em ordem.** Nenhuma falha aberta.", ""]
    if feitos:
        L += ["## Consertado nesta conferência", ""] + [f"- {x}" for x in feitos] + [""]
    if resolvidos:
        L += ["## Saiu da lista nos últimos 2 dias (resolvido ou de rodada antiga)", ""] + [f"- {v['t']} ({hora(v['em'])})" for v in resolvidos.values()] + [""]
    return "\n".join(L) + f"\n<!-- estado: {json.dumps(estado, ensure_ascii=False).replace('-->', '')} -->\n", novas


def main():
    todas = [i for i in gh(f"repos/{REPO}/issues?state=open&per_page=100") if "pull_request" not in i]
    quadro = next((i for i in todas if i["title"] == TITULO and i["user"]["login"] == "github-actions[bot]"), None)
    estado = ler_estado(quadro["body"]) if quadro else {}
    for nome, f in (("fluxos", lambda: conferir_fluxos(estado)), ("publicacoes", conferir_publicacoes), ("blog", lambda: conferir_blog(estado)),
                    ("instagram", conferir_instagram), ("metricas", conferir_metricas), ("calendario", conferir_calendario), ("avisos antigos", lambda: arrumar_issues(todas))):
        try:
            f()
        except Exception as e:                                   # uma conferência quebrada não pode esconder as outras, nem passar calada
            print(f"::warning title=Plantão::a conferência '{nome}' falhou: {type(e).__name__}: {str(e)[:160]}")
            achar(f"cego:{nome}", ATENCAO, f"O plantão não conseguiu conferir: {nome}", f"Erro {type(e).__name__}. Enquanto isso, essa parte está sem vigia.")
    corpo, novas = montar(estado)
    print(corpo.split("<!-- estado")[0])
    if ENSAIO:
        return
    if quadro:
        gh("-X", "PATCH", f"repos/{REPO}/issues/{quadro['number']}", "-f", f"body={corpo}")
        numero = quadro["number"]
    else:
        numero = gh("-X", "POST", f"repos/{REPO}/issues", "-f", f"title={TITULO}", "-f", f"body={corpo}")["number"]
    if novas:
        gh("-X", "POST", f"repos/{REPO}/issues/{numero}/comments", "-f",
           f"body=@{DONO}, falha grave nova:\n\n" + "\n".join(f"- **{v['t']}**. {v['d'].strip()} Quem resolve: {v['q']}." for v in novas) + "\n\n— Plantão técnico (agente do Claude)")


if __name__ == "__main__":
    main()
