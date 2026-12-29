"""Grava as falas dos 15 agentes do escritório virtual com vozes neurais do Azure (só este ramo; não publica nada)."""
import json, os, re, struct, subprocess, sys, time
from html import escape
from pathlib import Path
import numpy as np
import azure.cognitiveservices.speech as sdk

chave, regiao = os.environ["AZURE_SPEECH_KEY"].strip(), os.environ["AZURE_SPEECH_REGION"].strip()
F = json.loads(Path("escritorio_virtual/falas.json").read_text(encoding="utf-8")); S = Path("saida_vozes"); S.mkdir(exist_ok=True)
def cfg():
    c = sdk.SpeechConfig(subscription=chave, region=regiao); c.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Raw24Khz16BitMonoPcm); return c
lst = sdk.SpeechSynthesizer(speech_config=cfg(), audio_config=None).get_voices_async("pt-BR").get()
tem = [v.short_name for v in (lst.voices or [])]
print("::notice title=vozes::" + " ".join(n.replace("pt-BR-", "") for n in tem))
# agente: (preferências, velocidade %, tom %)
V = {0: (["MacerioMultilingualNeural", "AntonioNeural"], 0, 0), 1: (["FabioNeural"], -1, -2), 2: (["JulioNeural"], -7, 0), 3: (["NicolauNeural"], 5, 2), 4: (["HumbertoNeural"], 5, 4),
     5: (["ElzaNeural", "YaraNeural"], -7, -5), 6: (["ValerioNeural"], 0, -5), 7: (["BrendaNeural"], 1, -1), 8: (["DonatoNeural"], -5, 1), 9: (["AntonioNeural"], -5, -13),
     10: (["FranciscaNeural"], -2, -2), 11: (["AntonioNeural"], -4, 0), 12: (["GiovannaNeural", "LeilaNeural"], 5, 3), 13: (["ThalitaMultilingualNeural", "ThalitaNeural"], 0, 0), 14: (["ManuelaNeural"], 1, 0)}
EMO = {"alegria": (3, 3), "animacao": (9, 6), "orgulho": (-1, 0), "tristeza": (-10, -5), "raiva": (6, -2), "dor": (-5, 2), "sono": (-14, -5), "preguica": (-11, -4), "vergonha": (-3, 3)}
SR = 24000; so = [int(x) for x in os.environ.get("SO", "").split(",") if x]; idx = {}; bins = []; pos = 0; rel = []; gastos = 0

def lote(voz, itens, vel, tom):
    corpo = "".join(f'<bookmark mark="{k}"/><prosody rate="{vel + EMO.get(e, (0, 0))[0]:+d}%" pitch="{tom + EMO.get(e, (0, 0))[1]:+d}%"><s>{escape(t)}</s></prosody><break time="650ms"/>' for k, (_, t, e) in enumerate(itens))
    ssml = f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="pt-BR"><voice name="{voz}"><lang xml:lang="pt-BR">{corpo}</lang></voice></speak>'
    if "Multilingual" not in voz: ssml = ssml.replace('<lang xml:lang="pt-BR">', "").replace("</lang>", "")
    for tent in range(3):
        s = sdk.SpeechSynthesizer(speech_config=cfg(), audio_config=None); m = []
        s.bookmark_reached.connect(lambda ev: m.append((ev.text, ev.audio_offset / 1e7)))
        r = s.speak_ssml_async(ssml).get()
        if r.reason == sdk.ResultReason.SynthesizingAudioCompleted and len(m) >= len(itens):
            a = np.frombuffer(r.audio_data, dtype=np.int16).astype(np.float32) / 32768; return a, [x[1] for x in m[:len(itens)]] + [len(a) / SR]
        d = getattr(r, "cancellation_details", None); msg = str(getattr(d, "error_details", r.reason))[:300]; print("tentativa", tent, voz, len(m), msg, flush=True)
        if "quota" in msg.lower(): print(f"::error title=cota::{msg}"); sys.exit(3)
        time.sleep(15 * (tent + 1))
    raise SystemExit(f"falhou {voz}")

def cortar(a):
    """tira o silêncio das pontas"""
    n = SR // 100; e = np.sqrt(np.convolve(a * a, np.ones(n) / n, "same") + 1e-12); q = np.where(e > 0.004)[0]
    if not len(q): return a[:0]
    return a[max(0, q[0] - int(.03 * SR)): min(len(a), q[-1] + int(.07 * SR))]

for i in range(15):
    if so and i not in so: continue
    pref, vel, tom = V[i]; voz = next(("pt-BR-" + p for p in pref if "pt-BR-" + p in tem), None)
    if not voz: print(f"::error::sem voz para {i}: {pref}"); sys.exit(2)
    itens = F[str(i)]; clips = []
    for k in range(0, len(itens), 28):
        L = itens[k:k + 28]; a, m = lote(voz, L, vel, tom); gastos += sum(len(x[1]) for x in L)
        for j, it in enumerate(L): clips.append((it[0], cortar(a[int(m[j] * SR): int(m[j + 1] * SR)])))
        time.sleep(3.2)
    tudo = np.concatenate([c for _, c in clips]); viva = tudo[np.abs(tudo) > .01]; g = .105 / max(1e-4, float(np.sqrt(np.mean(viva ** 2))))
    # altura média da voz (autocorrelação), só para conferência
    f0 = []
    for q in range(0, len(tudo) - 1200, SR // 4):
        w = tudo[q:q + 1200] * np.hanning(1200)
        if np.sqrt(np.mean(w * w)) < .03: continue
        ac = np.correlate(w, w, "full")[1199:]; p = 60 + int(np.argmax(ac[60:340]))
        if ac[p] > .45 * ac[0]: f0.append(SR / p)
    d = {}; vaz = 0; amostra = []
    for t, c in clips:
        if len(c) < SR * .15: vaz += 1; continue
        c = np.clip(c * g, -.97, .97); r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1", "-c:a", "libopus", "-b:a", "14k", "-application", "voip", "-frame_duration", "60", "-f", "ogg", "-"], input=(c * 32767).astype("<i2").tobytes(), capture_output=True, check=True).stdout
        d[t] = [pos, len(r)]; bins.append(r); pos += len(r)
    idx[i] = d; seg = len(tudo) / SR; rel.append([i, voz, len(d), vaz, round(seg), round(float(np.median(f0)) if f0 else 0), round(g, 2)]); print(rel[-1], flush=True)
    am = np.concatenate([np.concatenate([c * g, np.zeros(SR // 2)]) for _, c in clips[95:103] + clips[150:156]]); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-b:a", "64k", str(S / f"amostra_{i:02}.mp3")], input=(np.clip(am, -.97, .97) * 32767).astype("<i2").tobytes(), check=True)
    (S / f"amostra_{i:02}.txt").write_text(" ".join(F[str(i)][k][1] for k in list(range(95, 103)) + list(range(150, 156))), encoding="utf-8")
(S / "vozes.bin").write_bytes(b"".join(bins)); (S / "vozes.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8"); (S / "relatorio.json").write_text(json.dumps(rel), encoding="utf-8")
print(f"::notice title=resultado::{pos/1e6:.2f} MB, {gastos} caracteres"); print("::notice title=resumo::" + " | ".join(f"{r[0]} {r[1][6:]} n{r[2]} vazias{r[3]} {r[4]}s {r[5]}Hz" for r in rel))
