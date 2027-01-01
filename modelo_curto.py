"""Modelo do vídeo curto (Short e Reel), pedido pelo proprietário em 01/01/2027.

1. Abertura: a primeira frase falada ocupa a tela, palavra por palavra, sem legenda.
2. Mensagem: as imagens deslizam de uma para a outra, com a legenda de sempre embaixo.
3. Duas ou três palavras fortes enchem a tela por um segundo, na hora em que são ditas.
4. Fim: uma pergunta para quem assiste.

Cores do canal (dourado, branco e escuro). Tema de dor, luto, ansiedade ou oração entra devagar; recomeço e coragem, com salto.
Qualquer problema levanta erro, e o agente monta o Short do jeito antigo: o vídeo do dia nunca depende deste arquivo.
"""
import re
import subprocess
import unicodedata
from pathlib import Path

from PIL import ImageFont

import legendas

MARCA = "modelo-curto-2"                # vai dentro do mp4: o Reel lê e não repete título nem tela de fechamento
L, A, QPS = 1080, 1920, 30
LETRA = legendas.PASTA_FONTES / "Anton-Regular.ttf"
LETRA_NOME = "Anton"
ALTURA_LINHA, TOPO, CAIXA = 1.507, 1.177, 0.860      # medidas da Anton, em relação ao corpo
DOURADO, BRANCO, ESCURO = "&H78D7FF&", "&HFFFFFF&", "&H1A100C&"     # o ASS usa azul, verde, vermelho
PERGUNTA_PADRAO = "Como está o seu coração hoje?"
CONVITE = "Responda nos comentários"

CALMO = re.compile(
    r"\b(luto|mort[eo]s?|morr\w+|ansie\w+|ansios\w+|medos?|dor|dores|chor\w+|lágrimas?|solid\w+|sozinh\w+|culpa\w*|vergonha|trist\w+|"
    r"depress\w+|desist\w+|cans\w+|angústia\w*|aflit\w+|afliç\w+|silêncio|oraç\w+|orar|orando|descans\w+|sofr\w+|perda|saudades?|noite|paz|"
    r"ferid\w+|abandon\w+|doente|doença)\b", re.I)
FORTES = ("Deus Jesus Cristo Senhor graça perdão perdoar fé esperança amor paz medo culpa verdade coração cruz vida salvação arrependimento "
          "recomeçar recomeço coragem descanso descansar força vergonha orgulho liberdade livre luz confiar confiança silêncio Pai filho "
          "misericórdia propósito vitória sozinho sozinha ansiedade dor").lower().split()


def _nua(p):
    return re.sub(r"^\W+|\W+$", "", p).lower()


def _maiuscula(p):
    """Palavra da letra gigante: sem vírgula, ponto ou aspas; '?' e '!' ficam."""
    return re.sub(r"[^\w?!:%-]", "", p.replace(":", "") if not re.search(r"\d:\d", p) else p).upper()


def eh_calmo(*textos):
    return len(CALMO.findall(" ".join(textos))) >= 2


CITADOS = {"Deus", "Jesus", "Cristo", "Senhor", "Pai", "Espírito", "Santo", "Bíblia", "Ele", "Dele", "Nele", "Lhe", "Te", "Teu", "Tua",
           "Igreja", "Natal", "Páscoa", "Palavra", "Salvador", "Reino", "Evangelho"}


def _depende_do_resto(f, falado):
    """A pergunta não fala com quem assiste, ou só faz sentido para quem ouviu a mensagem inteira? ("Vamos orar juntos?", "Como viver isso?", "a história da Camila?")"""
    nomes = set(re.findall(r"(?<=\s)[A-ZÀ-Ú]\w+", f)) - CITADOS
    return bool(not re.search(r"(?i)\b(você|vocês|seus?|suas?)\b", f) or re.match(r"(?i)vamos\b", f) or ":" in f
                or re.search(r"(?i)\b(n?isso|disso|n?isto|disto|aquilo|[nd]?ess[ae]s?|[nd]?est[ae]s? (?:promessa|palavra|texto|história|passagem|versículo)s?|"
                             r"[nd]?aquel[ae]s?|texto|versículo|passagem)\b", f)
                or any(n not in falado for n in nomes))


