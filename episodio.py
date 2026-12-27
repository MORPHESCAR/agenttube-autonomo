"""Pacote de episódio do Muse: lê, confere e monta o vídeo completo e o Short que vão ao ar.

Pasta: episodios/AAAA-MM-DD-nome/ (o contrato completo está em estrategia/notas/pacote-de-episodio.md)
  episodio.json, roteiro.md            sempre
  narracao-longo.mp3, legendas-longo.srt, narracao-short.mp3, legendas-short.srt, storyboard.json, cenas/
                                       juntos, quando o Muse entrega a narração pronta
  narracao-final.mp3, miniatura.jpg    opcionais

O conector do Muse só envia texto. Por isso áudio e imagem também podem vir em base64: narracao-longo.mp3.b64, cenas/001.jpg.b64
ou em partes, narracao-longo.mp3.01.b64, .02.b64... O sha256 de cada arquivo original vai em episodio.json e é conferido aqui.

Sem áudio no pacote, o agente narra o roteiro com a voz do Azure e escolhe as cenas, como já faz.
Pacote ausente ou com erro nunca para o canal: o agente segue com o roteiro do dia ou com o Gemini.

python episodio.py PASTA     confere um pacote e lista os problemas (não publica nada)
"""
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTA = BASE / "episodios"
sys.path.insert(0, str(BASE / "estrategia"))
try:
    import validar  # noqa: E402
except ImportError:      # o teste do Diretor copia só os .py da raiz; sem o validador, nenhum pacote é aceito
    validar = None

BRASILIA = timezone(timedelta(hours=-3))
NOME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9\-]{1,60}$")
CENA = re.compile(r"^[A-Za-z0-9_\-]{1,60}\.(jpg|jpeg|png)$")
ARQUIVOS = {"episodio.json", "roteiro.md", "storyboard.json", "metadados.md", "miniatura.jpg", "narracao-longo.mp3",
            "narracao-short.mp3", "narracao-final.mp3", "legendas-longo.srt", "legendas-short.srt"}
AUDIO = ("narracao-longo.mp3", "narracao-short.mp3", "legendas-longo.srt", "legendas-short.srt", "storyboard.json")
MAX_MB = 40
MAX_MB_ENVIO = 56          # o mesmo pacote em base64 fica cerca de um terço maior
EM_TEXTO = re.compile(r"^((?:cenas/)?[A-Za-z0-9_\-]{1,60}\.(?:mp3|jpg|jpeg|png))(?:\.(\d{2}))?\.b64$")
DURACAO = {"longo": (120, 1500), "short": (12, 75)}
TAMANHO = {"longo": (1920, 1080), "short": (1080, 1920)}
SERIES = {"10h": "salvacao", "22h": "emocoes"}


def duracao(arquivo):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arquivo)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def ler_srt(texto):
    """[(início, fim, texto)] em segundos."""
    def seg(t):
        h, m, s = t.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    falas = []
    for bloco in re.split(r"\n\s*\n", texto.replace("\r", "").lstrip("\ufeff").strip()):
        linhas = bloco.strip().split("\n")
        i = next((n for n, l in enumerate(linhas) if "-->" in l), None)
        if i is None:
            continue
        a, b = re.findall(r"\d{1,2}:\d{2}:\d{2}[.,]\d{1,3}", linhas[i])[:2]
        fala = " ".join(re.sub(r"<[^>]+>|\{[^}]*\}", "", " ".join(linhas[i + 1:])).split())
        if fala:
            falas.append((seg(a), seg(b), fala))
    return falas


def palavras_do_srt(falas):
    """Reparte o tempo de cada fala entre as palavras dela, para usar a mesma legenda dos outros vídeos."""
    saida = []
    for a, b, fala in falas:
        ps = fala.split()
        total, t = sum(len(p) + 1 for p in ps), a
        for p in ps:
            passo = (b - a) * (len(p) + 1) / total
            saida.append((t, t + passo, p))
            t += passo
    return saida


