"""Cenas 3D feitas no Blender (pasta cenas3d/), usadas como fundo de alguns trechos dos vídeos.

Os arquivos são loops sem som: <cena>_h.mp4 (horizontal, 1920x1080) e <cena>_v.mp4 (vertical,
1080x1920). Eles são renderizados uma vez pelo fluxo "Renderizar cenas 3D" e ficam no repositório.
O agente usa uma cena 3D em um de cada QUATRO trechos, sem passar pelo revisor (o revisor avalia
fotos naturais e reprovaria um fundo estilizado).
"""
import datetime
import hashlib
import os
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "cenas3d"
# Liga o uso das cenas. Fica para depois do experimento (que termina em 02/01/2027), para os
# números do "antes e depois" não misturarem duas mudanças. Para ligar antes: CENAS_3D=1.
ATIVAR_A_PARTIR_DE = datetime.date(2027, 1, 3)
A_CADA = 4          # um trecho em cada quatro
POSICAO = 3         # o 4º, 8º, 12º... trecho


def ativo(hoje=None):
    if os.environ.get("CENAS_3D") == "0":
        return False
    if os.environ.get("CENAS_3D") == "1":
        return True
    return (hoje or datetime.date.today()) >= ATIVAR_A_PARTIR_DE


def disponiveis(vertical=False):
    sufixo = "_v.mp4" if vertical else "_h.mp4"
    return sorted(PASTA.glob(f"*{sufixo}")) if PASTA.exists() else []


def escolher(indice, titulo, vertical=False):
    """Devolve o arquivo da cena 3D para este trecho, ou None se o trecho fica com imagem comum."""
    if not ativo() or indice % A_CADA != POSICAO:
        return None
    lista = disponiveis(vertical)
    if not lista:
        return None
    base = int(hashlib.sha1(titulo.encode("utf-8")).hexdigest(), 16)
    return lista[(base + indice // A_CADA) % len(lista)]
