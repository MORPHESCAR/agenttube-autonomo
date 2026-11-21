from pathlib import Path
import zipfile, shutil, py_compile, os, textwrap

root = Path("/mnt/data/Mentes_Inspiradoras_GitHub_Corrigido")
if root.exists():
    shutil.rmtree(root)
root.mkdir(parents=True)

# Reuse the previously generated, complete production engine.
prev = Path("/mnt/data/mentes_inspiradoras_4")
studio_src = prev / "studio_base.py"
if not studio_src.exists():
    raise FileNotFoundError(studio_src)
shutil.copy2(studio_src, root / "studio_base.py")

agent = r'''"""
Entrada para GitHub Actions: executa UMA produção por chamada.

Não usa /mnt/data. Todos os caminhos são relativos ao diretório deste arquivo,
que é o diretório do repositório no runner do GitHub Actions.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv

# Diretório absoluto do repositório, independente do diretório atual do runner.
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)
sys.path.insert(0, str(BASE_DIR))

# Pastas locais do projeto: parents=True cria também qualquer diretório-pai.
WORK_DIR = BASE_DIR / "mentes_inspiradoras_4"
TEMP_DIR = BASE_DIR / "temp_build"
LOG_DIR = BASE_DIR / "logs"

for directory in (WORK_DIR, TEMP_DIR, LOG_DIR):
    directory.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")

# Restaura credenciais a partir dos GitHub Secrets, se os arquivos ainda não existirem.
# GOOGLE_CLIENT_SECRETS_JSON e GOOGLE_TOKEN_JSON devem conter o JSON completo.
def restaurar_credencial(nome_env: str, destino: Path) -> None:
    conteudo = os.getenv(nome_env)
    if conteudo and not destino.exists():
        destino.write_text(conteudo, encoding="utf-8")
        try:
            destino.chmod(0o600)
        except OSError:
            pass

restaurar_credencial("GOOGLE_CLIENT_SECRETS_JSON", BASE_DIR / "client_secrets.json")
restaurar_credencial("GOOGLE_TOKEN_JSON", BASE_DIR / "token.json")

logger = logging.getLogger("agente_autonomo")
logger.setLevel(logging.INFO)
handler = RotatingFileHandler(
    LOG_DIR / "agente_autonomo.log",
    maxBytes=3_000_000,
    backupCount=3,
    encoding="utf-8",
)
handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
if not logger.handlers:
    logger.addHandler(handler)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(console)

def main() -> int:
    try:
        # Verificação antecipada para evitar falha