def abrir_base64(pasta):
    """Se o pacote tem arquivos .b64, devolve uma cópia temporária dele com os arquivos originais. Sem .b64, devolve a própria pasta.
    Devolve (pasta, erros). Não altera a pasta recebida."""
    pasta = Path(pasta)
    if any(f.is_symlink() for f in pasta.rglob("*")):
        return pasta, []            # conferir() recusa logo adiante
    textos = sorted(f for f in pasta.rglob("*.b64") if f.is_file())
    if not textos:
        return pasta, []
    if sum(f.stat().st_size for f in textos) > MAX_MB_ENVIO * 1024 * 1024:
        return pasta, [f"os arquivos .b64 passam de {MAX_MB_ENVIO} MB"]
    erros, grupos = [], {}
    for f in textos:
        rel = f.relative_to(pasta).as_posix()
        m = EM_TEXTO.match(rel)
        if not m:
            erros.append(f"{rel[:80]}: nome de .b64 fora do contrato")
            continue
        grupos.setdefault(m.group(1), {})[int(m.group(2)) if m.group(2) else 0] = f
    try:
        somas = json.loads((pasta / "episodio.json").read_text(encoding="utf-8")).get("sha256")
    except Exception:
        return pasta, []            # conferir() explica o problema do episodio.json
    somas = somas if isinstance(somas, dict) else {}
    nova = Path(tempfile.mkdtemp(prefix="episodio_")) / pasta.name
    shutil.copytree(pasta, nova, ignore=shutil.ignore_patterns("*.b64"))
    for nome, partes in grupos.items():
        numeros = sorted(partes)
        if (nova / nome).exists():
            erros.append(f"{nome}: veio duas vezes, inteiro e em base64")
            continue
        if numeros != [0] and numeros != list(range(1, len(numeros) + 1)):
            erros.append(f"{nome}: as partes precisam ser 01, 02, 03... sem pular nenhuma")
            continue
        try:
            dados = base64.b64decode("".join("".join(partes[n].read_text(encoding="ascii").split()) for n in numeros), validate=True)
        except ValueError:
            erros.append(f"{nome}: o texto não é base64 válido (cortado ou alterado no envio)")
            continue
        esperado = str(somas.get(nome) or "").strip().lower()
        if not esperado:
            erros.append(f"{nome}: falta o sha256 do arquivo original em episodio.json, campo sha256")
        elif hashlib.sha256(dados).hexdigest() != esperado:
            erros.append(f"{nome}: o sha256 não confere; o arquivo chegou diferente do original ({len(dados)} bytes recebidos)")
        else:
            (nova / nome).parent.mkdir(exist_ok=True)
            (nova / nome).write_bytes(dados)
    return nova, erros


def _horario(dados):
    quando = datetime.fromisoformat(str(dados["publicar_em"]))
    if quando.tzinfo:
        quando = quando.astimezone(BRASILIA)
    return quando.date().isoformat(), "10h" if quando.hour < 16 else "22h"


def _storyboard(pasta, dados, parte, total, erros):
    cenas = dados.get(parte) if isinstance(dados, dict) else None
    if not isinstance(cenas, list) or not cenas:
        erros.append(f"storyboard.json: falta a lista '{parte}'")
        return []
    saida, anterior = [], 0.0
    for n, c in enumerate(cenas, 1):
        try:
            a, b, nome = float(c["inicio"]), float(c["fim"]), str(c["cena"])
        except (KeyError, TypeError, ValueError):
            erros.append(f"storyboard.json, {parte}, cena {n}: precisa de inicio, fim (em segundos) e cena")
            return []
        if not CENA.match(nome) or not (pasta / "cenas" / nome).is_file():
            erros.append(f"storyboard.json, {parte}, cena {n}: a imagem '{nome[:60]}' não está em cenas/")
        if abs(a - anterior) > 0.6 or b - a < 0.8:
            erros.append(f"storyboard.json, {parte}, cena {n}: os tempos precisam ser seguidos, sem buraco, com 0,8 s ou mais")
        anterior = b
        saida.append((b, nome))
    if abs(anterior - total) > 2.5:
        erros.append(f"storyboard.json, {parte}: as cenas acabam em {anterior:.0f}s e a narração em {total:.0f}s")
    return saida


def imagens_por_paragrafo(roteiro):
    """Qual marcação [cena: ...] vale para cada parágrafo falado. Devolve (parágrafos crus, número da marcação ou None, total de marcações)."""
    paragrafos, numeros, linhas, marca, da_vez = [], [], [], 0, None
    for l in [*roteiro.replace("\r", "").split("\n"), ""]:
        if l.lstrip().startswith("#"):
            continue
        if re.fullmatch(r"\s*\[.*\]\s*", l):
            marca += 1
        elif l.strip():
            if not linhas:
                da_vez = marca or None
            linhas.append(l)
        elif linhas:
            paragrafos.append(" ".join(" ".join(linhas).split()))
            numeros.append(da_vez)
            linhas = []
    return paragrafos, numeros, marca