def pergunta_final(paragrafos, falado):
    """Pergunta do próprio texto que ainda não foi dita neste Short; sem nenhuma, a pergunta de sempre do canal.
    Vazio quando o trecho já termina perguntando."""
    if falado.rstrip().rstrip('"”').endswith("?"):
        return ""
    frases = [f.strip() for p in paragrafos for f in re.split(r"(?<=[.!?])\s+", p.strip())]
    boas = [f for f in frases if f.endswith("?") and 12 <= len(f) <= 75 and f not in falado
            and not re.match(r"(?i)(mas|e|então|por isso|ele|ela|eles|elas|isso|porque|ou)\b", f) and not _depende_do_resto(f, falado)]
    return boas[-1] if boas else PERGUNTA_PADRAO


# ---------------------------------------------------------------- tempo
def linha_do_tempo(falas):
    """falas: [(audio, duração)]. Devolve [(início, fim, palavra)] contando do começo do vídeo."""
    palavras, t = [], 0.0
    for audio, dur in falas:
        marcas = legendas.TEMPOS.get(str(audio))
        if not marcas:
            raise RuntimeError("a voz não trouxe o tempo das palavras")
        palavras += [(t + a, t + b, p) for a, b, p in marcas]
        t += dur
    return palavras


def _fim_de_frase(p):
    return p.rstrip('"”\'').endswith((".", "?", "!", "…"))


def fim_do_gancho(palavras):
    """Quantas palavras entram na abertura: a primeira frase, se couber em 5 segundos; senão, até a última pausa antes disso."""
    pausa = 0
    for i, (_, fim, p) in enumerate(palavras):
        if fim > 5.0 or i >= 14:
            break
        if _fim_de_frase(p):
            if fim >= 1.0:
                return i + 1
        elif p.endswith((",", ";", ":")) and fim >= 1.2:
            pausa = i + 1
    return pausa or max(2, sum(f <= 3.3 for _, f, _ in palavras))


def escolher_fortes(palavras, inicio, sugeridas, maximo=3, distancia=2.6):
    """Índices das palavras que vão encher a tela: as que a IA sugeriu; sem elas, as do vocabulário da fé."""
    if inicio >= len(palavras):
        return []
    livre, limite = palavras[inicio][0] + 0.7, palavras[-1][1]
    notas = []
    pedidas = [_nua(s) for s in (sugeridas or []) if isinstance(s, str)]
    for i in range(inicio, len(palavras)):
        a, _, p = palavras[i]
        n = _nua(p)
        if a < livre or len(n) < 2 or not n.isalpha():
            continue
        nota = (4 if n in pedidas and len(n) > 3 else 0) + (2 if n in FORTES else 0)
        if not nota:
            continue
        pausa = (palavras[i + 1][0] - a) if i + 1 < len(palavras) else 9
        notas.append((-(nota + (1 if pausa >= 0.7 else 0)), i))
    escolhidos, ditas = [], set()
    for _, i in sorted(notas):
        n = _nua(palavras[i][2])
        if n in ditas or any(abs(palavras[i][0] - palavras[j][0]) < distancia for j in escolhidos):
            continue
        escolhidos.append(i)
        ditas.add(n)
        if len(escolhidos) >= (maximo if limite > 11 else 2):
            break
    return sorted(escolhidos)


# ---------------------------------------------------------------- letra gigante
def _medir(texto):
    return ImageFont.truetype(str(LETRA), 1000).getlength(texto) / 1000


def _sobras(texto):
    """Quanto acento e cedilha passam da caixa da letra, em relação ao corpo."""
    nfd = unicodedata.normalize("NFD", texto)
    return (0.212 if re.search("[\u0300-\u0304\u0308]", nfd) else 0.0), (0.25 if "\u0327" in nfd else 0.0)


def compor(palavras, largura=920, altura=1130, maior=360):
    """Testa linhas mais curtas e mais compridas e fica com o arranjo que mais enche a tela."""
    opcoes = [_empilhar(palavras, largura, altura, maior, alvo) for alvo in range(7, 19)]
    return max(opcoes, key=lambda o: sum(_medir(" ".join(i[1] for i in itens)) * corpo * corpo * estica for corpo, estica, _, itens in o[0]))


