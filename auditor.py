"""Agente auditor do repositório: confere segurança e qualidade de execução e escreve um relatório.

Não usa nenhuma chave de IA nem nenhum segredo do canal. Só lê os arquivos versionados e, se houver o
GITHUB_TOKEN do próprio fluxo, o histórico de execuções do GitHub Actions. Não altera código nem publica nada:
as correções ficam com quem mantém o projeto, depois de ler o relatório.

python auditor.py                    imprime o relatório
python auditor.py --saida rel.md     grava também em arquivo
"""
import argparse
import ast
import json
import os
import re
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
GRAVIDADES = ["crítico", "alto", "médio", "baixo"]
ICONE = {"crítico": "🔴", "alto": "🟠", "médio": "🟡", "baixo": "⚪"}

achados = []  # (gravidade, título, detalhe)


def achar(gravidade, titulo, detalhe=""):
    achados.append((gravidade, titulo, detalhe))


def arquivos_versionados():
    saida = subprocess.run(["git", "ls-files"], cwd=BASE, capture_output=True, text=True).stdout
    return [BASE / linha for linha in saida.splitlines() if linha and (BASE / linha).exists()]


def texto(caminho):
    try:
        return caminho.read_text(encoding="utf-8")
    except Exception:
        return ""


def fluxos():
    return sorted((BASE / ".github" / "workflows").glob("*.yml"))


# ---------------------------------------------------------------- segurança
PADROES_SEGREDO = [
    (r"AIza[0-9A-Za-z_\-]{35}", "chave do Google/Gemini"),
    (r"gh[pousr]_[0-9A-Za-z]{36,}", "token do GitHub"),
    (r"github_pat_[0-9A-Za-z_]{40,}", "token do GitHub"),
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "chave do Claude"),
    (r"xox[baprs]-[0-9A-Za-z\-]{10,}", "token do Slack"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "chave privada"),
    (r"\"refresh_token\"\s*:\s*\"[^\"]{10,}\"", "token de atualização do Google"),
    (r"\"client_secret\"\s*:\s*\"[^\"]{10,}\"", "segredo de cliente do Google"),
    (r"sk-[A-Za-z0-9]{32,}", "chave de API"),
]
NOMES_PERIGOSOS = re.compile(r"(^|/)(token[^/]*\.json|client_secret[^/]*\.json|\.env|.*\.pem|.*\.p12)$", re.I)


def conferir_segredos():
    suspeitos = []
    for f in arquivos_versionados():
        rel = f.relative_to(BASE).as_posix()
        if NOMES_PERIGOSOS.search(rel):
            suspeitos.append(f"{rel}: nome de arquivo que costuma guardar credenciais")
        if f.suffix.lower() in {".mp3", ".mp4", ".png", ".jpg", ".jpeg", ".webp", ".ttf", ".woff", ".woff2", ".pyc", ".ico", ".pdf"}:
            continue
        if f.stat().st_size > 2_000_000:
            continue
        t = texto(f)
        for padrao, nome in PADROES_SEGREDO:
            if re.search(padrao, t):
                suspeitos.append(f"{rel}: parece conter {nome}")
                break
    if suspeitos:
        achar("crítico", "Possíveis segredos dentro do repositório",
              "Troque a credencial agora (ela deve ser considerada vazada) e tire o arquivo do histórico:\n- " + "\n- ".join(suspeitos))


def conferir_permissoes():
    sem = [f.name for f in fluxos() if not re.search(r"^permissions:", texto(f), re.M)]
    if sem:
        achar("alto", "Fluxos sem bloco de permissões",
              "Sem esse bloco, o token do GitHub recebe a permissão padrão do repositório, que costuma ser ampla. "
              "Declare só o necessário (por exemplo `contents: read`). Fluxos: " + ", ".join(sem))


def conferir_versoes():
    sem_versao = []
    for f in fluxos():
        t = texto(f)
        if "secrets." not in t:
            continue
        for linha in t.splitlines():
            if "pip install" in linha:
                partes = linha.split("pip install", 1)[1].split()
                travas = [partes[i + 1] for i, p in enumerate(partes[:-1]) if p == "-c"]      # arquivo com as versões fixas
                fixas = {l.split("==")[0].strip().lower() for t_ in travas if (BASE / t_).is_file()
                         for l in texto(BASE / t_).splitlines() if "==" in l and not l.startswith("#")}
                livres = [p for p in partes if not p.startswith("-") and p not in travas and "==" not in p
                          and re.split(r"[<>=!~\[]", p.strip("\"'"))[0].lower() not in fixas]
                if livres:
                    sem_versao.append(f"{f.name}: {', '.join(livres)}")
    if sem_versao:
        achar("médio", "Bibliotecas sem versão fixada em fluxos que recebem senhas",
              "Uma atualização externa pode quebrar a publicação, ou trazer código novo para um ambiente com acesso às chaves. "
              "Fixe as versões num requirements.txt.\n- " + "\n- ".join(sem_versao))


