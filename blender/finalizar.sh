#!/usr/bin/env bash
# Transforma a sequência de quadros do Blender em um loop sem emenda, no tamanho final.
# Uso: blender/finalizar.sh <pasta_com_q_0001.png> <saida.mp4> <largura> <altura>
set -euo pipefail
quadros="$1"; saida="$2"; L="$3"; A="$4"
# 12 quadros por segundo renderizados -> 30 por segundo (mistura quadros vizinhos), tamanho final
# e fechamento do loop: o final (8,5s a 10s) se dissolve no começo (0 a 1,5s), sem corte visível.
ffmpeg -y -loglevel error -framerate 12 -i "$quadros/q_%04d.png" -filter_complex "
[0:v]framerate=fps=30,scale=${L}:${A}:flags=lanczos,format=yuv420p,split=3[a][b][c];
[a]trim=0:1.5,setpts=PTS-STARTPTS[cabeca];
[b]trim=8.5:10,setpts=PTS-STARTPTS[cauda];
[c]trim=1.5:8.5,setpts=PTS-STARTPTS[meio];
[cauda][cabeca]xfade=transition=fade:duration=1.5:offset=0[mistura];
[mistura][meio]concat=n=2:v=1:a=0[v]" -map "[v]" -an \
  -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -movflags +faststart "$saida"