def _empilhar(palavras, largura, altura, maior, alvo):
    """Empilha as palavras em linhas que enchem a largura. Devolve [(corpo, estica, base_y, [(i, texto, centro_x)])], com y a partir de 0."""
    textos = [_maiuscula(p) for p in palavras]
    linhas, atual = [], []
    for i, t in enumerate(textos):
        if not t:
            continue
        if atual and len(" ".join(textos[k] for k in atual)) + 1 + len(t) > alvo and len(" ".join(textos[k] for k in atual)) > 2:
            linhas.append(atual)
            atual = []
        atual.append(i)
    if atual:
        if linhas and len("".join(textos[k] for k in atual)) <= 2:
            linhas[-1] += atual
        else:
            linhas.append(atual)
    espaco, saida, y = 0.14, [], 0.0
    for idx in linhas:
        larg = sum(_medir(textos[k]) for k in idx) + espaco * (len(idx) - 1)
        corpo = min(largura / larg, maior / CAIXA)
        estica = min(1.3, max(1.0, 215 / (corpo * CAIXA)))
        cima, baixo = _sobras("".join(textos[k] for k in idx))
        y += (cima + CAIXA) * corpo * estica
        x, itens = (L - larg * corpo) / 2, []
        for k in idx:
            w = _medir(textos[k]) * corpo
            itens.append([k, textos[k], x + w / 2])
            x += w + espaco * corpo
        saida.append([corpo, estica, y, itens])
        y += baixo * corpo * estica + 40
    total = y - 40
    if total > altura:                    # não coube: diminui tudo por igual, em volta do centro
        f = altura / total
        for linha in saida:
            linha[0] *= f
            linha[2] *= f
            for it in linha[3]:
                it[2] = L / 2 + (it[2] - L / 2) * f
        total = altura
    return saida, total


def _centro(base_y, corpo, estica):
    """Do pé da letra para o centro da caixa que o ASS usa no alinhamento 5."""
    return base_y - (TOPO - ALTURA_LINHA / 2) * corpo * estica


def _fala(ini, fim, camada, texto):
    return f"Dialogue: {camada},{legendas._relogio(ini)},{legendas._relogio(fim)},G,,0,0,0,,{texto}"


def _entrada(calmo, x, y, lado, sx, sy):
    """Animação de chegada: no tema calmo a palavra sobe devagar; no vivo, ela salta."""
    if calmo:
        return f"\\move({x:.0f},{y + 46:.0f},{x:.0f},{y:.0f},0,420)\\fad(330,0)\\fscx{sx:.0f}\\fscy{sy:.0f}"
    return (f"\\pos({x:.0f},{y:.0f})\\fscx{sx * .55:.0f}\\fscy{sy * .55:.0f}\\frz{5 * lado}"
            f"\\t(0,110,\\fscx{sx * 1.10:.0f}\\fscy{sy * 1.10:.0f}\\frz{-1.5 * lado})\\t(110,200,\\fscx{sx:.0f}\\fscy{sy:.0f}\\frz0)")


def _veu(ini, fim, forca, calmo):
    """Escurece a imagem atrás da letra gigante. forca: 0 (nada) a 1 (preto)."""
    e, s = (350, 300) if calmo else (90, 140)
    e = 0 if ini <= 0 else e
    return _fala(ini, fim, 1, f"{{\\an7\\pos(0,0)\\bord0\\shad0\\1c{ESCURO}\\1a&H{int(255 * (1 - forca)):02X}&\\fad({e},{s})\\p1}}"
                              f"m 0 0 l {L} 0 {L} {A} 0 {A}{{\\p0}}")


def gigante(palavras, fim, calmo, centro=860, primeira_ja=False, altura=1130):
    """Palavras empilhadas, cada uma entrando quando é dita. A última linha sai em dourado."""
    linhas, total = compor([p for _, _, p in palavras], altura=altura)
    topo, eventos = centro - total / 2, []
    for n, (corpo, estica, base, itens) in enumerate(linhas):
        cor = DOURADO if n == len(linhas) - 1 and len(linhas) > 1 else BRANCO
        for k, texto, x in itens:
            ini = palavras[k][0]
            ja = primeira_ja and n == 0                # o vídeo já começa com a primeira linha na tela
            y = _centro(topo + base, corpo, estica)
            anima = (f"\\pos({x:.0f},{y:.0f})\\fscx100\\fscy{100 * estica:.0f}" if ja else
                     _entrada(calmo, x, y, -1 if k % 2 else 1, 100, 100 * estica))
            eventos.append(_fala(0 if ja else max(0, ini - 0.04), fim, 3,
                                 f"{{\\an5{anima}\\fs{corpo * ALTURA_LINHA:.0f}\\1c{cor}}}{texto}"))
    return eventos


