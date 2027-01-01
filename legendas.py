"""Narração com o Speech SDK da Azure e legendas sincronizadas palavra por palavra.

Se o SDK faltar ou falhar, o agente volta para a narração anterior e o texto fixo na tela.
"""
import os
import re
import threading
import xml.sax.saxutils as saxutils
from pathlib import Path

# Momentos de cada palavra, por arquivo de áudio: {caminho: [(inicio_s, fim_s, palavra)]}
TEMPOS = {}

DESTAQUE = "&H78D7FF&"  # dourado (o formato ASS usa azul, verde, vermelho)
BRANCO = "&HFFFFFF&"

# Letra da legenda: vai junto com o código, então sai igual em qualquer máquina. Licença livre em fontes/Montserrat-OFL.txt
PASTA_FONTES = Path(__file__).resolve().parent / "fontes"
FONTE_ARQUIVO = PASTA_FONTES / "Montserrat-Black.ttf"
FONTE_NOME = "Montserrat Black"
FONTE_ALTURA = 1.562  # altura da linha dessa letra (o tamanho no ASS é o da linha, não o do corpo)


def ssml(texto, voz, velocidade="-8%", tom="-6%"):
    """Fala de pregação: pausa entre as frases, e a pergunta um pouco mais lenta, com pausa maior."""
    frases = [f for f in re.split(r"(?<=[.!?…])\s+", texto.strip()) if f]
    partes = []
    for i, frase in enumerate(frases):
        pergunta = frase.rstrip('"”\'').endswith("?")
        rate = f"{int(velocidade.rstrip('%')) - 3:+d}%" if pergunta else velocidade
        partes.append(f"<prosody rate='{rate}' pitch='{tom}'>{saxutils.escape(frase)}</prosody>")
        if i < len(frases) - 1:
            partes.append(f"<break time='{550 if pergunta else 350}ms'/>")
    return ("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='pt-BR'>"
            f"<voice name='{voz}'>{''.join(partes)}<break time='200ms'/></voice></speak>")


def casar(texto, marcas, duracao=None):
    """Liga as marcas da voz [(inicio, fim, palavra)] às palavras do texto, mantendo a pontuação.

    Palavra sem marca própria (número lido por extenso, por exemplo) ganha um tempo intermediário.
    """
    tokens = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", texto)]
    inicio, fim = [None] * len(tokens), [None] * len(tokens)
    cursor, baixo = 0, texto.lower()
    for t0, t1, palavra in marcas:
        p = palavra.strip().lower()
        pos = baixo.find(p, cursor) if p else -1
        if pos < 0 or pos - cursor > 40:
            continue
        cursor = pos + len(p)
        for i, (a, b, _) in enumerate(tokens):
            if a <= pos < b:
                inicio[i] = t0 if inicio[i] is None else min(inicio[i], t0)
                fim[i] = t1 if fim[i] is None else max(fim[i], t1)
                break
    if not any(v is not None for v in inicio):
        return []
    total = duracao or max(v for v in fim if v is not None)
    i = 0
    while i < len(tokens):
        if inicio[i] is not None:
            i += 1
            continue
        j = i
        while j < len(tokens) and inicio[j] is None:
            j += 1
        de = fim[i - 1] if i else 0.0
        ate = inicio[j] if j < len(tokens) else total
        passo = max(0.0, ate - de) / (j - i)
        for k in range(i, j):
            inicio[k], fim[k] = de + passo * (k - i), de + passo * (k - i + 1)
        i = j
    return [(inicio[i], fim[i], tokens[i][2]) for i in range(len(tokens))]



def com_limite(funcao, segundos):
    """Roda 'funcao' e desiste se passar do tempo (a chamada do SDK pode travar sem erro).
    A falha faz o agente usar a voz de reserva, em vez de ficar parado até o fim do job."""
    saida = {}

    def rodar():
        try:
            saida["valor"] = funcao()
        except BaseException as e:  # repassa o erro original para quem chamou
            saida["erro"] = e

    fio = threading.Thread(target=rodar, daemon=True)
    fio.start()
    fio.join(segundos)
    if fio.is_alive():
        raise TimeoutError(f"a síntese de voz passou de {segundos}s e foi abandonada")
    if "erro" in saida:
        raise saida["erro"]
    return saida["valor"]


def sintetizar(texto, destino, voz, velocidade="-8%", tom="-6%"):
    """Gera o MP3 e guarda os tempos das palavras. Levanta erro se não conseguir."""
    import azure.cognitiveservices.speech as sdk

    chave, regiao = os.getenv("AZURE_SPEECH_KEY"), os.getenv("AZURE_SPEECH_REGION")
    if not (chave and regiao):
        raise RuntimeError("AZURE_SPEECH_KEY ou AZURE_SPEECH_REGION não definida.")
    config = sdk.SpeechConfig(subscription=chave.strip(), region=regiao.strip())
    config.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Audio24Khz160KBitRateMonoMp3)
    sintetizador = sdk.SpeechSynthesizer(speech_config=config, audio_config=None)
    marcas = []

    def marcar(evento):
        if evento.boundary_type == sdk.SpeechSynthesisBoundaryType.Word:
            comeco = evento.audio_offset / 1e7
            marcas.append((comeco, comeco + evento.duration.total_seconds(), evento.text))

    sintetizador.synthesis_word_boundary.connect(marcar)
    resultado = com_limite(lambda: sintetizador.speak_ssml_async(ssml(texto, voz, velocidade, tom)).get(), 90)
    if resultado.reason != sdk.ResultReason.SynthesizingAudioCompleted:
        detalhe = getattr(resultado, "cancellation_details", None)
        raise RuntimeError(f"síntese não concluída: {getattr(detalhe, 'error_details', resultado.reason)}")
    palavras = casar(texto, sorted(marcas))
    if not palavras:
        raise RuntimeError("a voz não informou os tempos das palavras")
    Path(destino).write_bytes(resultado.audio_data)
    TEMPOS[str(destino)] = palavras


