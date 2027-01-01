"""Instagram @mentesinspiradoras72026: monta e publica o que o canal do YouTube já produz, pela API oficial da Meta.

Só vídeo: ~22h, o Reel (Fé e emoções). Carrossel e story com imagem parada saíram em 25/12/2026, por decisão do
proprietário (montar_carrossel e montar_story ficam só para o ensaio).
O texto vem da mesma mensagem do vídeo (roteiro do Muse, ou Gemini de reserva); o Reel é o próprio Short do dia.

  python instagram.py montar --insumos DIR     monta o que falta, a partir da execução do YouTube (saida/)
  python instagram.py publicar                 publica o que está montado e dentro da validade
  python instagram.py ensaio SERIE             monta com o roteiro de DATA_EDITORIAL, sem registro e sem publicar
  python instagram.py conferir                 só leitura: confere a chave, o canal do Instagram e a fila
  python instagram.py rascunhos                cria RASCUNHOS no Buffer (não publicam) para validar o envio de mídia

Caminho principal: Buffer (plano gratuito, API GraphQL em api.buffer.com). Segredo: BUFFER_API_KEY.
Reserva: API da Meta direta, com o segredo IG_ACCESS_TOKEN (só se um dia a Meta liberar a conta de desenvolvedor).
Sem nenhum dos dois, tudo é montado e guardado, e a publicação acontece quando o segredo for cadastrado.
Regras: trava contra duplicação antes de cada publicação (sem como contornar); só publica na conta certa;
nada de curtidas, comentários, seguidores ou mensagens automáticas.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import modelo_curto

BASE = Path(__file__).resolve().parent
BRASILIA = timezone(timedelta(hours=-3))
CONTA = "mentesinspiradoras72026"
API = "https://graph.instagram.com/v21.0"
REPO = os.getenv("GITHUB_REPOSITORY", "MORPHESCAR/agenttube-autonomo")
RAMO_MIDIA = "midia-instagram"
REGISTRO = BASE / "instagram" / "registro.json"
SAIDA = BASE / "instagram_saida"
JANELA_HORAS = 6              # trava: não repete o mesmo tipo de post dentro deste prazo
VALIDADE_HORAS = 36           # conteúdo montado que não saiu a tempo (sem token, por exemplo) vence depois disso
RENOVAR_TOKEN_DIAS = 50       # o token dura 60 dias; o relatório avisa a partir daqui
HASHTAGS = "#fé #Jesus #Bíblia #MentesInspiradoras #reflexão"
CTA = "Vídeo completo no canal Mentes Inspiradoras, no YouTube."
CTA_SO_SHORT = "Mais mensagens no canal Mentes Inspiradoras, no YouTube."   # rodada das 22h sem vídeo longo
AVISO_SAUDE = "Conteúdo de reflexão, que não substitui o acompanhamento de um psicólogo ou médico."
# cenas de reserva, no mesmo estilo humano dos Shorts (o gerador de cenas aplica o estilo de foto natural)
BUSCAS = ["a family sharing dinner around a warm kitchen table, seen from the side, soft evening light",
          "hands holding an open Bible on a wooden table near a window, warm morning light",
          "an ordinary person sitting alone by a window with a cup of tea, seen from behind, soft daylight",
          "a mother and a grown daughter hugging in a living room, seen from the side, warm light",
          "a person walking on a quiet park path at sunrise, seen from behind, gentle golden light",
          "two friends talking calmly over coffee at a small table, medium distance, natural light",
          "a person praying quietly with bowed head in a small room, seen from the side, warm daylight",
          "a family holding hands around a table before a meal, medium distance, warm light"]
CENAS = []                    # imagens reais das cenas dos Shorts desta rodada (preenchido em montar)
CENAS_BOAS = []               # as que têm pessoas (ou são arte humana do Short): vão primeiro
TAGS_HUMANAS = {"people", "man", "woman", "girl", "boy", "child", "children", "family", "mother", "father", "couple",
                "friends", "praying", "prayer", "hug", "person", "kid", "kids", "senior", "elderly", "portrait"}
_FOTOS = {}
BUSCAS_FOTO = ["family dinner table", "woman praying", "man thinking window", "mother daughter hug",
               "family talking living room", "friends talking coffee", "man reading bible", "couple walking sunset"]
PERGUNTA_PADRAO = "Como está o seu coração hoje?"


def log(msg):
    print(f"[{datetime.now(BRASILIA):%H:%M:%S}] {msg}", flush=True)


def aviso(msg):
    print(f"::warning::{msg}", flush=True)


def agora():
    return datetime.now(timezone.utc)


def hoje():
    return datetime.now(BRASILIA).date().isoformat()


# --------------------------------------------------------------------------
# Texto
# --------------------------------------------------------------------------

def limpar(texto):
    texto = re.sub(r"\s*[—–]\s*", ", ", str(texto))
    texto = texto.replace("*", "").replace("#", "")
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    return re.sub(r"[ \t]{2,}", " ", texto).strip()


def ler_override(nome):
    """Texto escrito pelo Muse para o Instagram (estrategia/instagram/AAAA-MM-DD-10h|22h|story.md).

    Formato: 'Legenda:' seguida do texto e, no carrossel, 'Slides:' seguida de um texto por parágrafo.
    Devolve {"legenda", "slides"} ou None (sem arquivo, inválido ou qualquer falha: o agente usa o texto da mensagem)."""
    try:
        sys.path.insert(0, str(BASE / "estrategia"))
        import validar
        arquivo = BASE / "estrategia" / "instagram" / f"{hoje() if not os.getenv('DATA_EDITORIAL') else os.getenv('DATA_EDITORIAL')}-{nome}.md"
        if not arquivo.exists():
            return None
        dados, erros = validar.ler_instagram(arquivo)
        if erros:
            aviso(f"Texto do Muse para o Instagram ignorado ({arquivo.name}): {'; '.join(erros)[:250]}")
            return None
        return dados
    except Exception:
        return None


def pergunta_de(m):
    ultimo = (m["paragrafos"] or [""])[-1].strip()
    return ultimo if ultimo.endswith("?") else ""


def legenda_de(m, override=None, credito=""):
    if override and override.get("legenda"):
        texto = limpar(override["legenda"])
    else:
        partes = [limpar(m["titulo"]), limpar(m["paragrafos"][0])]
        if pergunta_de(m) and len(m["paragrafos"]) > 1:
            partes.append(limpar(pergunta_de(m)))
        texto = "\n\n".join(partes)
    fim = f"\n\n{CTA_SO_SHORT if m.get('so_short') else CTA}\n{AVISO_SAUDE}\n\nTexto original: Mentes Inspiradoras.\n\n"
    if not credito:
        return f"{texto}{fim}{HASHTAGS}"[:2150]
    fim += f"{credito}\n\n{HASHTAGS}"                       # a licença da música exige o crédito: quem encurta é o texto
    return texto[:max(0, 2150 - len(fim))].rstrip() + fim


def textos_dos_slides(m, override=None, maximo=10):
    """Capa (título), parágrafos em pedaços curtos e, no fim, a pergunta. No máximo 10 imagens."""
    if override and override.get("slides"):
        return [limpar(m["titulo"])] + [limpar(s) for s in override["slides"]][: maximo - 1]
    corpo = [p for p in m["paragrafos"]]
    pergunta = pergunta_de(m)
    if pergunta and len(corpo) > 1:
        corpo = corpo[:-1]
    for limite in (230, 330, 450, 650):
        pedacos = []
        for p in corpo:
            atual = ""
            for frase in re.split(r"(?<=[.!?…])\s+", limpar(p)):
                if atual and len(atual) + len(frase) + 1 > limite:
                    pedacos.append(atual)
                    atual = frase
                else:
                    atual = f"{atual} {frase}".strip()
            if atual:
                pedacos.append(atual)
        reserva = 1 + (1 if pergunta else 0)
        if len(pedacos) + reserva <= maximo:
            break
    slides = [limpar(m["titulo"])] + pedacos[: maximo - reserva]
    if pergunta:
        slides.append(limpar(pergunta))
    return slides


# --------------------------------------------------------------------------
# Imagens
# --------------------------------------------------------------------------

def fonte(tamanho, negrito=True):
    nossa = Path(__file__).resolve().parent / "fontes" / "texto" / "Montserrat-Bold.ttf"      # a mesma família da legenda falada
    if nossa.exists():
        return ImageFont.truetype(str(nossa), tamanho)
    nomes = (["DejaVuSerif-Bold.ttf", "georgiab.ttf"] if negrito else ["DejaVuSerif.ttf", "georgia.ttf"])
    for pasta in ("/usr/share/fonts/truetype/dejavu/", "C:/Windows/Fonts/", ""):
        for n in nomes:
            try:
                return ImageFont.truetype(pasta + n, tamanho)
            except OSError:
                continue
    return ImageFont.load_default()


def fundo_quente(tamanho, indice=0):
    """Reserva quando não há imagem gerada: degradê quente, sem rostos e sem texto."""
    w, h = tamanho
    paletas = [((58, 36, 24), (176, 118, 62)), ((44, 38, 52), (170, 120, 96)), ((36, 48, 52), (150, 128, 84)),
               ((62, 40, 34), (190, 140, 90))]
    a, b = paletas[indice % len(paletas)]
    img = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        img.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    return img.resize((w, h))


def _cobrir(im, tamanho):
    w, h = tamanho
    im = im.convert("RGB")
    escala = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * escala) + 1, int(im.height * escala) + 1))
    esq, topo = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((esq, topo, esq + w, topo + h))


def extrair_cenas(pasta):
    """Tira quadros de cada clipe de fundo do Short (as mesmas pessoas e cenas reais do vídeo). Sem custo."""
    pasta = Path(pasta)
    n = 0
    for i, clipe in enumerate(sorted(pasta.glob("short_clipe*.mp4"))):
        try:
            dur = duracao_e_codecs(clipe)[0]
        except Exception as e:
            log(f"  -> {clipe.name} ilegível ({str(e)[:80]})")
            continue
        for k, frac in enumerate((0.15, 0.45, 0.75)):
            destino = pasta / f"cena_clipe{i:03}_{k}.png"
            try:
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{dur * frac:.2f}", "-i", str(clipe),
                                "-frames:v", "1", str(destino)], check=True)
                n += 1
            except Exception as e:
                log(f"  -> quadro de {clipe.name} indisponível ({str(e)[:80]})")
    log(f"Quadros de clipes reais extraídos: {n}")


def _com_pessoas(caminho):
    """Quantos rostos aparecem no quadro (0 se o detector não estiver disponível). Pessoas primeiro nas imagens."""
    try:
        import cv2
        det = _com_pessoas.det = getattr(_com_pessoas, "det", None) or cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        img = cv2.imread(str(caminho), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return 0
        escala = 640 / max(img.shape)
        img = cv2.resize(img, None, fx=escala, fy=escala)
        return len(det.detectMultiScale(img, scaleFactor=1.15, minNeighbors=5, minSize=(40, 40)))
    except Exception:
        return 0


def carregar_cenas(pasta):
    """Cenas humanas que o pipeline gerou para o Short e o vídeo completo desta rodada (sem repetir arquivos iguais)."""
    CENAS.clear()
    CENAS_BOAS.clear()
    _HUMANAS.clear()
    if not pasta:
        return
    vistos = set()
    for p in sorted(Path(pasta).glob("*cena*.png")):
        try:
            chave = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            continue
        if chave not in vistos:
            vistos.add(chave)
            CENAS.append(p)
    # imagens de arte já geradas para o Short têm prioridade; depois quadros com pessoas; depois o resto
    CENAS.sort(key=lambda p: (0 if "short_cena" in p.name or p.name.startswith("cena0") else 1, -min(_com_pessoas(p), 2)))
    CENAS_BOAS.clear()
    CENAS_BOAS.extend(p for p in CENAS if "short_cena" in p.name or p.name.startswith("cena0") or _com_pessoas(p))
    log(f"Cenas reais disponíveis para as imagens do Instagram: {len(CENAS)} ({len(CENAS_BOAS)} com pessoas ou arte humana)")


def foto_humana(indice):
    """Foto real de pessoas no banco gratuito (Pixabay, sem custo), no mesmo clima dos Shorts. Devolve um caminho ou None."""
    chave = "".join(os.getenv("PIXABAY_API_KEY", "").split())
    if not chave:
        return None
    termo = BUSCAS_FOTO[indice % len(BUSCAS_FOTO)]
    if termo in _FOTOS:
        return _FOTOS[termo]
    destino = SAIDA / f"_foto{indice}.jpg"
    try:
        url = ("https://pixabay.com/api/?" + urllib.parse.urlencode({
            "key": chave, "q": termo, "image_type": "photo", "orientation": "vertical", "safesearch": "true",
            "per_page": 20, "min_height": 1200, "order": "popular"}))
        req = urllib.request.Request(url, headers={"User-Agent": "AgentTube"})
        with urllib.request.urlopen(req, timeout=40) as r:
            hits = json.loads(r.read().decode())["hits"]
        boas = [h for h in hits if TAGS_HUMANAS & {t.strip().lower() for t in h.get("tags", "").split(",")}]
        for h in (boas or [])[:4]:
            link = h.get("largeImageURL") or h.get("webformatURL")
            req = urllib.request.Request(link, headers={"User-Agent": "AgentTube"})
            with urllib.request.urlopen(req, timeout=60) as r, open(destino, "wb") as f:
                shutil.copyfileobj(r, f)
            if destino.stat().st_size > 30000:
                _FOTOS[termo] = destino
                return destino
    except Exception as e:
        log(f"  -> foto humana indisponível para '{termo}' ({str(e)[:100]})")
    _FOTOS[termo] = None
    return None


_HUMANAS = []


def fundos_humanos():
    """Quadros do Short com pessoas + fotos reais de pessoas do banco gratuito, para variar de tela em tela."""
    if not _HUMANAS:
        _HUMANAS.extend(CENAS_BOAS)
        for k in range(len(BUSCAS_FOTO)):
            f = foto_humana(k)
            if f:
                _HUMANAS.append(f)
        log(f"Fundos humanos disponíveis: {len(_HUMANAS)}")
    return _HUMANAS


def imagem_de_fundo(tamanho, indice, buscar_arte=True):
    w, h = tamanho
    SAIDA.mkdir(exist_ok=True)
    lista = fundos_humanos()
    if lista:
        try:
            return _cobrir(Image.open(lista[indice % len(lista)]), tamanho)
        except Exception as e:
            log(f"  -> fundo humano ilegível ({str(e)[:100]})")
    if buscar_arte and not CENAS_BOAS:
        try:
            import cenas as arte
            if arte.ativo():
                destino = SAIDA / f"_arte{indice}.png"
                SAIDA.mkdir(exist_ok=True)
                img = arte.criar(BUSCAS[indice % len(BUSCAS)], arte.ESTILO, destino)
                if img:
                    return _cobrir(Image.open(img), tamanho)
        except Exception as e:
            log(f"  -> imagem de arte indisponível ({str(e)[:100]})")
    if CENAS:
        try:
            return _cobrir(Image.open(CENAS[indice % len(CENAS)]), tamanho)
        except Exception:
            pass
    return fundo_quente(tamanho, indice)


def desenhar(fundo, texto, destino, rodape="Mentes Inspiradoras", maximo_fonte=68, minimo_fonte=36):
    w, h = fundo.size
    img = fundo.convert("RGBA")
    sombra = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(sombra)
    for y in range(h):      # sombra mais forte atrás do texto, no meio, e leve nas pontas: a foto não fica lavada
        d.line((0, y, w, y), fill=(0, 0, 0, int(45 + 95 * max(0.0, 1 - (abs(y / h - 0.48) / 0.42) ** 2))))
    d.rectangle((0, int(h * 0.9), w, h), fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img, sombra)
    d = ImageDraw.Draw(img)
    caixa_l, caixa_a = int(w * 0.84), int(h * 0.62)
    for tam in range(maximo_fonte, minimo_fonte - 1, -2):
        f = fonte(tam)
        linhas, atual = [], ""
        for palavra in texto.split():
            teste = f"{atual} {palavra}".strip()
            if atual and f.getlength(teste) > caixa_l:
                linhas.append(atual)
                atual = palavra
            else:
                atual = teste
        if atual:
            linhas.append(atual)
        altura = len(linhas) * int(tam * 1.35)
        if altura <= caixa_a:
            break
    y0 = (h - altura) // 2 - int(h * 0.02)
    for i, linha in enumerate(linhas):
        d.text((w // 2, y0 + i * int(tam * 1.35)), linha, font=f, fill=(255, 255, 255, 255), anchor="ma",
               stroke_width=3, stroke_fill=(0, 0, 0, 255))
    d.text((w // 2, int(h * 0.94)), rodape, font=fonte(34, False), fill=(255, 215, 120, 255), anchor="mm",
           stroke_width=2, stroke_fill=(0, 0, 0, 255))
    img.convert("RGB").save(destino, "JPEG", quality=92)


# --------------------------------------------------------------------------
# Montagem
# --------------------------------------------------------------------------

def carregar_registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except Exception:
        return {"versao": 1, "itens": [], "token": {}}


def salvar_registro(reg):
    REGISTRO.parent.mkdir(exist_ok=True)
    REGISTRO.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def tem_item(reg, chave):
    return any(i["chave"] == chave for i in reg["itens"])


def duracao_e_codecs(arquivo):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
                        "-of", "json", str(arquivo)], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    video = next(s for s in j["streams"] if s["codec_type"] == "video")
    audio = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    return float(j["format"]["duration"]), video, audio


CHAMADA_FINAL = "Salve e compartilhe com quem precisa ouvir isso. Assista à mensagem completa no canal Mentes Inspiradoras, no YouTube."


def rodape_de(m):
    ref = limpar(m.get("referencia") or "")
    return ref if ref and ref.lower() != "mentes inspiradoras" else "Mentes Inspiradoras"


def montar_carrossel(m, pasta, override):
    textos = textos_dos_slides(m, override, maximo=9)
    textos.append(CHAMADA_FINAL)
    arquivos = []
    for i, t in enumerate(textos):
        destino = pasta / f"slide{i + 1:02}.jpg"
        buscar = i == 0 or i % 2 == 0     # a cota gratuita de imagens é pequena: arte em parte dos slides
        rodape = "Mentes Inspiradoras" if i == len(textos) - 1 else rodape_de(m)
        desenhar(imagem_de_fundo((1080, 1350), i, buscar), t, destino, rodape=rodape,
                 maximo_fonte=74 if i == 0 else 60)
        arquivos.append(destino.name)
    return arquivos, legenda_de(m, override)


def montar_story(m, pasta, override):
    pergunta = pergunta_de(m) or PERGUNTA_PADRAO
    texto = limpar(override["legenda"]) if override and override.get("legenda") else pergunta
    destino = pasta / "story.jpg"
    desenhar(imagem_de_fundo((1080, 1920), 2, True), f"{texto}", destino, rodape="Vídeo completo no YouTube: Mentes Inspiradoras",
             maximo_fonte=72)
    return [destino.name], ""


def _tela_gancho(titulo, destino):
    """Camada transparente 1080x1920 com o tema do dia, no alto (a legenda falada fica embaixo).
    Letra grande com contorno, sem faixa por trás; a última linha sai em dourado."""
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for tam in range(104, 59, -4):
        f, linhas, atual = fonte(tam), [], ""
        for palavra in limpar(titulo).split():
            teste = f"{atual} {palavra}".strip()
            if atual and f.getlength(teste) > 920:
                linhas.append(atual)
                atual = palavra
            else:
                atual = teste
        if atual:
            linhas.append(atual)
        if len(linhas) <= 3:
            break
    linhas = linhas[:4]
    for i, linha in enumerate(linhas):
        ultima = len(linhas) > 1 and i == len(linhas) - 1
        d.text((540, 330 + i * int(tam * 1.22)), linha, font=f, fill=(255, 215, 120, 255) if ultima else (255, 255, 255, 255),
               anchor="ma", stroke_width=max(6, tam // 11), stroke_fill=(0, 0, 0, 255))
    img.save(destino)


def _tela_fechamento(destino, so_short=False):
    fundo = imagem_de_fundo((1080, 1920), 5, False)
    desenhar(fundo, "Veja mais mensagens no YouTube" if so_short else "Assista à mensagem completa no YouTube", destino,
             rodape="Mentes Inspiradoras", maximo_fonte=100)


def montar_reel(m, pasta, origem_video, override):
    if not origem_video or not Path(origem_video).exists():
        raise RuntimeError("não há Short desta rodada para virar Reel")
    dur, v, a = duracao_e_codecs(origem_video)
    if v["height"] <= v["width"] or not a:
        raise RuntimeError(f"o Short não serve como Reel (duração {dur:.0f}s, {v['width']}x{v['height']}, áudio {bool(a)})")
    if dur > 84:
        raise RuntimeError(f"o Short tem {dur:.0f}s, mais do que cabe no Reel com o fechamento")
    if modelo_curto.eh_deste_modelo(origem_video):      # já abre com a letra gigante e termina com a pergunta: vai inteiro, sem repetir
        saida = pasta / "reel.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem_video), "-map", "0:v", "-map", "0:a", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(saida)], check=True)
        dur2, v2, a2 = duracao_e_codecs(saida)
        if abs(dur2 - dur) > 0.6 or v2["height"] <= v2["width"] or not a2:
            raise RuntimeError(f"o Reel montado não serve (duração {dur2:.0f}s, {v2['width']}x{v2['height']}, áudio {bool(a2)})")
        return ["reel.mp4"], legenda_de(m, override, m.get("credito_musica") or "")
    gancho, fecho = pasta / "_gancho.png", pasta / "_fecho.jpg"
    _tela_gancho(m["titulo"], gancho)
    _tela_fechamento(fecho, bool(m.get("so_short")))
    cauda, passo = 3.5, 0.6
    saida = pasta / "reel.mp4"
    filtro = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1,format=yuv420p[b];"
        "[1:v]format=rgba,fade=t=in:st=0:d=0.3:alpha=1,fade=t=out:st=2.1:d=0.5:alpha=1[g];"
        "[b][g]overlay=0:0:enable='lt(t,2.7)'[v0];"
        f"[2:v]scale=1080:1920,fps=30,setsar=1,format=yuv420p,fade=t=out:st={cauda - 0.6}:d=0.6[v1];"
        f"[v0][v1]xfade=transition=fade:duration={passo}:offset={dur - passo:.2f}[v];"
        "[0:a]aresample=44100,aformat=channel_layouts=stereo[a0];"
        f"[3:a]atrim=0:{cauda},aformat=channel_layouts=stereo[a1];"
        f"[a0][a1]acrossfade=d={passo}[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(origem_video), "-loop", "1", "-framerate", "30",
                    "-i", str(gancho), "-loop", "1", "-framerate", "30", "-t", str(cauda), "-i", str(fecho),
                    "-f", "lavfi", "-t", str(cauda), "-i", "anullsrc=r=44100:cl=stereo",
                    "-filter_complex", filtro, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", str(saida)], check=True)
    for t in (gancho, fecho):
        t.unlink(missing_ok=True)
    dur2, v2, a2 = duracao_e_codecs(saida)
    if v2["height"] <= v2["width"] or dur2 > 90 or not a2:
        raise RuntimeError(f"o Reel montado não serve (duração {dur2:.0f}s, {v2['width']}x{v2['height']}, áudio {bool(a2)})")
    return ["reel.mp4"], legenda_de(m, override, m.get("credito_musica") or "")


def revisao_editorial(textos):
    try:
        from revisor_editorial import revisar
        return revisar(textos)
    except Exception as e:      # o revisor nunca derruba a publicação por defeito próprio
        log(f"Revisor editorial indisponível ({str(e)[:80]}); seguindo com as travas de saúde do validador.")
        return []


def montar(insumos, ensaio_serie=None, ensaio_real=False):
    """Monta o que falta e devolve a lista de itens novos. Com ensaio_serie, usa o roteiro do dia, não grava registro.
    Com ensaio_real, usa o episódio real gerado em 'insumos' (Short e cenas), faz os três formatos e não grava registro."""
    SAIDA.mkdir(exist_ok=True)
    reg = carregar_registro()
    carregar_cenas(insumos)
    if ensaio_serie and not ensaio_real:
        sys.path.insert(0, str(BASE))
        import planejamento
        r = planejamento.roteiro_do_dia(ensaio_serie)
        if not r:
            raise SystemExit("sem roteiro válido para esta data/série")
        m = {"serie": ensaio_serie, "titulo": r["titulo"], "paragrafos": r["paragrafos"]}
        video = SAIDA / "_reel_de_ensaio.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x3a2418:s=1080x1920:d=4:r=30",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(video)], check=True)
    else:
        arquivo = Path(insumos) / "mensagem.json"
        if not arquivo.exists():
            log("Sem mensagem.json desta rodada; nada a montar.")
            return []
        m = json.loads(arquivo.read_text(encoding="utf-8"))
        video = next((p for p in (Path(insumos) / "short_final.mp4", Path(insumos) / "short.mp4") if p.exists()), None)
        from musica import credito_do_video
        m["credito_musica"] = credito_do_video(video) if video else ""
    if not (m.get("titulo") and len(m.get("paragrafos") or []) >= 3 and m.get("serie") in ("salvacao", "emocoes")):
        raise SystemExit("mensagem.json incompleta")
    data = os.getenv("DATA_EDITORIAL") or hoje()
    noite = m["rodada"] == "22h" if m.get("rodada") else m["serie"] == "emocoes"
    plano = [("reel", "22h")] if noite else []
    if ensaio_real:
        plano = [("carrossel", "10h"), ("reel", "22h"), ("story", "story")]
    novos = []
    for tipo, nome_override in plano:
        chave = f"{data}-{tipo}"
        if not (ensaio_serie or ensaio_real) and tem_item(reg, chave):
            log(f"{chave}: já montado ou publicado; pulando.")
            continue
        pasta = SAIDA / chave
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True)
        override = ler_override(nome_override)
        try:
            if tipo == "carrossel":
                arquivos, legenda = montar_carrossel(m, pasta, override)
            elif tipo == "story":
                arquivos, legenda = montar_story(m, pasta, override)
            else:
                arquivos, legenda = montar_reel(m, pasta, video, override)
        except Exception as e:
            shutil.rmtree(pasta, ignore_errors=True)
            item = {"chave": chave, "data": data, "tipo": tipo, "titulo": m["titulo"], "estado": "falhou",
                    "motivo": str(e)[:200], "criado": agora().isoformat()}
            log(f"{chave}: não foi possível montar ({e})")
            novos.append(item)
            continue
        problemas = revisao_editorial([m["titulo"], *m["paragrafos"], legenda])
        if problemas:
            shutil.rmtree(pasta, ignore_errors=True)
            item = {"chave": chave, "data": data, "tipo": tipo, "titulo": m["titulo"], "estado": "barrado",
                    "motivo": "revisão editorial: " + "; ".join(problemas)[:200], "criado": agora().isoformat()}
            log(f"{chave}: barrado pela revisão editorial ({item['motivo']})")
            novos.append(item)
            continue
        item = {"chave": chave, "data": data, "tipo": tipo, "titulo": m["titulo"], "serie": m["serie"], "estado": "montado",
                "arquivos": arquivos, "legenda": legenda, "criado": agora().isoformat()}
        log(f"{chave}: montado ({len(arquivos)} arquivo(s))")
        novos.append(item)
    if not (ensaio_serie or ensaio_real):
        reg["itens"].extend(novos)
        reg["itens"] = reg["itens"][-120:]
        salvar_registro(reg)
    return novos


# --------------------------------------------------------------------------
# API do Instagram
# --------------------------------------------------------------------------

def token():
    return "".join(os.getenv("IG_ACCESS_TOKEN", "").split()).strip("\"'")


def chamar(metodo, caminho, params=None, tentativas=3):
    url = f"{API}{caminho}"
    dados = None
    if metodo == "GET" and params:
        url += "?" + urllib.parse.urlencode(params)
    elif params:
        dados = urllib.parse.urlencode(params).encode()
    ultimo = None
    for t in range(1, tentativas + 1):
        req = urllib.request.Request(url, data=dados, method=metodo, headers={"Authorization": f"Bearer {token()}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            corpo = e.read().decode(errors="replace")[:300]
            ultimo = RuntimeError(f"HTTP {e.code}: {corpo}")
            if e.code not in (429, 500, 502, 503, 504):
                raise ultimo
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            ultimo = RuntimeError(f"rede: {e}")
        time.sleep(3 * t)
    raise ultimo


def identidade():
    r = chamar("GET", "/me", {"fields": "user_id,username"})
    if (r.get("username") or "").lower() != CONTA:
        raise RuntimeError(f"o token é de outra conta ({r.get('username')}); só publico em @{CONTA}")
    return str(r.get("user_id") or r.get("id"))


def aguardar(container, segundos=360):
    limite = time.time() + segundos
    while time.time() < limite:
        s = chamar("GET", f"/{container}", {"fields": "status_code"}).get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"o Instagram recusou a mídia (status {s})")
        time.sleep(8)
    raise RuntimeError("o Instagram não terminou de processar a mídia a tempo")


def publicar_container(ig, params):
    c = chamar("POST", f"/{ig}/media", params)["id"]
    aguardar(c)
    return chamar("POST", f"/{ig}/media_publish", {"creation_id": c})["id"]


def recentes(ig):
    midias = chamar("GET", f"/{ig}/media", {"fields": "id,caption,media_type,media_product_type,timestamp", "limit": 12}).get("data", [])
    try:
        historias = chamar("GET", f"/{ig}/stories", {"fields": "id,timestamp"}).get("data", [])
    except RuntimeError:
        historias = None   # sem permissão de listar histórias: a trava usa o registro
    return midias, historias


def _quando(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z").astimezone(timezone.utc)


def duplicado(item, midias, historias, reg):
    """Trava contra duplicação. Devolve o motivo (texto) se NÃO deve publicar, ou None se pode."""
    limite = agora() - timedelta(hours=JANELA_HORAS)
    tipo = item["tipo"]
    if tipo == "story":
        if any(i["tipo"] == "story" and i["estado"] in ("publicado", "agendado", "enviado") and i["data"] == item["data"] and i["chave"] != item["chave"] for i in reg["itens"]):
            return "já há story publicado hoje (registro)"
        if historias and any(_quando(h["timestamp"]).astimezone(BRASILIA).date().isoformat() == item["data"] for h in historias):
            return "já há story de hoje na conta"
        return None
    for m in midias:
        if _quando(m["timestamp"]) < limite:
            continue
        primeira = (m.get("caption") or "").split("\n", 1)[0].strip()
        mesmo_tipo = (tipo == "carrossel" and m.get("media_type") == "CAROUSEL_ALBUM") or \
                     (tipo == "reel" and m.get("media_product_type") == "REELS")
        if primeira == limpar(item["titulo"]) or mesmo_tipo:
            return f"já existe na conta um {'carrossel' if tipo == 'carrossel' else 'Reel'} publicado nas últimas {JANELA_HORAS} horas ({m['id']})"
    return None


def url_publica(item, arquivo):
    """O raw.githubusercontent.com entrega .mp4 como application/octet-stream; o jsDelivr entrega com o tipo certo
    e fixado no commit que contém a mídia (imutável, sem cache velho)."""
    if item.get("url_base"):
        return f"{item['url_base']}/{arquivo}"
    return f"https://raw.githubusercontent.com/{REPO}/{RAMO_MIDIA}/{item['chave']}/{arquivo}"


def publicar_item(ig, item):
    legenda = item.get("legenda", "")
    if item["tipo"] == "carrossel":
        filhos = []
        for a in item["arquivos"]:
            c = chamar("POST", f"/{ig}/media", {"image_url": url_publica(item, a), "is_carousel_item": "true"})["id"]
            aguardar(c)
            filhos.append(c)
        return publicar_container(ig, {"media_type": "CAROUSEL", "children": ",".join(filhos), "caption": legenda})
    if item["tipo"] == "reel":
        return publicar_container(ig, {"media_type": "REELS", "video_url": url_publica(item, "reel.mp4"),
                                       "caption": legenda, "share_to_feed": "true"})
    return publicar_container(ig, {"media_type": "STORIES", "image_url": url_publica(item, "story.jpg")})


def publicar():
    reg = carregar_registro()
    pendentes = [i for i in reg["itens"] if i["estado"] == "montado"]
    if not pendentes and not (buffer_chave() and any(i["estado"] == "agendado" for i in reg["itens"])):
        log("Nada montado para publicar.")
        return
    if buffer_chave():
        reg.pop("bloqueio", None)
        publicar_buffer(reg, pendentes)
        salvar_registro(reg)
        return
    if not token():
        print("::notice title=Instagram sem chave::Conteúdo montado e guardado. Publica sozinho assim que o segredo BUFFER_API_KEY for cadastrado.", flush=True)
        reg["bloqueio"] = "Falta cadastrar o segredo BUFFER_API_KEY (passo único do proprietário)."
        salvar_registro(reg)
        return
    reg.pop("bloqueio", None)
    try:
        ig = identidade()
        midias, historias = recentes(ig)
    except Exception as e:
        reg["bloqueio"] = f"Não consegui falar com o Instagram: {str(e)[:200]}"
        aviso(reg["bloqueio"])
        salvar_registro(reg)
        return
    impressao = hashlib.sha256(token().encode()).hexdigest()[:8]
    if reg.get("token", {}).get("impressao") != impressao:
        reg["token"] = {"impressao": impressao, "desde": hoje()}
    for item in pendentes:
        if agora() - datetime.fromisoformat(item["criado"]) > timedelta(hours=VALIDADE_HORAS):
            item.update(estado="vencido", motivo=f"não saiu em {VALIDADE_HORAS} horas")
            continue
        motivo = duplicado(item, midias, historias, reg)
        if motivo:
            item.update(estado="barrado", motivo=motivo)
            aviso(f"Trava contra duplicação: {item['chave']} não foi publicado ({motivo}).")
            continue
        try:
            item["id"] = publicar_item(ig, item)
            item.update(estado="publicado", quando=agora().isoformat())
            item.pop("motivo", None)
            log(f"{item['chave']}: publicado ({item['id']})")
        except Exception as e:
            item["tentativas"] = item.get("tentativas", 0) + 1
            item["motivo"] = str(e)[:250]
            if item["tentativas"] >= 3:
                item["estado"] = "falhou"
            aviso(f"{item['chave']}: publicação falhou ({item['motivo']})")
    salvar_registro(reg)



# --------------------------------------------------------------------------
# Buffer (caminho principal)
# --------------------------------------------------------------------------

BUFFER = "https://api.buffer.com"
LIMITE_FILA = 10            # plano gratuito: 10 posts agendados por canal
ATRASO_MINUTOS = 5          # o post é agendado para daqui a alguns minutos e sai pelo Buffer


def buffer_chave():
    return "".join(os.getenv("BUFFER_API_KEY", "").split()).strip("\"'")


def lit(valor):
    """Texto como literal GraphQL."""
    return json.dumps(valor, ensure_ascii=False)


def gql(consulta, tentativas=3):
    ultimo = None
    for t in range(1, tentativas + 1):
        req = urllib.request.Request(BUFFER, data=json.dumps({"query": consulta}).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {buffer_chave()}", "Content-Type": "application/json",
                                              "User-Agent": "AgentTube"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                dados = json.loads(r.read().decode())
            if dados.get("errors"):
                raise RuntimeError("Buffer: " + "; ".join(e.get("message", "?") for e in dados["errors"])[:300])
            return dados["data"]
        except urllib.error.HTTPError as e:
            corpo = e.read().decode(errors="replace")[:300]
            ultimo = RuntimeError(f"Buffer HTTP {e.code}: {corpo}")
            if e.code not in (429, 500, 502, 503, 504):
                raise ultimo
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            ultimo = RuntimeError(f"rede: {e}")
        time.sleep(4 * t)
    raise ultimo


def buffer_canal():
    """Acha o canal do Instagram certo. Devolve (organizacao, canal_id). Recusa qualquer outra conta."""
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    achados = []
    for o in orgs:
        canais = gql('query { channels(input: {organizationId: %s}) { id name displayName service isDisconnected isLocked } }'
                     % lit(o["id"]))["channels"]
        for c in canais:
            nome = f"{c.get('name', '')} {c.get('displayName', '')}".lower()
            if str(c.get("service", "")).lower() == "instagram" and CONTA in nome:
                achados.append((o["id"], c))
    if not achados:
        raise RuntimeError(f"não há canal do Instagram @{CONTA} conectado neste Buffer")
    org, canal = achados[0]
    if canal.get("isDisconnected") or canal.get("isLocked"):
        raise RuntimeError("o canal do Instagram no Buffer está desconectado ou bloqueado; reconecte pelo site do Buffer")
    return org, canal["id"]


def buffer_posts(org, canal, status, quantos=40):
    consulta = ('query { posts(first: %d, input: {organizationId: %s, sort: [{field: createdAt, direction: desc}], '
                'filter: {status: [%s]}}) { edges { node { id text dueAt channelId status } } } }' % (quantos, lit(org), status))
    nos = [e["node"] for e in gql(consulta)["posts"]["edges"]]
    return [n for n in nos if n.get("channelId") == canal]


def _tipo_buffer(item):
    return {"carrossel": "post", "reel": "reel", "story": "story"}[item["tipo"]]


def _ativos(item):
    if item["tipo"] == "carrossel":
        return ", ".join("{image: {url: %s}}" % lit(url_publica(item, a)) for a in item["arquivos"])
    if item["tipo"] == "reel":
        return "{video: {url: %s}}" % lit(url_publica(item, "reel.mp4"))
    return "{image: {url: %s}}" % lit(url_publica(item, "story.jpg"))


def texto_buffer(item):
    return f"Story {item['data']}" if item["tipo"] == "story" else item.get("legenda", "")


def primeira_linha(item):
    return texto_buffer(item).split("\n", 1)[0].strip()


def criar_post_buffer(canal, item, rascunho=False):
    if rascunho:
        modo = "mode: addToQueue, saveToDraft: true"
    else:
        quando = (agora() + timedelta(minutes=ATRASO_MINUTOS)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        modo = f"mode: customScheduled, dueAt: {lit(quando)}"
    # o Buffer exige shouldShareToFeed em todo post do Instagram; no story não vai ao feed
    meta = "metadata: {instagram: {type: %s, shouldShareToFeed: %s}}" % (
        _tipo_buffer(item), "false" if item["tipo"] == "story" else "true")
    consulta = ("mutation { createPost(input: {text: %s, channelId: %s, schedulingType: automatic, %s, assets: [%s], %s}) "
                "{ ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }"
                % (lit(texto_buffer(item)), lit(canal), modo, _ativos(item), meta))
    r = gql(consulta)["createPost"]
    if "post" not in r:
        raise RuntimeError(f"o Buffer recusou o post: {r.get('message', r)}"[:300])
    return r["post"]["id"]


def buffer_duplicado(item, fila, enviados, reg):
    """Trava contra duplicação no Buffer. Devolve o motivo (texto) se NÃO deve agendar, ou None se pode."""
    if any(i["tipo"] == item["tipo"] and i["data"] == item["data"] and i["chave"] != item["chave"]
           and i["estado"] in ("agendado", "enviado") for i in reg["itens"]):
        return "já há um post deste tipo hoje no registro"
    linha = primeira_linha(item)
    limite = agora() - timedelta(hours=JANELA_HORAS)
    for p in fila:
        if (p.get("text") or "").split("\n", 1)[0].strip() == linha:
            return f"o mesmo post já está na fila do Buffer ({p['id']})"
    for p in enviados or []:
        quando = p.get("dueAt")
        recente = True
        if quando:
            try:
                recente = datetime.fromisoformat(quando.replace("Z", "+00:00")) >= limite
            except ValueError:
                pass
        if recente and (p.get("text") or "").split("\n", 1)[0].strip() == linha:
            return f"o mesmo post já foi enviado pelo Buffer ({p['id']})"
    return None


def publicar_buffer(reg, pendentes):
    try:
        org, canal = buffer_canal()
        fila = buffer_posts(org, canal, "scheduled")
    except Exception as e:
        reg["bloqueio"] = f"Não consegui falar com o Buffer: {str(e)[:220]}"
        aviso(reg["bloqueio"])
        return
    try:
        enviados = buffer_posts(org, canal, "sent", 20)
    except Exception as e:
        enviados = None
        aviso(f"Não consegui listar os envios recentes do Buffer ({str(e)[:120]}); a trava usa a fila e o registro.")
    impressao = hashlib.sha256(buffer_chave().encode()).hexdigest()[:8]
    if reg.get("token", {}).get("impressao") != impressao:
        reg["token"] = {"impressao": impressao, "desde": hoje(), "tipo": "buffer"}
    for item in pendentes:
        if agora() - datetime.fromisoformat(item["criado"]) > timedelta(hours=VALIDADE_HORAS):
            item.update(estado="vencido", motivo=f"não saiu em {VALIDADE_HORAS} horas")
            continue
        if len(fila) >= LIMITE_FILA:
            item["motivo"] = f"fila do Buffer cheia ({len(fila)} de {LIMITE_FILA}); espera vagar"
            log(f"{item['chave']}: {item['motivo']}")
            continue
        motivo = buffer_duplicado(item, fila, enviados, reg)
        if motivo:
            item.update(estado="barrado", motivo=motivo)
            aviso(f"Trava contra duplicação: {item['chave']} não foi agendado ({motivo}).")
            continue
        try:
            item["id"] = criar_post_buffer(canal, item)
            item.update(estado="agendado", quando=agora().isoformat())
            item.pop("motivo", None)
            fila.append({"id": item["id"], "text": texto_buffer(item)})
            log(f"{item['chave']}: agendado no Buffer ({item['id']})")
        except Exception as e:
            item["tentativas"] = item.get("tentativas", 0) + 1
            item["motivo"] = str(e)[:250]
            if item["tentativas"] >= 3:
                item["estado"] = "falhou"
            aviso(f"{item['chave']}: envio ao Buffer falhou ({item['motivo']})")
    # confirma o que já saiu: agendado há mais de 1 hora e que não está mais na fila foi enviado pelo Buffer,
    # menos o que o próprio Buffer marcou com erro. Sem essa lista, o post fica "agendado" e é conferido na próxima vez.
    ids_na_fila = {p["id"] for p in fila}
    vencidos = [i for i in reg["itens"] if i["estado"] == "agendado" and i.get("id") not in ids_na_fila
                and agora() - datetime.fromisoformat(i["quando"]) > timedelta(hours=1)]
    if not vencidos:
        return
    try:
        com_erro = {p["id"] for p in buffer_posts(org, canal, "error")}
    except Exception as e:
        aviso(f"Não consegui ver se algum post falhou dentro do Buffer ({str(e)[:120]}); confiro de novo na próxima rodada.")
        return
    for i in vencidos:
        if i.get("id") in com_erro:
            i.update(estado="falhou", motivo="o Buffer aceitou, mas não conseguiu publicar no Instagram; abra o Buffer e toque em tentar de novo")
            aviso(f"{i['chave']}: {i['motivo']}")
        else:
            i["estado"] = "enviado"


def rascunhos():
    """Ensaio no Buffer: cria RASCUNHOS (não publicam) com a mídia do ensaio, para validar o envio por URL."""
    org, canal = buffer_canal()
    reg_ensaio = {"v": 1}
    so = os.getenv("RASCUNHO_SO", "")
    vistos = set()
    for item in ensaio_itens():
        if (so and item["tipo"] != so) or item["tipo"] in vistos:
            continue
        vistos.add(item["tipo"])
        try:
            print(f"::notice title=Rascunho {item['tipo']}::criado {criar_post_buffer(canal, item, rascunho=True)}", flush=True)
        except Exception as e:
            print(f"::error title=Rascunho {item['tipo']}::{str(e)[:300]}", flush=True)


def ensaio_itens():
    """Itens do ensaio, já hospedados (lê o commit gravado por 'hospedar')."""
    sha = (SAIDA / "_sha.txt").read_text(encoding="utf-8").strip()
    saida = []
    for pasta in sorted(SAIDA.glob("20*")):
        if not pasta.is_dir():
            continue
        tipo = pasta.name.split("-", 3)[3]
        arquivos = sorted(p.name for p in pasta.iterdir())
        saida.append({"chave": pasta.name, "data": "-".join(pasta.name.split("-")[:3]), "tipo": tipo, "titulo": "Ensaio",
                      "arquivos": arquivos, "legenda": f"ENSAIO NOVO, padrão dos Shorts, sem publicar ({tipo})",
                      "url_base": f"https://cdn.jsdelivr.net/gh/{REPO}@{sha}/{pasta.name}"})
    return saida


def limpar_rascunhos(prefixo="ENSAIO", manter=3):
    """Apaga no Buffer os rascunhos de ensaio (texto começando com o prefixo), menos os 'manter' mais recentes, que são os
    do padrão aprovado. Nunca toca em posts agendados ou publicados."""
    org, canal = buffer_canal()
    ensaios = [p for p in buffer_posts(org, canal, "draft", 40) if (p.get("text") or "").startswith(prefixo)]
    apagados = 0
    for p in ensaios[manter:]:        # a lista vem da mais recente para a mais antiga
        r = gql("mutation { deletePost(input: {id: %s}) { ... on DeletePostSuccess { id } ... on MutationError { message } } }"
                % lit(p["id"]))["deletePost"]
        if "id" in r:
            apagados += 1
        else:
            print(f"::warning title=Rascunho::não apagou {p['id']}: {r.get('message')}", flush=True)
    print(f"::notice title=Rascunhos antigos::{apagados} apagado(s); {min(manter, len(ensaios))} do padrão novo mantido(s)", flush=True)


def conferir_buffer():
    if not buffer_chave():
        print("::notice title=Buffer::BUFFER_API_KEY não cadastrada (passo único do proprietário).", flush=True)
        return False
    try:
        org, canal = buffer_canal()
        fila = buffer_posts(org, canal, "scheduled")
        print(f"::notice title=Buffer::chave válida; canal do Instagram @{CONTA} encontrado; {len(fila)} post(s) na fila (limite {LIMITE_FILA}).", flush=True)
    except Exception as e:
        print(f"::error title=Buffer::{str(e)[:300]}", flush=True)
        sys.exit(1)
    return True


def conferir():
    """Só leitura: diz se há chave do Buffer ou token da Meta e o que já existe na conta. Não publica nada."""
    if buffer_chave():
        conferir_buffer()
        return
    if not token():
        print("::notice title=Instagram sem chave::BUFFER_API_KEY não cadastrada (passo único do proprietário: instagram/PASSO_UNICO.md).", flush=True)
        return
    try:
        ig = identidade()
        midias, historias = recentes(ig)
        print(f"::notice title=Instagram token::válido para @{CONTA}; {len(midias)} mídia(s) recente(s), "
              f"histórias {'listadas' if historias is not None else 'sem permissão de listar'}.", flush=True)
    except Exception as e:
        print(f"::error title=Instagram token::{str(e)[:300]}", flush=True)
        sys.exit(1)


def hospedar():
    """Copia as pastas montadas para o ramo de mídia (URLs públicas que o Instagram baixa) e remove as antigas."""
    reg = carregar_registro()
    manter = {i["chave"] for i in reg["itens"] if i["estado"] == "montado"} | {p.name for p in SAIDA.glob("20*") if p.is_dir()}
    pasta = BASE / "_midia"
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir()
    gh = os.getenv("GH_TOKEN", "")
    origem = f"https://x-access-token:{gh}@github.com/{REPO}.git" if gh else f"https://github.com/{REPO}.git"
    def git(*a, check=True):
        return subprocess.run(["git", "-C", str(pasta), *a], capture_output=True, text=True, check=check)
    r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", RAMO_MIDIA, origem, str(pasta)], capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir()
        git("init", "-q", "-b", RAMO_MIDIA)
        git("remote", "add", "origin", origem)
    for d in list(pasta.glob("20*")):
        if d.is_dir() and d.name not in manter:
            shutil.rmtree(d)
    for d in SAIDA.glob("20*"):
        if d.is_dir():
            shutil.copytree(d, pasta / d.name, dirs_exist_ok=True)
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("checkout", "-q", "--orphan", "limpo")
    git("add", "-A")
    if git("status", "--porcelain").stdout.strip():
        git("commit", "-q", "-m", "Midia do Instagram [skip ci]")
        git("push", "-q", "--force", "origin", f"limpo:{RAMO_MIDIA}")
        sha = git("rev-parse", "HEAD").stdout.strip()
        log("Mídia hospedada no ramo " + RAMO_MIDIA + f" ({sha[:7]})")
        SAIDA.mkdir(exist_ok=True)
        (SAIDA / "_sha.txt").write_text(sha, encoding="utf-8")
        for item in reg["itens"]:
            if item["estado"] == "montado":
                item["url_base"] = f"https://cdn.jsdelivr.net/gh/{REPO}@{sha}/{item['chave']}"
        salvar_registro(reg)
    shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    if modo == "montar":
        montar(sys.argv[sys.argv.index("--insumos") + 1] if "--insumos" in sys.argv else "insumos")
    elif modo == "hospedar":
        hospedar()
    elif modo == "conferir":
        conferir()
    elif modo == "rascunhos":
        rascunhos()
    elif modo == "limpar_rascunhos":
        limpar_rascunhos()
    elif modo == "publicar":
        publicar()
    elif modo == "extrair_cenas":
        extrair_cenas(sys.argv[2])
    elif modo == "ensaio_real":
        novos = montar(sys.argv[2], ensaio_real=True)
        for i in novos:
            print(f"::notice title={i['chave']}::{i['estado']} {i.get('arquivos', i.get('motivo'))}", flush=True)
    elif modo == "ensaio":
        novos = montar(None, ensaio_serie=sys.argv[2])
        for i in novos:
            print(f"::notice title={i['chave']}::{i['estado']} {i.get('arquivos', i.get('motivo'))}", flush=True)
    else:
        sys.exit(__doc__)