def conferir(pasta):
    """Devolve (episódio, erros). Só lê os arquivos."""
    pasta, erros = Path(pasta), []
    if not NOME.match(pasta.name):
        return None, [f"{pasta.name}: o nome da pasta precisa ser AAAA-MM-DD-nome, só com letras minúsculas sem acento, números e hífen"]
    pasta, erros = abrir_base64(pasta)
    if erros:
        return None, erros[:15]
    try:
        date.fromisoformat(pasta.name[:10])
        dados = json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))
        roteiro = (pasta / "roteiro.md").read_text(encoding="utf-8")
        data, horario = _horario(dados)
        titulo = " ".join(str(dados["longo"]["titulo"]).split())
        titulo_short = " ".join(str(dados["short"]["titulo"]).split())
    except Exception as e:
        return None, [f"episodio.json, roteiro.md, data ou campo obrigatório com problema ({type(e).__name__}: {str(e)[:120]})"]
    if dados.get("schema") != 1 or dados.get("id") != pasta.name:
        erros.append("episodio.json: schema precisa ser 1 e id precisa ser igual ao nome da pasta")
    if data != pasta.name[:10]:
        erros.append("episodio.json: a data de publicar_em não bate com a da pasta")
    if not 5 <= len(titulo) <= 95 or not 5 <= len(titulo_short) <= 85:
        erros.append("título fora do limite (vídeo até 95 caracteres, Short até 85)")

    total = 0
    for f in pasta.rglob("*"):
        rel = f.relative_to(pasta).as_posix()
        if f.is_symlink() or not (f.is_dir() or f.is_file()):
            erros.append(f"{rel}: tipo de arquivo não permitido")
        elif f.is_file():
            total += f.stat().st_size
            if rel not in ARQUIVOS and not (rel.startswith("cenas/") and CENA.match(rel[6:])):
                erros.append(f"{rel}: arquivo fora do contrato")
        elif rel != "cenas":
            erros.append(f"{rel}/: pasta fora do contrato")
    if total > MAX_MB * 1024 * 1024:
        erros.append(f"o pacote tem {total / 1048576:.0f} MB (limite {MAX_MB})")

    corpo = "\n".join(l for l in roteiro.replace("\r", "").split("\n")
                      if not l.lstrip().startswith("#") and not re.fullmatch(r"\s*\[.*\]\s*", l))
    paragrafos = [" ".join(p.split()) for p in re.split(r"\n\s*\n", corpo) if p.strip()]
    paragrafos = [validar.ROTULO_PERGUNTA.sub("", p) for p in paragrafos]
    palavras = sum(len(p.split()) for p in paragrafos)
    if len(paragrafos) < 3 or not 60 <= palavras <= 2500:
        erros.append(f"roteiro.md: precisa de 3 ou mais parágrafos e de 60 a 2500 palavras (tem {len(paragrafos)} e {palavras})")
    descricao = str(dados.get("descricao") or "").strip()
    base = dados.get("base_biblica") or []
    referencia = "; ".join(str(b) for b in base)[:120] if isinstance(base, list) else str(base)[:120]
    if not referencia:
        erros.append("episodio.json: falta base_biblica (a passagem do episódio)")
    ep = {"id": pasta.name, "pasta": pasta, "data": data, "horario": horario, "serie": SERIES[horario], "titulo": titulo,
          "titulo_short": titulo_short, "descricao": descricao, "referencia": referencia, "paragrafos": paragrafos,
          "audio": False, "imagens": {}}

    textos = [titulo, titulo_short, descricao, referencia, *paragrafos]
    presentes = [a for a in AUDIO if (pasta / a).is_file()]
    if presentes and len(presentes) < len(AUDIO):
        erros.append("narração pronta exige também: " + ", ".join(a for a in AUDIO if a not in presentes))
    elif presentes:
        ep["audio"] = True
        try:
            quadro = json.loads((pasta / "storyboard.json").read_text(encoding="utf-8"))
            for parte in ("longo", "short"):
                d = duracao(pasta / f"narracao-{parte}.mp3")
                minimo, maximo = DURACAO[parte]
                if not minimo <= d <= maximo:
                    erros.append(f"narracao-{parte}.mp3: tem {d:.0f}s (aceito de {minimo} a {maximo})")
                falas = ler_srt((pasta / f"legendas-{parte}.srt").read_text(encoding="utf-8"))
                if not falas or falas[-1][1] > d + 2 or falas[-1][1] < d * 0.8 or any(b <= a for a, b, _ in falas) \
                        or any(x[0] > y[0] for x, y in zip(falas, falas[1:])):
                    erros.append(f"legendas-{parte}.srt: os tempos não acompanham a narração")
                textos += [f for _, _, f in falas]
                ep[parte] = {"duracao": d, "falas": falas, "cenas": _storyboard(pasta, quadro, parte, d, erros)}
        except Exception as e:
            erros.append(f"não consegui ler o áudio, as legendas ou o storyboard ({type(e).__name__}: {str(e)[:120]})")
    if not presentes and (pasta / "cenas").is_dir():      # só as imagens: o agente narra e usa a imagem N na marcação [cena: ...] N
        crus, numeros, total_marcas = imagens_por_paragrafo(roteiro)
        arquivos = {}
        for img in sorted((pasta / "cenas").glob("*")):
            numero = int(img.stem) if re.fullmatch(r"\d{3}", img.stem) else 0
            if not 1 <= numero <= total_marcas:
                erros.append(f"cenas/{img.name}: sem narração, o nome precisa ser o número da marcação de cena, de 001 a {total_marcas:03}")
            elif numero in arquivos:
                erros.append(f"cenas/{img.name}: há duas imagens com o número {numero:03}")
            else:
                arquivos[numero] = img
        if len(crus) != len(paragrafos):
            erros.append("roteiro.md: não consegui ligar as marcações de cena aos parágrafos")
        ep["imagens"] = {i: arquivos[n] for i, n in enumerate(numeros) if n in arquivos}
    try:
        from PIL import Image
        for img in [*(pasta / "cenas").glob("*"), *pasta.glob("miniatura.jpg")]:
            with Image.open(img) as im:
                if min(im.size) < 700 or max(im.size) > 5000:
                    erros.append(f"{img.name}: imagem de {im.size[0]}x{im.size[1]} (o lado menor precisa de 700 ou mais e o maior de até 5000)")
                else:
                    im.load()       # abre a imagem inteira: pega arquivo cortado
    except Exception as e:
        erros.append(f"imagem inválida ({str(e)[:100]})")
    if (pasta / "miniatura.jpg").is_file() and (pasta / "miniatura.jpg").stat().st_size > 2_000_000:
        erros.append("miniatura.jpg: passa de 2 MB")

    juntos = "\n".join(textos)
    if validar.PROIBIDOS.search(juntos):
        erros.append("conteúdo fora das regras editoriais (saúde e tratamento)")
    if validar.VETADA.search(juntos):
        erros.append("o título, o texto ou a legenda usa a palavra 'piloto', vetada pelo proprietário")
    if validar.PERIGOSO.search(juntos):
        erros.append("o texto tem link, código ou símbolo não permitido")
    try:
        from revisor_editorial import revisar
        erros += [f"revisão editorial: {p}" for p in revisar(textos)]
    except ImportError:
        pass
    return ep, erros[:15]