def paginas(palavras, maximo=8):
    """Divide uma abertura comprida em duas telas, de preferência na vírgula."""
    if len(palavras) <= maximo:
        return [palavras]
    meio = len(palavras) / 2
    cortes = [i + 1 for i, (_, _, p) in enumerate(palavras[:-2]) if p.endswith((",", ";", ":")) and i >= 1]
    c = min(cortes, key=lambda i: abs(i - meio)) if cortes else round(meio)
    return [palavras[:c], palavras[c:]]


def palavra_cheia(palavra, ini, fim, calmo):
    """Uma palavra só, de ponta a ponta. No tema vivo, duas cópias vazadas correm em sentidos opostos atrás dela."""
    t = re.sub(r"[?!]", "", _maiuscula(palavra))
    corpo = min(960 / _medir(t), 620)
    estica = min(2.1, max(1.0, 470 / (corpo * CAIXA)))
    y = _centro(850 - _sobras(t)[1] * corpo * estica * 0.7 + CAIXA * corpo * estica / 2, corpo, estica)
    fs, sy = corpo * ALTURA_LINHA, 100 * estica
    eventos = [_veu(ini, fim, 0.68, calmo)]
    if calmo:
        eventos.append(_fala(ini, fim, 3, f"{{\\an5\\pos({L / 2:.0f},{y:.0f})\\fad(260,220)\\fs{fs:.0f}\\1c{DOURADO}\\fscx94\\fscy{sy * .94:.0f}"
                                          f"\\t(0,{int((fim - ini) * 1000)},\\fscx100\\fscy{sy:.0f})}}{t}"))
        return eventos
    passo = (CAIXA + 0.10 + sum(_sobras(t))) * corpo * estica
    for s in (-1, 1):
        eventos.append(_fala(ini, fim, 2, f"{{\\an5\\move({L / 2 - 170 * s:.0f},{y + s * passo:.0f},{L / 2 + 90 * s:.0f},{y + s * passo:.0f})"
                                          f"\\fad(80,110)\\fs{fs:.0f}\\fscy{sy:.0f}\\1a&HFF&\\3c{DOURADO}\\3a&H50&\\bord3\\shad0}}{t}"))
    eventos.append(_fala(ini, fim, 3, f"{{\\an5{_entrada(False, L / 2, y, 1, 100, sy)}\\fad(0,110)\\fs{fs:.0f}\\1c{DOURADO}}}{t}"))
    return eventos


def legenda_normal(palavras, fortes, janelas):
    """A mesma legenda do canal, sem repetir embaixo a palavra que está enchendo a tela."""
    corpo, trechos, atual = 136, [], []
    for i, w in enumerate(palavras):
        if i in fortes:
            trechos.append(atual)
            atual = []
        else:
            atual.append(w)
    trechos.append(atual)
    grupos = [g for t in trechos if t for g in legendas._grupos(t, 3, 13)]
    textos = [[legendas._limpo(p).upper() for _, _, p in g] for g in grupos]
    escalas = legendas._escala([" ".join(t) for t in textos], corpo, L - 140)
    paradas = sorted([g[0][0] for g in grupos] + [a for a, _ in janelas])
    eventos = []
    for g, grupo in enumerate(grupos):
        cheio, menor = escalas[g], int(escalas[g] * 0.88)
        limite = min((p for p in paradas if p > grupo[0][0] + 0.01), default=1e9)
        saida = min(limite, grupo[-1][1] + 0.3)
        for i, (ini, _, _) in enumerate(grupo):
            fim = min(grupo[i + 1][0] if i + 1 < len(grupo) else saida, saida)
            if fim <= ini:
                continue
            texto = " ".join(f"{{\\c{legendas.DESTAQUE}}}{p}{{\\c{legendas.BRANCO}}}" if k == i else p for k, p in enumerate(textos[g]))
            entra = (f"{{\\fscx{menor}\\fscy{menor}\\t(0,90,\\fscx{cheio}\\fscy{cheio})}}" if i == 0 else f"{{\\fscx{cheio}\\fscy{cheio}}}")
            eventos.append(f"Dialogue: 4,{legendas._relogio(ini)},{legendas._relogio(fim)},Fala,,0,0,0,,{entra}{texto}")
    return eventos