def tem(audio):
    return str(audio) in TEMPOS


def _grupos(palavras, max_palavras, max_letras):
    """Blocos curtos de legenda, quebrando de preferência na pontuação."""
    grupo, letras = [], 0
    for item in palavras:
        if grupo and (len(grupo) >= max_palavras or letras + 1 + len(item[2]) > max_letras):
            yield grupo
            grupo, letras = [], 0
        grupo.append(item)
        letras += len(item[2]) + (1 if letras else 0)
        palavra = item[2].rstrip('"”\'')
        # fim de frase sempre fecha o bloco, para não misturar com o começo da próxima
        if palavra.endswith((".", "?", "!", "…")) or (palavra.endswith((";", ":", ",")) and len(grupo) >= 2):
            yield grupo
            grupo, letras = [], 0
    if grupo:
        yield grupo


def _relogio(segundos):
    c = max(0, round(segundos * 100))
    return f"{c // 360000}:{c // 6000 % 60:02}:{c // 100 % 60:02}.{c % 100:02}"


def _limpo(palavra):
    return palavra.replace("\\", "/").replace("{", "(").replace("}", ")")


def _escapar(caminho):
    return str(caminho).replace("\\", "/").replace(":", "\\:")


def filtro(arquivo):
    """Filtro do ffmpeg que desenha a legenda, já com a pasta da nossa letra."""
    return f"ass={_escapar(arquivo)}:fontsdir={_escapar(PASTA_FONTES)}"


def _escala(textos, corpo, util):
    """Quanto encolher (em %) cada bloco que não couber na largura da tela, por ter palavra muito comprida."""
    try:
        from PIL import ImageFont
        letra = ImageFont.truetype(str(FONTE_ARQUIVO), 1000)
        return [min(100, int(100 * util / max(1, letra.getlength(t) * corpo / FONTE_ALTURA / 1000))) for t in textos]
    except Exception as e:  # sem medir, a legenda sai no tamanho normal
        print(f"::warning::Não consegui medir a legenda ({str(e)[:100]})", flush=True)
        return [100] * len(textos)


def ass(audio, destino, tamanho, direita=0):
    """Escreve a legenda (ASS) do áudio: maiúsculas grossas, poucas palavras por vez e a palavra falada em dourado.
    direita: largura que fica livre para o apresentador, no canto. Devolve False se não houver tempos."""
    palavras = TEMPOS.get(str(audio))
    if not palavras:
        return False
    largura, altura = tamanho
    em_pe = altura > largura
    corpo, margem, contorno = (136, 560, 6) if em_pe else (104, 120, 5)
    max_palavras, max_letras = (3, 13) if em_pe else (5, 26)
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {largura}", f"PlayResY: {altura}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Fala,{FONTE_NOME},{corpo},&H00FFFFFF,&H00FFFFFF,&H00000000,&H60000000,0,0,0,0,"
        f"100,100,0,0,1,{contorno},4,2,60,{60 + direita},{margem},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    grupos = list(_grupos(palavras, max_palavras, max_letras))
    textos = [[_limpo(p).upper() for _, _, p in grupo] for grupo in grupos]
    escalas = _escala([" ".join(t) for t in textos], corpo, largura - 140 - direita)
    for g, grupo in enumerate(grupos):
        cheio, menor = escalas[g], int(escalas[g] * 0.88)
        limite = grupos[g + 1][0][0] if g + 1 < len(grupos) else float("inf")
        saida = min(limite, grupo[-1][1] + 0.3)
        for i, (comeco, _, _) in enumerate(grupo):
            termino = grupo[i + 1][0] if i + 1 < len(grupo) else saida
            if g == 0 and i == 0:
                comeco = 0.0
            texto = " ".join(
                f"{{\\c{DESTAQUE}}}{p}{{\\c{BRANCO}}}" if k == i else p for k, p in enumerate(textos[g]))
            # o bloco novo entra com um salto curto; depois fica parado enquanto a cor anda
            entrada = (f"{{\\fscx{menor}\\fscy{menor}\\t(0,90,\\fscx{cheio}\\fscy{cheio})}}" if i == 0
                       else f"{{\\fscx{cheio}\\fscy{cheio}}}")
            linhas.append(f"Dialogue: 0,{_relogio(comeco)},{_relogio(termino)},Fala,,0,0,0,,{entrada}{texto}")
    Path(destino).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return True
