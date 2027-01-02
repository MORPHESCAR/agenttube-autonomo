"""Revisa o fundo de cada cena ANTES da montagem e troca o que não serve.

O Gemini olha um quadro de cada cena (várias numa só consulta) e dá nota de 0 a 10. Abaixo de 6:
  1ª troca: outro vídeo real do Pixabay (com buscas de reserva); sem ele, outra imagem de IA;
  2ª troca: foto realista gerada por IA; sem ela, outro vídeo real.
Se nada passar, a cena recebe um fundo que o revisor aprovou em outro trecho do mesmo vídeo, o mais longe possível dali. Só fica a
opção de maior nota quando quase nenhum fundo do vídeo foi aprovado (cada um se repete no máximo 8 vezes). Se o Gemini falhar num lote, os
outros são conferidos do mesmo jeito e há uma segunda volta; o que ainda assim ficar sem nota vai ao vídeo como está, e o Plantão avisa.
"""
import base64
import json
import subprocess
import time
from pathlib import Path

import cenas

NOTA_MINIMA = 6
MAXIMO_POR_CONSULTA = 30
MAXIMO_DE_CENAS = 90        # três consultas por vídeo; antes só as 30 primeiras cenas eram olhadas
PRAZO = 20 * 60             # segundos de revisão no vídeo longo (no Short, 6 minutos): a publicação não pode esperar mais
PAUSA_ENTRE_VOLTAS = 60     # segundos: o limite por minuto do Gemini já voltou e uma queda curta já passou
IMAGENS_NOVAS = 40          # trocas por imagem de IA em cada vídeo: a cota grátis do dia é dividida com a outra rodada
# (usos de um mesmo fundo aprovado, distância mínima em cenas): começa exigente e só cede se ainda houver cena reprovada.
# Até 31/12/2026 valia só o primeiro par, e 34 de 60 cenas reprovadas foram ao ar por falta de vaga.
FAIXAS = ((2, 4), (3, 4), (4, 3), (6, 2), (8, 1))

_limite = {"fim": float("inf"), "imagens": IMAGENS_NOVAS}


def _acabou_o_tempo():
    return time.monotonic() >= _limite["fim"]


CRITERIOS = (
    "You review backgrounds for a short Christian sermon video before it is published. For each item you get "
    "the narration line (Portuguese) and one frame. Score 0-10. Give 5 or less when: it does not fit the "
    "meaning of the line; it takes a figurative word literally (e.g. surgical masks for a 'mask' of "
    "appearances); it has deformed bodies, hands or faces, impossible or artificial looking objects, or "
    "garbled text or watermarks; the main subject is unclear; or it could embarrass or offend. "
    "Also give 5 or less when the frame is blurred or out of focus as a whole, nearly black, washed out, or shows "
    "brand logos or app icons. "
    "Also give 5 or less to images that are dark, gloomy, stormy or ominous, to eerie silhouettes or lone "
    "figures against a dramatic sky, to people who look artificial or unsettling, and to animals, insects, "
    "close-ups of food, games or products that the line neither mentions nor suggests. "
    "Natural, warm, calm photographs of ordinary people in real places are good. Bright, calm places, nature and "
    "meaningful objects with nobody in them are equally good: never lower the score because there are no people. "
    "Score 5 or less when the back of a head, a neck or a shoulder in close-up fills most of the frame. "
    "One person alone, or seen from behind at a distance, is fine when the light is clear and the mood is calm, and so are natural "
    "hands in real footage. A simple background that is calm, sharp, bright and does not contradict the line deserves "
    "6 or 7, even if it is generic: it does not need to illustrate the line literally. "
    "For every item also give 'busca': 2 to 4 English words to search concrete, realistic stock footage for "
    "the line (people or places; never the word 'praying' alone, which brings insects), and 'cena': an English "
    "description, at most 25 words, of a realistic photo for it, in bright daylight, with a meaningful object or place, "
    "or people together. Only in 'cena', because the image generator deforms hands, avoid lone figures, people seen "
    "from behind and anyone holding something; this limit is not a reason to lower any score. "
    "Answer only with a JSON array, one object per item, in order: "
    '[{"nota": 0, "motivo": "curto, em português", "busca": "...", "cena": "..."}]'
)


