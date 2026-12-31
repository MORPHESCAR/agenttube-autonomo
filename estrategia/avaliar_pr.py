"""Decide se uma proposta do Muse pode ser mesclada sozinha. Roda SEMPRE a partir da main (workflow agendado):
nunca executa nada que venha do PR, só lê a lista de arquivos e o conteúdo pela API.

Mescla sozinha somente se TUDO isto for verdade:
  1. o PR vem de um ramo `muse/...` ou `episodio/...` deste mesmo repositório e não é rascunho;
  2. só mexe em arquivos de dados permitidos (calendário, roteiros, notas em texto e pacotes em episodios/), sem apagar nem renomear;
  3. o conteúdo passa nos validadores da main (calendário, roteiros, notas).
Qualquer outra coisa recebe o rótulo `revisar-claude` e um comentário (uma vez por versão do PR).

python estrategia/avaliar_pr.py            varre todos os PRs abertos de ramos muse/
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar  # noqa: E402  (versão da main)

PERMITIDOS = [
    re.compile(r"^estrategia/calendario\.json$"),
    re.compile(r"^estrategia/roteiros/[A-Za-z0-9_\-]+\.md$"),
    re.compile(r"^estrategia/notas/[A-Za-z0-9_\-]+\.md$"),
    re.compile(r"^estrategia/instagram/[A-Za-z0-9_\-]+\.md$"),
]
# Regras que o Claude segue: nunca entram por mescla automática, sempre passam por leitura.
REGRAS = re.compile(r"estrategia/notas/(?:(?:decisoes|estrutura)[A-Za-z0-9_\-]*|pacote-de-episodio|perfil-muse)\.md", re.I)
MAX_LINHAS = 800
RAMOS = ("muse/", "episodio/")
EPISODIO = re.compile(r"^episodios/([a-z0-9\-]+)/(?:cenas/)?[A-Za-z0-9_\-]+\."
                      r"(?:json|md|srt|mp3|jpg|jpeg|png|(?:mp3|jpg|jpeg|png)(?:\.\d{2})?\.b64)$")
MAX_LINHAS_EPISODIO = 12000
REPO = os.environ.get("REPO", "MORPHESCAR/agenttube-autonomo")


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def comentar(pr, texto):
    gh("pr", "comment", str(pr), "--repo", REPO, "--body", texto)


def segurar(pr, sha, motivos):
    gh("label", "create", "revisar-claude", "--repo", REPO, "--color", "fbca04",
       "--description", "Proposta que precisa da revisão do Claude", "--force")
    gh("pr", "edit", str(pr), "--repo", REPO, "--add-label", "revisar-claude")
    comentar(pr, "**Mescla automática não aplicada.** Esta proposta vai para a revisão do Claude pelos motivos abaixo:\n\n- "
             + "\n- ".join(motivos) + f"\n\n<!-- avaliado:{sha} -->")
    print(f"PR #{pr} SEGURADO:", motivos)


def ja_avaliado(pr, sha):
    code, saida = gh("pr", "view", str(pr), "--repo", REPO, "--json", "comments", "--jq", ".comments[].body")
    return code == 0 and f"<!-- avaliado:{sha} -->" in saida


def baixar(nome, sha):
    code, saida = gh("api", f"repos/{REPO}/contents/{nome}?ref={sha}", "--jq", ".content")
    if code != 0:
        return None
    tmp = Path(tempfile.mkdtemp()) / Path(nome).name
    tmp.write_bytes(base64.b64decode(saida))
    return tmp


def conferir_episodios(pr, sha, ids):
    """Extrai do PR só as pastas dos episódios, para um lugar temporário, e confere com o validador da main."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import episodio
    if not shutil.which("ffprobe"):
        subprocess.run("sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg", shell=True, capture_output=True)
    if subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", sha], capture_output=True).returncode:
        return ["não consegui baixar o pacote"]
    motivos, destino = [], Path(tempfile.mkdtemp())
    for nome in ids:
        lista = subprocess.run(["git", "ls-tree", "-r", "-l", sha, f"episodios/{nome}/"], capture_output=True, text=True).stdout
        linhas = [l.split(None, 4) for l in lista.splitlines()]
        if not linhas or any(l[0] != "100644" for l in linhas) or sum(int(l[3]) for l in linhas) > episodio.MAX_MB_ENVIO * 1048576:
            motivos.append(f"`{nome}`: pacote vazio, grande demais ou com tipo de arquivo não permitido")
            continue
        pacote = destino / f"{nome}.tar"
        subprocess.run(["git", "archive", "-o", str(pacote), sha, f"episodios/{nome}"], check=True)
        subprocess.run(["tar", "-xf", str(pacote), "-C", str(destino)], check=True)
        motivos += [f"`{nome}`: {e}" for e in episodio.conferir(destino / "episodios" / nome)[1][:8]]
    return motivos


