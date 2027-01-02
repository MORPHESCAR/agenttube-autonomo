"""Apresentador do vídeo longo (decisão do proprietário, 01/01/2027: só no longo, nunca no Short nem no Reel).

Abertura falada em tela cheia e aparições em silêncio no canto direito em alguns trechos. O final é o de sempre, sem ele.
Os clipes ficam na pasta AVATAR_PASTA. Sem eles, ou se algo falhar, o vídeo sai como sempre saiu."""
import os
import re
import subprocess
from pathlib import Path

import legendas

LARGURA, ALTURA, X, Y = 640, 480, 1275, 600
RESERVA_DIREITA = 620          # espaço que a legenda deixa livre quando ele está na tela
EM_SILENCIO = ("sereno", "sorriso", "compassivo")
FALAS = {
    "abertura": [(.25, .44, "Meus"), (.45, 1.37, "amigos!"), (1.57, 1.78, "Hoje"), (1.81, 1.93, "eu"), (1.97, 2.26, "quero"),
                 (2.29, 2.66, "propor"), (2.69, 2.90, "uma"), (2.93, 3.51, "reflexão.")],
    "ansiedade": [(0.42, 0.67, "Olá,"), (0.69, 1.01, "meus"), (1.03, 1.49, "amigos."), (1.86, 2.32, "Respira"), (2.34, 2.49, "um"),
                  (2.51, 2.85, "pouco."), (3.33, 3.56, "Tem"), (3.58, 3.8, "uma"), (3.82, 4.3, "palavra"), (4.32, 4.48, "da"),
                  (4.5, 4.91, "Bíblia"), (4.93, 5.22, "para"), (5.24, 5.35, "o"), (5.37, 5.59, "seu"), (5.61, 6.09, "coração"),
                  (6.11, 6.58, "agitado.")],
    "culpa": [(0.39, 0.61, "Olá,"), (0.64, 0.92, "meus"), (0.94, 1.35, "amigos."), (1.78, 1.93, "Se"), (1.95, 2.04, "a"),
              (2.06, 2.38, "culpa"), (2.4, 2.61, "tem"), (2.63, 3.01, "pesado"), (3.03, 3.18, "em"), (3.2, 3.46, "você,"),
              (3.61, 3.85, "fica"), (3.87, 4.21, "comigo."), (4.55, 4.76, "Deus"), (4.78, 5.03, "ainda"), (5.05, 5.21, "não"),
              (5.23, 5.63, "terminou"), (5.65, 5.72, "a"), (5.74, 5.9, "sua"), (5.92, 6.31, "história.")],
}
# Abertura própria de cada tema, escolhida pelo título do vídeo; vale a primeira que combinar. Tema sem clipe usa a "abertura".
# Para ligar um tema novo: o clipe em avatar/<nome>.mp4, os tempos da fala em FALAS e as palavras do título aqui.
TEMAS = {
    "ansiedade": re.compile(r"ansied|ansios|preocupa|acalm|mente (?:agitada|acelerada|inquieta)|coração (?:agitado|inquieto|aflito)", re.I),
    "culpa": re.compile(r"\bculpa|remorso|arrependid|condenad|se cobrando|se perdoar", re.I),
}
DOR = re.compile(r"\b(dor|dores|medo|luto|culpa|vergonha|chor\w+|lágrimas?|solid\w+|sozinh\w+|ansied\w+|cans\w+|sofr\w+|ferid\w+|angústia|"
                 r"trist\w+|perd\w+|fracass\w+|abandon\w+)\b", re.I)
ALEGRIA = re.compile(r"\b(graça|esperança|paz|alegria|amor|perdão|recome\w+|descans\w+|vitória|abraç\w+|gratidão|promessa)\b", re.I)
DIRETO = re.compile(r"\b(você|seu|sua|seus|suas|hoje)\b|\?", re.I)


def pasta():
    return Path(os.getenv("AVATAR_PASTA") or Path(__file__).resolve().parent / "avatar")


def pronto():
    return all((pasta() / f"{n}.mp4").is_file() for n in (*EM_SILENCIO, "abertura"))


def abertura_do_tema(titulo):
    """Nome do clipe de abertura que combina com o título do vídeo."""
    for nome, palavras in TEMAS.items():
        if nome in FALAS and palavras.search(titulo or "") and (pasta() / f"{nome}.mp4").is_file():
            return nome
    return "abertura"


def expressao(texto):
    if DOR.search(texto):
        return "compassivo"
    return "sorriso" if ALEGRIA.search(texto) else "sereno"


def momentos(trechos, parte=0.28, distancia=3):
    """Em quais trechos ele aparece: {posição: (clipe, segundo em que o clipe começa)}. Prefere os que falam com quem assiste."""
    vagas, escolhidos = max(1, round(len(trechos) * parte)), []
    notas = sorted(((-len(DIRETO.findall(t)), i) for i, t in enumerate(trechos) if i >= 1), key=lambda n: (0 if n[0] else 1, n[1]))
    for _, i in notas:
        if len(escolhidos) >= vagas:
            break
        if all(abs(i - j) >= distancia for j in escolhidos):
            escolhidos.append(i)
    return {i: expressao(trechos[i]) for i in sorted(escolhidos)}


def filtro(entrada, dur):
    """Filtro do ffmpeg: recorta o fundo do clipe e faz ele entrar e sair de leve. Espera [fundo] e devolve [com_avatar]."""
    return (f"[{entrada}:v]fps=30,split[ava][avb];[ava]crop=960:720:0:0,scale={LARGURA}:{ALTURA}:flags=lanczos[avi];"
            f"[avb]crop=960:720:0:720,scale={LARGURA}:{ALTURA},format=gray[avm];"
            f"[avi][avm]alphamerge,fade=t=in:st=0:d=0.3:alpha=1,fade=t=out:st={max(0.3, dur - 0.3):.2f}:d=0.3:alpha=1[avf];"
            f"[fundo][avf]overlay=x={X}:y='{Y}+50*pow(1-min(1,t/0.4),2)':eval=frame:shortest=0[com_avatar]")


def parte_falada(nome, destino):
    """Abertura em tela cheia, com a legenda do canal e o volume da narração. Devolve o arquivo, ou None."""
    try:
        origem = pasta() / f"{nome}.mp4"
        chave = str(destino) + ".fala"
        legendas.TEMPOS[chave] = FALAS[nome]
        ass = Path(str(destino) + ".ass")
        legendas.ass(chave, ass, (1920, 1080))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem), "-filter_complex",
                        f"[0:v]scale=1920:1080:flags=lanczos,fps=30,setsar=1,{legendas.filtro(ass)},format=yuv420p[v];"
                        "[0:a]loudnorm=I=-20:TP=-2:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]",
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                        str(destino)], check=True, timeout=300)
        return destino
    except Exception as e:
        print(f"::warning::{nome.capitalize()} do apresentador ficou de fora ({str(e)[:150]}).", flush=True)
        return None