def do_turno(serie, hoje=None):
    """Episódio do Muse para hoje nesta série, já conferido, ou None. Nunca levanta erro."""
    try:
        import planejamento
        hoje = hoje or planejamento._hoje()
        for pasta in sorted(PASTA.glob(f"{hoje}-*")):
            ep, erros = conferir(pasta)
            if ep and ep["serie"] != serie:
                continue
            if erros:
                print(f"::warning::Episódio do Muse ignorado ({pasta.name}): {'; '.join(erros)[:400]}", flush=True)
                continue
            return ep
    except Exception as e:
        print(f"::warning::Não consegui ler os episódios do Muse ({str(e)[:200]}).", flush=True)
    return None


def marca(ep):
    return f"Episódio {ep['id']}"


def ja_publicado(youtube, ep):
    """Trava por id: procura a marca do episódio nas descrições dos últimos 50 envios. Se não der para consultar, levanta erro."""
    canal = youtube.channels().list(part="contentDetails", mine=True).execute()
    lista = canal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    itens = youtube.playlistItems().list(part="snippet", playlistId=lista, maxResults=50).execute().get("items", [])
    achados = {"short": False, "completo": False}
    for i in itens:
        if marca(ep) in (i["snippet"].get("description") or "").split("\n"):
            achados["short" if "#shorts" in i["snippet"]["title"].lower() else "completo"] = True
    return achados


