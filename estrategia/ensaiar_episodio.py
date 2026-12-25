"""Ensaio de um pacote de episódio: confere, monta o vídeo completo e o Short e para aí. Nada é publicado: o fluxo
testar_episodio.yml não recebe nenhuma credencial do YouTube.

python estrategia/ensaiar_episodio.py RAMO     ensaia o pacote que está no ramo (ensaio/...)
python estrategia/ensaiar_episodio.py --imagens  igual ao de baixo, só com as imagens: o agente narra
python estrategia/ensaiar_episodio.py          cria um pacote de exemplo em base64, partido como o Muse enviaria, e ensaia
O resultado fica em saida/resultado.md. Sai com erro se o pacote não montar.
"""
import asyncio
import base64
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
import episodio  # noqa: E402

SAIDA = BASE / "saida"
DIA_EXEMPLO = "2026-01-01"      # data passada: mesmo por engano, nunca seria escolhida para publicar


def git(*a):
    return subprocess.run(["git", *a], cwd=BASE, capture_output=True, text=True, check=True).stdout


def do_ramo(ramo):
    """Traz do ramo só a pasta do episódio novo ou alterado. Nenhum código do ramo é usado."""
    if not re.fullmatch(r"ensaio/[A-Za-z0-9_\-./]{1,100}", ramo) or ".." in ramo:
        raise ValueError("o ramo precisa começar com ensaio/")
    git("fetch", "-q", "--depth", "1", "origin", f"refs/heads/{ramo}")
    def pastas(ref):
        return {l.split("\t")[1]: l.split()[2] for l in git("ls-tree", ref, "episodios/").splitlines() if l.split()[1] == "tree"}
    sha = git("rev-parse", "FETCH_HEAD").strip()
    atuais = pastas("HEAD")
    novas = [p for p, h in pastas(sha).items() if atuais.get(p) != h]
    if len(novas) != 1:
        raise ValueError(f"o ramo precisa trazer um episódio por ensaio (encontrei {len(novas)})")
    linhas = [l.split(None, 4) for l in git("ls-tree", "-r", "-l", sha, novas[0] + "/").splitlines()]
    if any(l[0] != "100644" for l in linhas) or sum(int(l[3]) for l in linhas) > episodio.MAX_MB_ENVIO * 1048576:
        raise ValueError("pacote grande demais ou com tipo de arquivo não permitido")
    shutil.rmtree(BASE / "episodios")
    pacote = subprocess.run(["git", "archive", sha, novas[0]], cwd=BASE, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(BASE)], input=pacote, check=True)
    return BASE / novas[0]


async def _falar(texto, arquivo):
    import edge_tts
    falas = []
    with open(arquivo, "wb") as f:
        async for c in edge_tts.Communicate(texto, "pt-BR-AntonioNeural").stream():
            if c["type"] == "audio":
                f.write(c["data"])
            elif c["type"] in ("WordBoundary", "SentenceBoundary"):
                falas.append((c["offset"] / 1e7, (c["offset"] + c["duration"]) / 1e7, c["text"]))
    return falas


def _srt(falas):
    def t(s):
        return f"{int(s // 3600):02}:{int(s // 60 % 60):02}:{int(s % 60):02},{int(s % 1 * 1000):03}"
    return "\n\n".join(f"{n}\n{t(a)} --> {t(b)}\n{x}" for n, (a, b, x) in enumerate(falas, 1)) + "\n"


