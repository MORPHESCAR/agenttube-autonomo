"""Escolhe uma faixa por clima e mistura no video final com ffmpeg.

Uso no agente_autonomo.py, logo antes de publicar:

    from musica import clima_do_tema, escolher_musica, misturar_musica

    faixa = escolher_musica(clima_do_tema(m["titulo"]))
    if faixa and misturar_musica(video, faixa, "video_final.mp4"):
        video = "video_final.mp4"

Se algo falhar, devolve False e o video segue sem musica (nunca derruba a publicacao).
"""
import glob
import os
import random
import subprocess
import unicodedata

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "musicas")
VOLUME = 0.14  # musica a ~14% da narracao

PALAVRAS = [
    ("salvacao", ["salva", "cruz", "cristo", "jesus", "graca", "perdao", "redenc", "evangelho"]),
    ("reflexao", ["arrepend", "pecado", "reflex", "silencio", "consciencia", "caminho"]),
    ("oracao", ["orar", "oracao", "paz", "descanso", "quietude", "confiar"]),
    ("louvor", ["louvor", "gratidao", "agradec", "alegria", "adora"]),
    ("vitoria", ["vitoria", "forca", "coragem", "superar", "perseve", "guerra", "fe "]),
    ("esperanca", ["esperanca", "consolo", "ansiedade", "medo", "afli", "dor", "cura"]),
]


def _sem_acento(texto):
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )


def clima_do_tema(texto):
    t = _sem_acento(texto) + " "
    for clima, chaves in PALAVRAS:
        if any(c in t for c in chaves):
            return clima
    return "esperanca"


def escolher_musica(clima):
    faixas = glob.glob(os.path.join(PASTA, clima, "*.mp3"))
    if not faixas:
        faixas = glob.glob(os.path.join(PASTA, "*", "*.mp3"))
    return random.choice(faixas) if faixas else None


def _duracao(arquivo):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", arquivo],
        capture_output=True, text=True,
    )
    return float(r.stdout.strip())


def misturar_musica(video_entrada, musica, video_saida, volume=VOLUME):
    try:
        d = _duracao(video_entrada)
        fim = max(d - 3, 0)
        # Soma direta (sem amix) para a narracao manter exatamente o mesmo nivel.
        filtro = (
            "[0:a]aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0[a0];"
            f"[1:a]aformat=channel_layouts=stereo,volume={volume},atrim=duration={d:.2f},"
            f"afade=t=in:st=0:d=2,afade=t=out:st={fim:.2f}:d=3[a1];"
            "[a0][a1]amerge=inputs=2,pan=stereo|c0=c0+c2|c1=c1+c3,"
            "alimiter=limit=0.95:level=disabled[a]"
        )
        cmd = [
            "ffmpeg", "-y", "-i", video_entrada, "-stream_loop", "-1", "-i", musica,
            "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{d:.2f}", video_saida,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("Falha ao misturar musica:", r.stderr[-500:])
            return False
        return os.path.exists(video_saida) and os.path.getsize(video_saida) > 0
    except Exception as e:
        print("Falha ao misturar musica:", e)
        return False
