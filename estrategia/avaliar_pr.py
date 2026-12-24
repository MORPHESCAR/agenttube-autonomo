"""Decide se uma proposta do Muse pode ser mesclada sozinha. Roda SEMPRE a partir da main (workflow
pull_request_target), nunca executa nada que venha do PR: só lê a lista de arquivos e o calendário pela API.

Mescla sozinha somente se TUDO isto for verdade:
  1. o PR vem de um ramo `muse/...` deste mesmo repositório e não é rascunho;
  2. só mexe em arquivos de dados permitidos (calendário, roteiros e notas em texto), sem apagar nem renomear;
  3. o calendário, se mudou, passa no validador da main.
Qualquer outra coisa recebe o rótulo `revisar-claude` e espera a revisão do Claude.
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
]
MAX_LINHAS = 600
REPO, PR = os.environ["REPO"], os.environ["PR"]
SHA, RAMO = os.environ["HEAD_SHA"], os.environ["HEAD_REF"]


def gh(*args, entrada=None):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=entrada)
    return r.returncode, (r.stdout + r.stderr).strip()


def comentar(texto):
    gh("pr", "comment", PR, "--repo", REPO, "--body", texto)


def segurar(motivos):
    gh("label", "create", "revisar-claude", "--repo", REPO, "--color", "fbca04",
       "--description", "Proposta que precisa da revisão do Claude", "--force")
    gh("pr", "edit", PR, "--repo", REPO, "--add-label", "revisar-claude")
    comentar("**Mescla automática não aplicada.** Esta proposta vai para a revisão do Claude pelos motivos abaixo:\n\n- "
             + "\n- ".join(motivos))
    print("SEGURADO:", motivos)


def main():
    motivos = []
    if os.environ.get("HEAD_REPO") != REPO:
        motivos.append("o ramo não é deste repositório")
    if not RAMO.startswith("muse/"):
        motivos.append("o ramo não começa com `muse/`")
    if os.environ.get("DRAFT") == "true":
        motivos.append("o PR é um rascunho")
    code, saida = gh("api", f"repos/{REPO}/pulls/{PR}/files?per_page=100")
    if code != 0:
        return segurar(motivos + [f"não consegui listar os arquivos ({saida[:120]})"])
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
            if nome == "estrategia/calendario.json":
                continue
            code, saida = gh("api", f"repos/{REPO}/contents/{nome}?ref={SHA}", "--jq", ".content")
            if code != 0:
                motivos.append(f"não consegui ler `{nome}`")
                continue
            tmp = Path(tempfile.mkdtemp()) / Path(nome).name
            tmp.write_bytes(base64.b64decode(saida))
            if nome.startswith("estrategia/roteiros/"):
                _, erros = validar.validar_roteiro(tmp, Path(nome).name)
            else:
                erros = validar.validar_nota(tmp)
            motivos += [f"`{nome}`: {e}" for e in erros[:6]]
    if any(f["filename"] == "estrategia/calendario.json" for f in arquivos) and not motivos:
        code, saida = gh("api", f"repos/{REPO}/contents/estrategia/calendario.json?ref={SHA}", "--jq", ".content")
        if code != 0:
            motivos.append("não consegui ler o calendário do PR")
        else:
            tmp = Path(tempfile.mkdtemp()) / "calendario.json"
            tmp.write_bytes(base64.b64decode(saida))
            erros = validar.validar(tmp)
            motivos += [f"calendário: {e}" for e in erros[:8]]
    if motivos:
        return segurar(motivos)
    code, saida = gh("pr", "merge", PR, "--repo", REPO, "--squash", "--delete-branch", "--match-head-commit", SHA)
    if code != 0:
        return segurar([f"a mescla falhou ({saida[:200]})"])
    comentar("Mesclado automaticamente: só dados permitidos, calendário válido, ramo `muse/`. O agente usa o calendário já na próxima publicação.")
    print("MESCLADO")


main()