def escrever_ass(destino, palavras, n_gancho, fortes, calmo, t_pergunta, pergunta, total):
    """Junta tudo em um arquivo de legenda. Devolve (fim da abertura, janelas das palavras cheias)."""
    estilo = ("&H00FFFFFF,&H00FFFFFF,&H00000000,&H60000000,0,0,0,0,100,100,0,0,1")
    linhas = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {L}", f"PlayResY: {A}", "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
              "[V4+ Styles]",
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
              "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
              f"Style: Fala,{legendas.FONTE_NOME},136,{estilo},6,4,2,60,60,560,1",
              f"Style: G,{LETRA_NOME},100,{estilo},5,5,5,0,0,0,1",
              f"Style: Convite,{legendas.FONTE_NOME},66,{estilo},4,2,5,60,60,0,1",
              "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    abertura, corpo = palavras[:n_gancho], palavras[n_gancho:]
    fim_gancho = min(abertura[-1][1] + 0.30, corpo[0][0] - 0.02) if corpo else abertura[-1][1] + 0.30
    if not corpo and not pergunta:        # a fala inteira é a abertura: a letra fica até o fim
        fim_gancho = total
    telas = paginas(abertura)
    linhas.append(_veu(0, fim_gancho, 0.55, calmo))
    for n, tela in enumerate(telas):
        fim = telas[n + 1][0][0] - 0.05 if n + 1 < len(telas) else fim_gancho
        linhas += gigante(tela, fim, calmo, primeira_ja=n == 0)
    janelas = []
    for i in fortes:
        ini = palavras[i][0] - 0.04
        seguinte = palavras[i + 1][0] if i + 1 < len(palavras) else t_pergunta
        fim = min(ini + (1.25 if calmo else 1.05), max(ini + 0.75, seguinte + 0.30), t_pergunta)
        janelas.append((ini, fim))
        linhas += palavra_cheia(palavras[i][2], ini, fim, calmo)
    linhas += legenda_normal([p for p in corpo if p[0] < t_pergunta], {i - n_gancho for i in fortes}, janelas + [(t_pergunta, total)])
    if pergunta:
        linhas.append(_veu(t_pergunta - 0.1, total + 0.5, 0.66, calmo))
        linhas += gigante(pergunta, total + 0.5, calmo, centro=815, altura=1000)
        entra = min(total - 1.0, pergunta[-1][1] + 0.1)
        linhas.append(f"Dialogue: 4,{legendas._relogio(entra)},{legendas._relogio(total + 0.5)},Convite,,0,0,0,,"
                      f"{{\\pos({L // 2},1440)\\fad(250,0)}}{CONVITE}")
    if sum(x.startswith("Dialogue: 3") for x in linhas) < 1:
        raise RuntimeError("o vídeo sairia sem letra na tela")
    Path(destino).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return fim_gancho, janelas


# ---------------------------------------------------------------- imagens
def cortes_de_cena(itens, extras, duracoes, total, t_pergunta=None, final=None):
    """[(fundo, início, fim)]: a fala comprida ganha uma segunda imagem no meio. O último fundo segue até o fim."""
    cenas, t = [], 0.0
    for i, item in enumerate(itens):
        fim = t + duracoes[i] if i + 1 < len(itens) else total
        extra = extras.get(i)
        if extra and fim - t >= 3.2:
            meio = t + (fim - t) * 0.5
            cenas += [(item["fundo"], t, meio), (extra, meio, fim)]
        else:
            cenas.append((item["fundo"], t, fim))
        t = fim
    if final and t_pergunta and t_pergunta - cenas[-1][1] >= 1.2 and total - t_pergunta >= 1.2:      # a pergunta ganha a imagem dela
        cenas[-1:] = [(cenas[-1][0], cenas[-1][1], t_pergunta), (final, t_pergunta, total)]
    juntas = []
    for c in cenas:                       # a mesma imagem em seguida não desliza sobre ela mesma
        if juntas and str(juntas[-1][0][1]) == str(c[0][1]):
            juntas[-1] = (juntas[-1][0], juntas[-1][1], c[2])
        else:
            juntas.append(c)
    return juntas


