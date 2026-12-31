"""Escolhe uma faixa da sua playlist e mistura no video final com ffmpeg.

Usa somente as musicas da pasta `musicas/Worship` do repositorio (mp3, m4a, wav, ogg, flac, aac
ou opus) que estejam registradas em `musicas/creditos.json`, com licenca e origem. Faixa sem registro
nao toca: foi assim que duas musicas sem permissao comprovada foram parar nos videos ate 31/12/2026.

Uso no agente_autonomo.py (as chamadas atuais continuam funcionando):

    faixa = escolher_musica(clima_do_tema(m["titulo"]))
    if faixa and misturar_musica(video, faixa, saida_musica):
        video = saida_musica

Se algo falhar, devolve False e o video segue sem musica (nunca derruba a publicacao).
"""
import json
import os
import random
import subprocess
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
PLAYLIST = BASE / "musicas" / "Worship"   # so as faixas desta pasta sao usadas
CREDITOS = BASE / "musicas" / "creditos.json"
EXTENSOES = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac"}

VOLUME = 0.18       # musica em relacao a narracao. Mais baixo = 0.10, mais alto = 0.18
NIVEL_MUSICA = -20  # todas as faixas sao igualadas a este nivel (LUFS) antes do VOLUME
LIMITE_LOOP = 60    # faixa com esta duracao (s) ou menos repete ate o fim do video

_ULTIMA = None      # evita repetir a mesma faixa no video e no Short da mesma execucao

# Mantido para o agente continuar funcionando: com playlist unica o clima nao e usado.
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


def _faixas(pasta):
    if not pasta.is_dir():
        return []
    return sorted(p for p in pasta.rglob("*") if p.is_file() and p.suffix.lower() in EXTENSOES)


def _registro():
    try:
        return {k: v for k, v in json.loads(CREDITOS.read_text(encoding="utf-8")).items()
                if isinstance(v, dict) and v.get("licenca") and v.get("autor")}
    except Exception as e:
        print(f"::warning::Nao consegui ler {CREDITOS.name} ({type(e).__name__}): o video sai sem musica.")
        return {}


def _liberadas(hoje=None):
    """Faixas com licenca registrada e dentro do periodo de uso (datas de Brasilia)."""
    hoje = hoje or os.getenv("DATA_EDITORIAL") or datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    reg = _registro()
    return [f for f in _faixas(PLAYLIST) if f.name in reg
            and str(reg[f.name].get("de") or "") <= hoje and hoje < str(reg[f.name].get("ate") or "9999")]


def _marca_credito(video):
    return Path(f"{video}.credito.txt")


def credito_do_video(video):
    """Linha de credito que a licenca da musica deste video exige na descricao, ou texto vazio.
    Fica gravada ao lado do video por misturar_musica, entao so existe se a musica entrou mesmo."""
    try:
        return _marca_credito(video).read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return ""


def escolher_musica(clima=None):
    global _ULTIMA
    faixas = _liberadas()
    if not faixas:
        print(f"::warning::Nenhuma musica com licenca registrada em {PLAYLIST.name}: o video sai sem fundo musical.")
        return None
    opcoes = [f for f in faixas if f != _ULTIMA] or faixas
    _ULTIMA = random.choice(opcoes)
    print(f"Musica escolhida: {_ULTIMA.name}")
    return str(_ULTIMA)


def _duracao(arquivo):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(arquivo)],
        capture_output=True, text=True,
    )
    return float(r.stdout.strip())


def misturar_musica(video_entrada, musica, video_saida, volume=VOLUME):
    try:
        d = _duracao(video_entrada)
        try:
            curta = _duracao(musica) <= LIMITE_LOOP + 1  # +1 s: mp3 mede um pouco a mais
            fim_musica = d if curta else min(d, _duracao(musica))
        except Exception:  # nao deu para medir a faixa: trata como curta (repete)
            curta, fim_musica = True, d
        fim = max(fim_musica - 3, 0)
        # Faixa curta repete ate o fim do video; faixa longa toca uma vez so. Se a faixa longa
        # acabar antes do video, ela some com fade e o resto fica so com a narracao.
        entrada = ["-stream_loop", "-1"] if curta else []
        completar = "" if curta else "apad,"
        # Soma direta (sem amix) para a narracao manter exatamente o mesmo nivel.
        # Tudo a 44,1 kHz, e a musica e igualada em loudness antes de aplicar o volume.
        fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"
        filtro = (
            "[0:a]aresample=44100,aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0,"
            f"{fmt}[a0];"
            "[1:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"loudnorm=I={NIVEL_MUSICA}:TP=-2:LRA=11,aresample=44100,"
            f"volume={volume},"
            f"afade=t=in:st=0:d=2,afade=t=out:st={fim:.2f}:d=3,{completar}"
            f"atrim=duration={d:.2f},{fmt}[a1];"
            "[a0][a1]amerge=inputs=2,pan=stereo|c0=c0+c2|c1=c1+c3,"
            "alimiter=limit=0.95:level=disabled[a]"
        )
        cmd = [
            "ffmpeg", "-y", "-i", str(video_entrada), *entrada, "-i", str(musica),
            "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{d:.2f}", str(video_saida),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print("Falha ao misturar musica:", r.stderr[-500:])
            return False
        saida = Path(video_saida)
        if not (saida.exists() and saida.stat().st_size > 0):
            return False
        try:
            _marca_credito(video_saida).write_text(
                str(_registro().get(Path(musica).name, {}).get("credito") or ""), encoding="utf-8")
        except OSError as e:           # sem o credito guardado, o video com musica nao pode ser usado por ninguem
            print("Falha ao guardar o credito da musica:", e)
            saida.unlink(missing_ok=True)
            return False
        return True
    except Exception as e:
        print("Falha ao misturar musica:", e)
        return False
