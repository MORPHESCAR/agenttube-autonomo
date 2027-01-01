"""Amostra de narração (ramo de teste, nunca vai para a main): gera só a voz e os tempos das palavras. Não publica nada."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agente_autonomo as ag, legendas
T = ["É noite, a casa está quieta, mas a sua cabeça não para.",
     "O aluguel, o cartão, o mercado que subiu, o remédio, a parcela que vence.",
     "E amanhã, como vai ser?",
     "Jesus diz: olhai para as aves do céu, que não semeiam, nem colhem, nem ajuntam em celeiros; e vosso Pai celestial as alimenta.",
     "A ansiedade promete controle, mas entrega só cansaço.",
     "Basta a cada dia o seu próprio mal.",
     "Deus entrega graça para hoje; amanhã, Ele estará lá também."]
S = ag.SAIDA; S.mkdir(exist_ok=True); out = []; cmd = []; fil = ""
for i, t in enumerate(T):
    a = S / f"v{i}.mp3"; ag.narrar(t, a, muse=True)
    out.append({"texto": t, "dur": ag.duracao_audio(a), "palavras": legendas.TEMPOS.get(str(a), [])}); cmd += ["-i", str(a)]
    fil += f"[{i}:a]aresample=48000,apad=pad_dur=1,atrim=0:{out[-1]['dur'] + 1:.4f}[a{i}];"
fil += "".join(f"[a{i}]" for i in range(len(T))) + f"concat=n={len(T)}:v=0:a=1[o]"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd, "-filter_complex", fil, "-map", "[o]", "-c:a", "aac", "-b:a", "256k", str(S / "short_final.mp4")], check=True)
(S / "resultado.md").write_text(json.dumps({"voz": ag.VOZ_MUSE, "t": out}, ensure_ascii=False), encoding="utf-8")
print("RESULTADO", json.dumps({"voz": ag.VOZ_MUSE, "t": out}, ensure_ascii=False))