def avaliar(pr, sha, ramo, repo_origem, rascunho):
    motivos = []
    if repo_origem != REPO:
        motivos.append("o ramo não é deste repositório")
    if not ramo.startswith(RAMOS):
        motivos.append("o ramo não começa com `muse/` nem com `episodio/`")
    if rascunho:
        motivos.append("o PR é um rascunho")
    code, saida = gh("api", f"repos/{REPO}/pulls/{pr}/files?per_page=100")
    if code != 0:
        return segurar(pr, sha, motivos + [f"não consegui listar os arquivos ({saida[:120]})"])
    arquivos = json.loads(saida)
    if len(arquivos) >= 100:
        motivos.append("o PR tem arquivos demais para a mescla automática (até 99; mande um episódio por PR)")
    if not arquivos:
        motivos.append("o PR não tem arquivos")
    linhas, episodios = 0, set()
    for f in arquivos:
        nome = f["filename"]
        if not nome.endswith(".b64"):      # áudio e imagem em texto têm limite de tamanho, não de linhas
            linhas += f.get("additions", 0) + f.get("deletions", 0)
        if f["status"] not in ("added", "modified"):
            motivos.append(f"`{nome}`: {f['status']} (só criar ou alterar é permitido)")
        if EPISODIO.fullmatch(nome):
            episodios.add(EPISODIO.fullmatch(nome).group(1))
        elif REGRAS.fullmatch(nome):
            motivos.append(f"`{nome}` é arquivo de regras: precisa da leitura do Claude antes de valer")
        elif not any(p.fullmatch(nome) for p in PERMITIDOS):
            motivos.append(f"`{nome}` não está na lista de arquivos de dados permitidos (calendário, roteiros, notas e episodios/)")
    limite = MAX_LINHAS_EPISODIO if episodios else MAX_LINHAS
    if linhas > limite:
        motivos.append(f"o PR mexe em {linhas} linhas (o limite automático é {limite})")
    if not motivos:
        for f in arquivos:
            nome = f["filename"]
            if EPISODIO.match(nome):
                continue
            tmp = baixar(nome, sha)
            if tmp is None:
                motivos.append(f"não consegui ler `{nome}`")
            elif nome == "estrategia/calendario.json":
                motivos += [f"calendário: {e}" for e in validar.validar(tmp)[:8]]
            elif nome.startswith("estrategia/roteiros/"):
                motivos += [f"`{nome}`: {e}" for e in validar.validar_roteiro(tmp, Path(nome).name)[1][:6]]
            elif nome.startswith("estrategia/instagram/"):
                motivos += [f"`{nome}`: {e}" for e in validar.ler_instagram(tmp, Path(nome).name)[1][:6]]
            else:
                motivos += [f"`{nome}`: {e}" for e in validar.validar_nota(tmp)[:6]]
        if episodios and not motivos:
            try:
                motivos += conferir_episodios(pr, sha, sorted(episodios))
            except Exception as e:
                motivos.append(f"a conferência do pacote falhou ({str(e)[:160]})")
    if motivos:
        return segurar(pr, sha, motivos)
    code, saida = gh("pr", "merge", str(pr), "--repo", REPO, "--squash", "--delete-branch", "--match-head-commit", sha)
    if code != 0:
        return segurar(pr, sha, [f"a mescla falhou ({saida[:200]})"])
    comentar(pr, "Mesclado automaticamente: só dados permitidos, roteiros e calendário válidos, ramo `muse/`. "
                 "O agente usa o conteúdo já na próxima publicação.")
    print(f"PR #{pr} MESCLADO")


def varrer():
    code, saida = gh("pr", "list", "--repo", REPO, "--state", "open", "--limit", "30", "--json",
                     "number,headRefName,headRefOid,isDraft,headRepository,headRepositoryOwner")
    if code != 0:
        print("não consegui listar os PRs:", saida[:200])
        return
    for p in json.loads(saida):
        if not p["headRefName"].startswith(RAMOS):
            continue
        origem = f"{p['headRepositoryOwner']['login']}/{p['headRepository']['name']}"
        if ja_avaliado(p["number"], p["headRefOid"]):
            print(f"PR #{p['number']}: já avaliado nesta versão, nada a fazer")
            continue
        avaliar(p["number"], p["headRefOid"], p["headRefName"], origem, p["isDraft"])


if __name__ == "__main__":
    varrer()