def _clipe(agente, n, fundo, dur, destino):
    """Um fundo pronto em 1080x1920, com movimento de câmera e a luz aberta."""
    tipo, caminho = fundo
    quadros = int(dur * QPS) + 2
    if tipo == "video":
        entrada = ["-stream_loop", "-1", "-i", str(caminho)]
        vf = f"scale={L}:{A}:force_original_aspect_ratio=increase,crop={L}:{A},fps={QPS},setsar=1"
    else:
        entrada = ["-i", str(caminho)]
        z = f"1+0.16*on/{quadros}" if n % 2 == 0 else f"1.16-0.16*on/{quadros}"
        vf = (f"scale={L * 2}:{A * 2}:force_original_aspect_ratio=increase:flags=lanczos,crop={L * 2}:{A * 2},"
              f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*0.42':d={quadros}:s={L}x{A}:fps={QPS},setsar=1")
    if tipo in ("arte", "video"):
        vf += f",eq=gamma={agente._clarear(tipo, caminho)}:saturation=1.12:contrast=1.06"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entrada, "-vf", vf + ",format=yuv420p", "-an", "-frames:v", str(quadros),
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", str(destino)], check=True, timeout=300)


def _trilho(cenas, calmo):
    """Filtro do ffmpeg: cada imagem empurra a anterior para fora, com aceleração suave. Entradas 0..n-1 são os clipes."""
    d = 0.75 if calmo else 0.42
    d = min(d, *[(f - i) * 0.6 for _, i, f in cenas])
    def e(ini):
        p = f"clip((t-{ini:.3f})/{d:.3f},0,1)"
        return f"({p}*{p}*(3-2*{p}))"
    filtro, antes = [f"color=c=0x0c101a:s={L}x{A}:r={QPS}:d={cenas[-1][2] + 0.2:.3f}[q0]"], "q0"
    for n, (_, ini, fim) in enumerate(cenas):
        de, ate = (ini - d / 2 if n else 0.0), (fim + d / 2 if n + 1 < len(cenas) else fim + 1)
        sobe = not calmo and n % 3 == 2          # de vez em quando a próxima vem de baixo, para não ficar previsível
        sai_sobe = not calmo and (n + 1) % 3 == 2
        x = y = "0"
        if n:
            entra = f"(1-{e(de)})"
            x, y = ("0", f"{A}*{entra}") if sobe else (f"{L}*{entra}", "0")
        if n + 1 < len(cenas):
            sai = f"-{e(fim - d / 2)}"
            x, y = (x, f"{y}+{A}*({sai})") if sai_sobe else (f"{x}+{L}*({sai})", y)
        filtro.append(f"[{n}:v]setpts=PTS-STARTPTS+{de:.3f}/TB[c{n}]")
        filtro.append(f"[{antes}][c{n}]overlay=x='{x}':y='{y}':eval=frame:eof_action=pass:enable='between(t,{de:.3f},{ate:.3f})'[q{n + 1}]")
        antes = f"q{n + 1}"
    return filtro, antes, d


def distribuir(itens, reservas, duracoes, nota_minima):
    """Espalha os fundos aprovados para o vídeo não repetir imagem. Devolve ({posição: segunda imagem}, imagem da pergunta)."""
    sobra, usados = [], set()
    for r in reservas:
        f = r.get("melhor")
        if f and r.get("nota", -1) >= nota_minima and str(f[1]) not in {str(s[1]) for s in sobra} | {str(i["fundo"][1]) for i in itens}:
            sobra.append(f)
    for item in itens:
        repetido = str(item["fundo"][1]) in usados
        if sobra and (repetido or item["fundo"][0] == "imagem"):
            item["fundo"] = sobra.pop(0)
        usados.add(str(item["fundo"][1]))
    extras = {}
    for i in sorted(range(len(itens)), key=lambda i: -duracoes[i]):
        if sobra and duracoes[i] >= 3.2:
            extras[i] = sobra.pop(0)
    return extras, (sobra.pop(0) if sobra else None)


def montar(agente, m, itens, reservas, pasta, destino, fortes=None, nota_minima=6):
    """itens: [{'trecho', 'fundo', 'audio'}] na ordem da fala. reservas: fundos a mais, já conferidos pelo revisor. Devolve o arquivo montado."""
    pasta = Path(pasta)
    duracoes = [agente.duracao_audio(i["audio"]) for i in itens]
    fala = sum(duracoes)
    palavras = linha_do_tempo([(i["audio"], d) for i, d in zip(itens, duracoes)])
    texto = " ".join(i["trecho"] for i in itens)
    calmo = eh_calmo(m.get("titulo", ""), texto)
    audios, tempos, pergunta, t_pergunta, total = [i["audio"] for i in itens], list(duracoes), [], fala, fala
    frase = pergunta_final(m.get("paragrafos") or [], texto)
    if frase:
        voz = pasta / "short_pergunta.mp3"
        agente.narrar(frase, voz, muse=bool(m.get("muse")))
        pergunta = linha_do_tempo([(voz, 0)])
        pergunta = [(t_pergunta + a, t_pergunta + b, p) for a, b, p in pergunta]
        audios.append(voz)
        tempos.append(agente.duracao_audio(voz))
        total = fala + tempos[-1] + 1.2
    else:                                 # o trecho já termina perguntando: essa última pergunta é a que enche a tela
        ultima = max((k + 1 for k, (_, _, p) in enumerate(palavras[:-1]) if _fim_de_frase(p)), default=0)
        if 0 < ultima and len(palavras) - ultima <= 14:
            pergunta, palavras = palavras[ultima:], palavras[:ultima]
            t_pergunta = pergunta[0][0]
        total = fala + 1.2
    n = min(fim_do_gancho(palavras), len(palavras))
    idx = escolher_fortes(palavras, n, fortes)
    ass = pasta / "short_modelo.ass"
    fim_gancho, janelas = escrever_ass(ass, palavras, n, idx, calmo, t_pergunta, pergunta, total)
    extras, final = distribuir(itens, reservas, duracoes, nota_minima)
    cenas = cortes_de_cena(itens, extras, duracoes, total, t_pergunta, final)
    filtro, saida, d = _trilho(cenas, calmo)
    clipes = []
    for k, (fundo, ini, fim) in enumerate(cenas):
        clipes.append(pasta / f"short_fundo{k:03}.mp4")
        _clipe(agente, k, fundo, fim - ini + d + 0.3, clipes[-1])
    tela = pasta / "short_rodape.png"
    agente.criar_tela_short("", m.get("referencia") or "", tela)
    entradas = [x for c in clipes for x in ("-i", str(c))] + ["-loop", "1", "-framerate", str(QPS), "-i", str(tela)]
    k = len(clipes)
    for a in audios:
        entradas += ["-i", str(a)]
    filtro.append(f"[{k}:v]format=rgba[r]")
    filtro.append(f"[{saida}][r]overlay=0:0:enable='between(t,{fim_gancho:.2f},{t_pergunta:.2f})',{legendas.filtro(ass)},format=yuv420p[v]")
    filtro.append("".join(f"[{k + 1 + i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{tempos[i]:.3f},asetpts=PTS-STARTPTS[a{i}];" for i in range(len(audios)))
                  + "".join(f"[a{i}]" for i in range(len(audios))) + f"concat=n={len(audios)}:v=0:a=1,apad[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas, "-filter_complex", ";".join(filtro), "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                    "-metadata", f"comment={MARCA}", "-t", f"{total:.2f}", str(destino)], check=True, timeout=900)
    feito = agente.duracao_audio(destino)
    if abs(feito - total) > 0.6:
        raise RuntimeError(f"saiu com {feito:.1f}s em vez de {total:.1f}s")
    print(f"Modelo novo do Short: {total:.1f}s, {'calmo' if calmo else 'vivo'}, {len(cenas)} imagens, abertura com {n} palavras, "
          f"em destaque: {', '.join(_nua(palavras[i][2]) for i in idx) or 'nenhuma'}; pergunta: "
          f"{' '.join(p for _, _, p in pergunta) or 'nenhuma'}")
    return Path(destino)


def eh_deste_modelo(video):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, check=True, timeout=60)
        return MARCA in r.stdout
    except Exception:
        return False