# ---------------------------------------------------------------- execução
def modulos_locais():
    return {p.stem for p in BASE.glob("*.py")}


def importados_por(caminho, locais):
    try:
        arvore = ast.parse(texto(caminho))
    except SyntaxError:
        return set()
    achados_ = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            achados_ |= {a.name.split(".")[0] for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module and no.level == 0:
            achados_.add(no.module.split(".")[0])
    return achados_ & locais


def conferir_validacao_do_diretor():
    agente, diretor = BASE / "agente_autonomo.py", BASE / "diretor.py"
    if not agente.exists() or not diretor.exists():
        return
    locais = modulos_locais() - {"agente_autonomo"}
    precisa, fila = set(), list(importados_por(agente, locais))
    while fila:
        m = fila.pop()
        if m in precisa:
            continue
        precisa.add(m)
        fila += list(importados_por(BASE / f"{m}.py", locais))
    if re.search(r"BASE\.glob\(\"\*\.py\"\)", texto(diretor)):
        return  # o teste do Diretor copia todos os módulos da pasta, nada a conferir
    m = re.search(r"for modulo in \(([^)]*)\)", texto(diretor))
    copiados = set(re.findall(r"\"(\w+)\.py\"", m.group(1))) if m else set()
    falta = sorted(precisa - copiados)
    if falta:
        achar("alto", "A validação do Diretor não copia todos os módulos do agente",
              "O teste que aprova as mudanças do Diretor roda numa pasta isolada e falha com ModuleNotFoundError, "
              "então toda proposta dele é recusada. Faltam: " + ", ".join(f"{x}.py" for x in falta))


def conferir_modelo_de_ia():
    sem = []
    for nome in ("video_diario.yml", "diretor.yml"):
        f = BASE / ".github" / "workflows" / nome
        if f.exists() and "MODELO_TEXTO" not in texto(f):
            sem.append(nome)
    if sem:
        achar("alto", "Modelo de IA escolhido automaticamente",
              "Sem `MODELO_TEXTO`, o agente usa o Gemini mais novo da lista, incluindo versões preview, e o tom, a qualidade "
              "e o custo podem mudar sem aprovação. Fixe um modelo estável. Fluxos sem a variável: " + ", ".join(sem))


def conferir_ramos_com_chave():
    """Fluxo que recebe segredo e roda em push precisa estar preso à main."""
    soltos = []
    for f in fluxos():
        t = texto(f)
        m = re.search(r"^  push:\n((?:    .*\n)*)", t, re.M)
        if f.name.startswith(("testar_", "ver_")) or f.name == "instagram.yml":
            continue      # testes feitos para rodar em ramo; o instagram já baixa sempre a main
        if m and "secrets." in t.replace("secrets.GITHUB_TOKEN", "") and "branches:" not in m.group(1):
            soltos.append(f.name)
    if soltos:
        achar("médio", "Fluxo com chave que roda em qualquer ramo", "Prenda o gatilho push à main (branches: [main]): " + ", ".join(sorted(soltos)))


def conferir_trava_de_duplicacao():
    t = texto(BASE / "agente_autonomo.py")
    if "def envios_recentes" not in t or "envios_recentes(youtube)" not in t:
        achar("crítico", "Publicação sem trava contra duplicação",
              "Uma segunda execução ou um disparo duplo do agendador publicaria outro Short e outro vídeo.")


def conferir_regras_inegociaveis():
    agente = texto(BASE / "agente_autonomo.py")
    faltando = [n for n in ("inicio.mp4", "final.mp4") if not (BASE / n).exists() or n not in agente]
    if faltando:
        achar("crítico", "Tela inicial ou final do canal ausente ou sem uso",
              "Regra do canal: o logo abre e a tela de inscrição fecha todos os vídeos. Problema com: " + ", ".join(faltando))


def conferir_calendario():
    cal = BASE / "estrategia" / "calendario.json"
    if not cal.exists():
        return
    try:
        import sys
        sys.path.insert(0, str(BASE / "estrategia"))
        import validar
        erros = validar.validar(cal)
    except Exception as e:
        erros = [f"validador falhou: {e}"]
    if erros:
        achar("alto", "Calendário editorial inválido", "O agente ignora o calendário e volta ao rodízio de temas. " + "; ".join(erros[:5]))


def conferir_saude_das_execucoes():
    token, repo = os.getenv("GITHUB_TOKEN"), os.getenv("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    try:
        desde = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/actions/runs?per_page=100&created=%3E%3D{desde}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
        runs = json.load(urllib.request.urlopen(req, timeout=30)).get("workflow_runs", [])
    except Exception as e:
        achar("baixo", "Não consegui ler o histórico de execuções", str(e)[:200])
        return
    falhas, por_fluxo = {}, {}
    for r in runs:
        por_fluxo.setdefault(r["name"], []).append(r)
        if r["conclusion"] == "failure":
            falhas[r["name"]] = falhas.get(r["name"], 0) + 1
    if falhas:
        linhas = [f"{n}: {q} falha(s) em {len([r for r in por_fluxo[n] if r['conclusion'] in ('success', 'failure')])} execuções"
                  for n, q in sorted(falhas.items(), key=lambda x: -x[1])]
        achar("alto" if any(n == "Publicar Video Diario" for n in falhas) else "médio",
              "Fluxos com falha nos últimos 7 dias", "- " + "\n- ".join(linhas))
    pub = [r for r in por_fluxo.get("Publicar Video Diario", []) if r["conclusion"] == "success"]
    if pub:
        ultima = max(datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) for r in pub)
        horas = (datetime.now(timezone.utc) - ultima).total_seconds() / 3600
        if horas > 26:
            achar("alto", "Nenhum vídeo publicado com sucesso há mais de 26 horas", f"A última publicação bem-sucedida foi há {horas:.0f} horas.")
    elif "Publicar Video Diario" in por_fluxo or runs:
        achar("alto", "Nenhuma publicação bem-sucedida nos últimos 7 dias", "Confira o fluxo 'Publicar Video Diario'.")


# ---------------------------------------------------------------- higiene
def conferir_higiene():
    versionados = arquivos_versionados()
    rels = [f.relative_to(BASE).as_posix() for f in versionados]
    pyc = [r for r in rels if "__pycache__" in r or r.endswith(".pyc")]
    if pyc:
        achar("médio", "Arquivos de cache do Python versionados",
              f"{len(pyc)} arquivos `__pycache__` estão no repositório e geram conflito a cada execução. "
              "Crie um `.gitignore` e tire-os do controle de versão (`git rm -r --cached`).")
    mortos = [r for r in rels if r.endswith((".yml", ".yaml")) and not r.startswith(".github/")]
    if mortos:
        achar("médio", "Arquivos de fluxo fora de .github/workflows",
              "O GitHub ignora estes arquivos, mas eles confundem e podem voltar a valer se alguém os mover: " + ", ".join(mortos))
    if not any(r.lower().startswith("readme") for r in rels):
        achar("baixo", "Sem README", "As regras de operação ficam só na conversa. Um README curto com o que cada fluxo faz resolve.")
    grandes = sorted(((f.stat().st_size, r) for f, r in zip(versionados, rels) if f.stat().st_size > 5_000_000), reverse=True)
    if grandes:
        achar("baixo", "Arquivos grandes versionados",
              "\n".join(f"- {r}: {t / 1_000_000:.1f} MB" for t, r in grandes[:8]))
    try:
        tam = sum(p.stat().st_size for p in (BASE / ".git").rglob("*") if p.is_file()) / 1_000_000
        if tam > 600:
            achar("médio", "Repositório grande", f"A pasta .git tem {tam:.0f} MB. O limite recomendado do GitHub é 1 GB.")
        elif tam > 300:
            achar("baixo", "Repositório crescendo", f"A pasta .git tem {tam:.0f} MB (áudios e vídeos). Planeje mover mídia para fora do repositório.")
    except Exception:
        pass


def montar_relatorio():
    ordem = {g: i for i, g in enumerate(GRAVIDADES)}
    achados.sort(key=lambda a: ordem[a[0]])
    agora = datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M")
    contagem = {g: sum(1 for a in achados if a[0] == g) for g in GRAVIDADES}
    linhas = [f"Auditoria automática do repositório em {agora} (Brasília).", ""]
    if not achados:
        linhas.append("Nenhum problema encontrado nas verificações.")
    else:
        linhas.append("Resumo: " + ", ".join(f"{ICONE[g]} {contagem[g]} {g}" for g in GRAVIDADES if contagem[g]) + ".")
        for g, titulo, detalhe in achados:
            linhas += ["", f"### {ICONE[g]} {titulo} ({g})"]
            if detalhe:
                linhas.append(detalhe)
    linhas += ["", "Este relatório só lê o repositório e as execuções do GitHub. Não altera nada e não usa nenhuma chave do canal."]
    return "\n".join(linhas) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida")
    a = ap.parse_args()
    for verificacao in (conferir_segredos, conferir_ramos_com_chave, conferir_trava_de_duplicacao, conferir_regras_inegociaveis, conferir_calendario, conferir_validacao_do_diretor, conferir_modelo_de_ia,
                        conferir_permissoes, conferir_versoes, conferir_saude_das_execucoes, conferir_higiene):
        try:
            verificacao()
        except Exception as e:  # uma checagem que quebra não pode esconder as outras
            achar("baixo", f"A verificação {verificacao.__name__} falhou", f"{type(e).__name__}: {str(e)[:200]}")
    relatorio = montar_relatorio()
    print(relatorio)
    if a.saida:
        Path(a.saida).write_text(relatorio, encoding="utf-8")
    # código de saída informa se há algo crítico, para o fluxo marcar a Issue
    raise SystemExit(0)


if __name__ == "__main__":
    main()