def em_base64(pasta, maximo=400_000):
    """Troca cada mp3/jpg/png do pacote pelo texto em base64, em partes, e anota o sha256 dos originais."""
    dados = json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))
    dados["sha256"] = {}
    for f in sorted(p for p in pasta.rglob("*") if p.suffix in (".mp3", ".jpg", ".jpeg", ".png")):
        bruto = f.read_bytes()
        dados["sha256"][f.relative_to(pasta).as_posix()] = hashlib.sha256(bruto).hexdigest()
        texto = base64.b64encode(bruto).decode()
        partes = [texto[i:i + maximo] for i in range(0, len(texto), maximo)]
        for n, p in enumerate(partes, 1):
            nome = f"{f.name}.b64" if len(partes) == 1 else f"{f.name}.{n:02}.b64"
            (f.parent / nome).write_text(p + "\n", encoding="ascii")
        f.unlink()
    (pasta / "episodio.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def de_exemplo(so_imagens=False):
    from PIL import Image
    origem = next(p for p in sorted((BASE / "episodios").iterdir()) if p.is_dir())
    base, erros = episodio.conferir(origem)
    if erros:
        raise ValueError("; ".join(erros))
    pasta = BASE / "episodios" / f"{DIA_EXEMPLO}-ensaio"
    (pasta / "cenas").mkdir(parents=True)
    shutil.copy(origem / "roteiro.md", pasta / "roteiro.md")
    (pasta / "episodio.json").write_text(json.dumps({
        "schema": 1, "id": pasta.name, "publicar_em": f"{DIA_EXEMPLO}T22:00:00-03:00", "base_biblica": [base["referencia"]],
        "longo": {"titulo": "Ensaio de recebimento de áudio e imagem"}, "short": {"titulo": "Ensaio de recebimento"}},
        ensure_ascii=False), encoding="utf-8")
    fotos = sorted(p for p in (BASE / "docs").rglob("*.jpg") if p.stat().st_size > 40_000)
    random.Random(1).shuffle(fotos)
    nomes = []
    for foto in fotos:
        with Image.open(foto) as im:
            if min(im.size) < 600:
                continue
            nome = f"{len(nomes) + 1:03}.jpg"
            esc = max(1216 / im.width, 704 / im.height)
            im = im.convert("RGB").resize((round(im.width * esc), round(im.height * esc)))
            x, y = (im.width - 1216) // 2, (im.height - 704) // 2
            im.crop((x, y, x + 1216, y + 704)).save(pasta / "cenas" / nome, quality=92)      # o tamanho que o Muse gera
        nomes.append(nome)
        if len(nomes) == 12:
            break
    if so_imagens:      # uma imagem para cada marcação [cena: ...], menos a segunda: ali o agente tem de se virar sozinho
        total = episodio.imagens_por_paragrafo((pasta / "roteiro.md").read_text(encoding="utf-8"))[2]
        fotos = [(pasta / "cenas" / n).read_bytes() for n in nomes]
        for n in range(1, total + 1):
            (pasta / "cenas" / f"{n:03}.jpg").write_bytes(fotos[(n - 1) % len(fotos)])
        (pasta / "cenas" / "002.jpg").unlink()
        em_base64(pasta)
        return pasta
    curto = ""
    for frase in re.split(r"(?<=[.!?])\s+", " ".join(base["paragrafos"])):
        if len((curto + frase).split()) > 90:
            break
        curto += frase + " "
    quadro = {}
    for parte, texto in (("longo", "\n\n".join(base["paragrafos"])), ("short", curto.strip())):
        audio = pasta / f"narracao-{parte}.mp3"
        (pasta / f"legendas-{parte}.srt").write_text(_srt(asyncio.run(_falar(texto, audio))), encoding="utf-8")
        d = episodio.duracao(audio)
        n = max(2, round(d / 9))
        quadro[parte] = [{"inicio": round(d * i / n, 2), "fim": round(d * (i + 1) / n, 2), "cena": nomes[i % len(nomes)]} for i in range(n)]
    (pasta / "storyboard.json").write_text(json.dumps(quadro), encoding="utf-8")
    em_base64(pasta)
    return pasta


def ensaiar(pasta):
    ep, erros = episodio.conferir(pasta)
    if erros:
        return False, ["**O pacote não passou na conferência.**", *(f"- {e}" for e in erros)]
    linhas = [f"Pacote `{pasta.name}` conferido, sem erros."]
    if not ep["audio"] and not ep["imagens"]:
        return True, linhas + ["Ele não traz narração pronta: o agente narra com a voz Antonio e escolhe as cenas. Não há áudio nem imagem para ensaiar."]
    if ep["imagens"]:
        linhas.append(f"Sem narração: o agente narra. Há imagem para {len(ep['imagens'])} de {len(ep['paragrafos'])} parágrafos. "
                      "O ensaio não usa o revisor de imagens; na publicação, ele troca a que não servir.")
    # mesmo caminho da publicação real (do_turno, conferir, montar), no modo de teste e sem YouTube
    # O agente confere se há chave do Gemini antes de começar; o episódio pronto não a usa, então vai um valor sem uso.
    amb = {**os.environ, "DATA_EDITORIAL": ep["data"], "SERIE": ep["serie"], "GEMINI_API_KEY": "ensaio-sem-chave"}
    r = subprocess.run([sys.executable, "agente_autonomo.py", "--teste"], cwd=BASE, env=amb, capture_output=True, text=True)
    print(r.stdout[-6000:], r.stderr[-3000:])
    if r.returncode or not re.search(r"Modo teste: (episódio montado|vídeo gerado)", r.stdout) or (
            ep["imagens"] and "Imagens do Muse:" not in r.stdout):
        return False, linhas + ["**A montagem falhou.** Veja o registro da execução."]
    ok = True
    for nome, arquivo, tam in (("Vídeo completo", ("video_final.mp4", "completo.mp4"), (1920, 1080)),
                               ("Short", ("short_final.mp4", "short.mp4"), (1080, 1920))):
        f = next((SAIDA / a for a in arquivo if (SAIDA / a).is_file()), None)
        if not f:
            ok, _ = False, linhas.append(f"- {nome}: não foi gerado")
            continue
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json",
                                          str(f)], capture_output=True, text=True, check=True).stdout)["streams"]
        v = next(s for s in info if s["codec_type"] == "video")
        som = any(s["codec_type"] == "audio" for s in info)
        certo = (v["width"], v["height"]) == tam and som
        ok = ok and certo
        d = episodio.duracao(f)
        linhas.append(f"- {nome}: {int(d // 60)}min{int(d % 60):02}s, {v['width']}x{v['height']}, {'com' if som else 'SEM'} áudio{'' if certo else ' (ERRADO)'}")
        for i, p in enumerate((0.12, 0.4, 0.7, 0.98)):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{d * p:.2f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=-2:540",
                            str(SAIDA / f"quadro_{f.stem}_{i}.jpg")], check=True)
    return ok, linhas


if __name__ == "__main__":
    ramo = sys.argv[1] if len(sys.argv) > 1 else ""
    so_imagens = ramo == "--imagens"
    SAIDA.mkdir(exist_ok=True)
    try:
        ok, linhas = ensaiar(do_ramo(ramo) if ramo and not so_imagens else de_exemplo(so_imagens))
    except Exception as e:
        ok, linhas = False, [f"**O ensaio parou:** {type(e).__name__}: {str(e)[:300]}"]
    texto = "\n".join(["## Ensaio de episódio, sem publicar", "", *linhas, "", "Nada foi publicado."]).replace("@", "@\u200b")
    (SAIDA / "resultado.md").write_text(texto + "\n", encoding="utf-8")
    print(texto)
    sys.exit(0 if ok else 1)