def _miolo(agente, ep, parte, saida):
    """Cenas com movimento, legenda sincronizada e a narração do Muse. Devolve o vídeo pronto."""
    import cenas as arte
    import legendas
    larg, alt = TAMANHO[parte]
    info, audio = ep[parte], ep["pasta"] / f"narracao-{parte}.mp3"
    total = round(info["duracao"] * 30) + 6
    trechos, de = [], 0
    for n, (fim, nome) in enumerate(info["cenas"]):
        ate = total if n == len(info["cenas"]) - 1 else min(total, round(fim * 30))   # sem acumular arredondamento
        if ate <= de:
            continue
        quadros, arquivo = ate - de, saida / f"ep_{parte}_{n:03}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ep["pasta"] / "cenas" / nome), "-vf",
                        arte.movimento(n, quadros / 30, larg, alt) + ",format=yuv420p", "-frames:v", str(quadros),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(arquivo)], check=True)
        trechos.append(arquivo)
        de = ate
    lista = saida / f"ep_{parte}_lista.txt"
    lista.write_text("".join(f"file '{t.name}'\n" for t in trechos), encoding="utf-8")
    legendas.TEMPOS[str(audio)] = palavras_do_srt(info["falas"])
    ass = saida / f"ep_{parte}.ass"
    legendas.ass(audio, ass, (larg, alt))
    pronto, seg = saida / f"ep_{parte}.mp4", total / 30
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista), "-i", str(audio),
                    "-filter_complex",
                    f"[0:v]ass={str(ass).replace(chr(92), '/').replace(':', chr(92) + ':')},fade=t=in:st=0:d=0.4,"
                    f"fade=t=out:st={seg - 0.4:.2f}:d=0.4,fps=30,setsar=1,format=yuv420p[v];"
                    "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo,apad[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", "-t", f"{seg:.3f}", str(pronto)], check=True)
    if abs(duracao(pronto) - seg) > 1.0:
        raise RuntimeError(f"o vídeo ({parte}) saiu com duração errada")
    return pronto


def montar(agente, ep, saida, com_short=True):
    """Monta tudo antes de publicar qualquer coisa. Devolve (completo, short)."""
    short = None
    if com_short:
        short = saida / "short.mp4"
        _miolo(agente, ep, "short", saida).replace(short)
        agente.marcar_autoria(short, (1080, 1920), ultimos=3.0, y=1700)
        faixa = agente.escolher_musica(None)
        if faixa and agente.misturar_musica(short, faixa, saida / "short_final.mp4", volume=0.15):
            short = saida / "short_final.mp4"
    fala_final = ep["pasta"] / "narracao-final.mp3"
    partes = [agente.preparar_intro(saida / "intro_pronta.mp4", "inicio.mp4", limite=agente.ABERTURA_SEGUNDOS),
              _miolo(agente, ep, "longo", saida),
              agente.preparar_intro(saida / "final_pronto.mp4", "final.mp4", agente.TEXTO_FINAL,
                                    voz_pronta=fala_final if fala_final.is_file() else None)]
    if not (partes[0] and partes[2]):
        raise RuntimeError("a tela do logo ou a tela final não ficou pronta")
    lista, completo = saida / "lista.txt", saida / "completo.mp4"
    lista.write_text("".join(f"file '{Path(p).name}'\n" for p in partes), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
                    str(completo)], check=True)
    esperado = sum(duracao(p) for p in partes)
    if abs(duracao(completo) - esperado) > 2:
        raise RuntimeError("o vídeo completo saiu com duração errada")
    faixa = agente.escolher_musica(None)
    if faixa and agente.misturar_musica(completo, faixa, saida / "video_final.mp4"):
        completo = saida / "video_final.mp4"
    return completo, short


if __name__ == "__main__":
    _, problemas = conferir(sys.argv[1])
    for p in problemas:
        print("ERRO:", p)
    print("pacote válido" if not problemas else f"{len(problemas)} problema(s)")
    sys.exit(1 if problemas else 0)