def _quadro(item, tamanho):
    """Um quadro pequeno, com o mesmo corte que o espectador vai ver."""
    tipo, caminho = item["fundo"]
    largura, altura = tamanho
    saida = Path(str(caminho) + ".revisao.jpg")
    vf = (f"scale={largura}:{altura}:force_original_aspect_ratio=increase,crop={largura}:{altura},"
          f"scale={384 if largura > altura else 216}:-2")
    antes = ["-ss", "1"] if tipo == "video" else []
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *antes, "-i", str(caminho), "-vf", vf,
                    "-frames:v", "1", str(saida)], check=True)
    return base64.b64encode(saida.read_bytes()).decode("ascii")


def _avaliar(agente, itens, tamanho):
    partes = [{"text": CRITERIOS}]
    for n, item in enumerate(itens, 1):
        partes.append({"text": f"Item {n}: {item['trecho']}"})
        partes.append({"inline_data": {"mime_type": "image/jpeg", "data": _quadro(item, tamanho)}})
    chave = agente._chave_gemini()
    for modelo in agente.modelos_de_texto(chave):
        if _acabou_o_tempo():
            print("Revisor: o tempo reservado para a revisão acabou")
            break
        try:
            r = agente._http_json(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                {"contents": [{"parts": partes}],
                 "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}, timeout=90, tentativas=2)
            notas = agente._parse_json(r["candidates"][0]["content"]["parts"][0]["text"])
            if isinstance(notas, list) and len(notas) == len(itens):
                return notas
            print(f"Revisor: {modelo} devolveu uma lista incompleta")
        except Exception as e:
            print(f"Revisor: {modelo} falhou ({str(e)[:100]})")
    return None


def revisar(agente, itens, tamanho, pasta, usados, cache, prefixo=""):
    """itens: [{'trecho', 'fundo': (tipo, caminho)}]. Troca item['fundo'] quando houver opção melhor."""
    _limite.update(fim=time.monotonic() + (360 if tamanho[1] > tamanho[0] else PRAZO), imagens=IMAGENS_NOVAS)
    todos = [i for i in itens if i["fundo"][0] in ("video", "arte")][:MAXIMO_DE_CENAS]
    for volta in (1, 2):                         # a segunda volta é só para o que o Gemini não atendeu na primeira
        for lote in range(0, len(todos), MAXIMO_POR_CONSULTA):
            fila = [i for i in todos[lote:lote + MAXIMO_POR_CONSULTA] if "nota" not in i]
            if fila and not _acabou_o_tempo():
                _revisar_lote(agente, fila, tamanho, pasta, usados, cache,
                              prefixo + (f"l{lote // MAXIMO_POR_CONSULTA}_" if lote else "") + ("v2_" if volta == 2 else ""))
        faltam = sum("nota" not in i for i in todos if not i.get("reserva"))
        if volta == 2 or not faltam or time.monotonic() + PAUSA_ENTRE_VOLTAS >= _limite["fim"]:
            break
        print(f"Revisor: {faltam} cenas ainda sem conferência; nova volta em {PAUSA_ENTRE_VOLTAS}s.")
        time.sleep(PAUSA_ENTRE_VOLTAS)
    no_video = [i for i in itens if i["fundo"][0] in ("video", "arte") and not i.get("reserva")]
    sem_nota = sum("nota" not in i for i in no_video)
    if sem_nota:                                 # o Plantão procura esta frase
        print(f"Revisor: {sem_nota} de {len(no_video)} cenas foram ao vídeo sem conferência.")
    for item in itens:
        if "melhor" in item:
            item["fundo"] = item["melhor"]
    conferidos = [i["nota"] for i in itens if "nota" in i and not i.get("reserva")]
    if not conferidos:
        return
    aprovadas = sum(n >= NOTA_MINIMA for n in conferidos)
    try:
        trocadas = _cobrir_reprovadas(itens)
    except Exception as e:                       # o conserto nunca derruba a publicação
        print(f"Revisor: não consegui cobrir as reprovadas ({str(e)[:100]})")
        trocadas = 0
    for item in itens:
        if item.get("reserva"):
            continue
        if "melhor" in item and item["fundo"][0] == "arte":        # o Short reaproveita a imagem aprovada
            cenas._PRONTAS[item["trecho"]] = Path(item["fundo"][1])
        elif "melhor" in item and item["original"] == "arte":      # a imagem foi reprovada e virou vídeo: o longo não a herda
            cenas._PRONTAS.pop(item["trecho"], None)
    print(f"Revisor: {len(conferidos)} cenas conferidas, {aprovadas + trocadas} aprovadas no resultado final"
          f" ({trocadas} com fundo aprovado de outra cena).")
    print(f"Cenas: {cenas._COTA['feitas']} imagens criadas até aqui nesta rodada"
          f"{'; a cota do dia acabou' if cenas._COTA['acabou'] else ''}.")


def _cobrir_reprovadas(itens):
    """Cena sem fundo aprovado recebe um que passou em outro trecho do mesmo vídeo: o menos usado e o mais distante."""
    usos = {}
    for n, item in enumerate(itens):
        usos.setdefault(str(item["fundo"][1]), []).append(n)
    aprovados = {str(i["fundo"][1]): (i["fundo"], i["nota"]) for i in itens if i.get("nota", -1) >= NOTA_MINIMA}
    faltam = [n for n, i in enumerate(itens) if 0 <= i.get("nota", -1) < NOTA_MINIMA and not i.get("reserva")]
    total = len(faltam)
    for maximo, distancia in FAIXAS:
        restam = []
        for n in faltam:
            opcoes = [(len(usos[c]), -nota, -min(abs(n - u) for u in usos[c]), c) for c, (_, nota) in aprovados.items()
                      if len(usos[c]) < maximo and min(abs(n - u) for u in usos[c]) >= distancia]
            if not opcoes:
                restam.append(n)
                continue
            c = min(opcoes)[3]
            usos[c].append(n)
            itens[n]["fundo"] = aprovados[c][0]
        faltam = restam
    return total - len(faltam)


def _revisar_lote(agente, fila, tamanho, pasta, usados, cache, prefixo):
    """Avalia e troca os fundos de um lote. Devolve False se parou no meio (Gemini sem resposta ou prazo no fim)."""
    for item in fila:
        item["original"] = item["fundo"][0]
    for rodada in (1, 2, 3):
        if not fila:
            break
        try:
            notas = _avaliar(agente, fila, tamanho)
        except Exception as e:
            print(f"Revisor: não foi possível revisar ({str(e)[:100]})")
            notas = None
        if notas is None:
            return False
        reprovados = []
        for item, avaliacao in zip(fila, notas):
            try:
                nota = float(avaliacao["nota"])
            except (KeyError, TypeError, ValueError):
                continue
            if nota > item.get("nota", -1):
                item["nota"], item["melhor"] = nota, item["fundo"]
            if nota < NOTA_MINIMA:
                print(f"Revisor: reprovado (nota {nota:g}, rodada {rodada}) \"{item['trecho'][:50]}\" - "
                      f"{str(avaliacao.get('motivo', ''))[:90]}")
                item["sugestao"] = avaliacao
                reprovados.append(item)
        if rodada == 3:
            break
        fila = []
        for n, item in enumerate(i for i in reprovados if not i.get("reserva")):      # reserva reprovada só sai da lista
            if _acabou_o_tempo():
                return False
            novo = _trocar(agente, item, rodada, tamanho, Path(pasta) / f"{prefixo}troca{rodada}_{n:03}",
                           usados, cache)
            if novo:
                item["fundo"] = novo
                fila.append(item)
    return not _acabou_o_tempo()


def _trocar(agente, item, rodada, tamanho, destino, usados, cache):
    sugestao = item.get("sugestao") or {}

    def clipe_real():
        busca = str(sugestao.get("busca") or "").strip()
        clipe = destino.with_suffix(".mp4")
        if busca and agente.baixar_clipe(busca, clipe, usados, cache, vertical=tamanho[1] > tamanho[0]):
            return ("video", clipe)
        return None

    if rodada == 1:                       # vídeo real não tem mão deformada e não gasta a cota de imagens
        novo = clipe_real()
        if novo:
            return novo
    descricao = str(sugestao.get("cena") or "").strip()
    if not descricao or _limite["imagens"] <= 0:
        return clipe_real() if rodada == 2 else None
    _limite["imagens"] -= 1
    estilo = cenas.ESTILO if rodada == 1 and item["original"] == "arte" else cenas.ESTILO_REAL
    imagem = cenas.criar(descricao, estilo, destino.with_suffix(".png"))
    if imagem:
        return ("arte", imagem)
    return clipe_real() if rodada == 2 else None
