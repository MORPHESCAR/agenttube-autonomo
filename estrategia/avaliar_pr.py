"""Decide se uma proposta do Muse pode ser mesclada sozinha. Roda SEMPRE a partir da main (workflow agendado):
nunca executa nada que venha do PR, só lê a lista de arquivos e o conteúdo pela API.

Mescla sozinha somente se TUDO isto for verdade:
  1. o PR vem de um ramo `muse/...` deste mesmo repositório e não é rascunho;
  2. só mexe em arquivos de dados permitidos (calendário, roteiros e notas em texto), sem apagar nem renomear;
  3. o conteúdo passa nos validadores da main (calendário, roteiros, notas).
Qualquer outra coisa recebe o rótulo `revisar-claude` e um comentário (uma vez por versão do PR).

python estrategia/avaliar_pr.py            varre todos os PRs abertos de ramos muse/
"""
import base64
import json
import os
import re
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
MAX_LINHAS = 800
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


def avaliar(pr, sha, ramo, repo_origem, rascunho):
    motivos = []
    if repo_origem != REPO:
        motivos.append("o ramo não é deste repositório")
    if not ramo.startswith("muse/"):
        motivos.append("o ramo não começa com `muse/`")
    if rascunho:
        motivos.append("o PR é um rascunho")
    code, saida = gh("api", f"repos/{REPO}/pulls/{pr}/files?per_page=100")
    if code != 0:
        return segurar(pr, sha, motivos + [f"não consegui listar os arquivos ({saida[:120]})"])
    arquivos = json.loads(saida)
    if len(arquivos) >= 100:
        motivos.append("o PR tem arquivos demais para a mescla automática")
    if not arquivos:
        motivos.append("o PR não tem arquivos")
    linhas = 0
    for f in arquivos:
        nome = f["filename"]
        linhas += f.get("additions", 0) + f.get("deletions", 0)
        if f["status"] not in ("added", "modified"):
            motivos.append(f"`{nome}`: {f['status']} (só criar ou alterar é permitido)")
        if not any(p.match(nome) for p in PERMITIDOS):
            motivos.append(f"`{nome}` não está na lista de arquivos de dados permitidos (calendário, roteiros e notas)")
    if linhas > MAX_LINHAS:
        motivos.append(f"o PR mexe em {linhas} linhas (o limite automático é {MAX_LINHAS})")
    if not motivos:
        for f in arquivos:
            nome = f["filename"]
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
        if not p["headRefName"].startswith("muse/"):
            continue
        origem = f"{p['headRepositoryOwner']['login']}/{p['headRepository']['name']}"
        if ja_avaliado(p["number"], p["headRefOid"]):
            print(f"PR #{p['number']}: já avaliado nesta versão, nada a fazer")
            continue
        avaliar(p["number"], p["headRefOid"], p["headRefName"], origem, p["isDraft"])


if __name__ == "__main__":
    varrer()
