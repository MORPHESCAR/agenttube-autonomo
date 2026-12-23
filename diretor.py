"""Editor e diretor do canal: analisa os números e reescreve as partes criativas do agente_autonomo.py.

python diretor.py             analisa e, se valer a pena, altera uma parte do código
python diretor.py --desfazer  reverte a última alteração do diretor (usado quando a publicação falha)

Só pode reescrever os blocos em EDITAVEIS. Toda alteração passa por validação e teste antes do commit.
"""
import ast
import builtins
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
ALVO = BASE / "agente_autonomo.py"
HISTORICO = BASE / "diretor_historico.json"
RELATORIO = BASE / "erro_diretor.txt"
TENTATIVAS = 3             # vezes que a IA pode corrigir a própria proposta

MINIMO_VIDEOS = 20        # vídeos com mais de 48 h antes de mexer em algo
DIAS_ENTRE_MUDANCAS = 1.5  # permite as três análises da semana

CONSTANTES = ("BUSCAS_PADRAO", "INSTRUCAO_DESTAQUE")
FUNCOES = ("prompt_rascunho", "prompt_humanizar", "criar_tela", "dividir", "criar_tela_short")
EDITAVEIS = CONSTANTES + FUNCOES

# O que o código novo de uma função pode usar. Qualquer outra coisa é recusada.
NOMES = {"len", "range", "enumerate", "zip", "min", "max", "sum", "int", "float", "str", "list", "tuple",
         "dict", "set", "sorted", "reversed", "round", "abs", "any", "all",
         "Image", "ImageDraw", "ImageFont", "textwrap", "re", "json", "fonte", "FORMATO_JSON"}
ATRIBUTOS = {"new", "Draw", "rectangle", "rounded_rectangle", "multiline_text", "text", "textbbox",
             "multiline_textbbox", "textlength", "line", "ellipse", "polygon", "alpha_composite", "save",
             "fill", "wrap", "split", "join", "strip", "lstrip", "rstrip", "append", "extend", "upper",
             "lower", "title", "replace", "count", "startswith", "endswith", "dumps"}


def blocos(fonte_codigo):
    """Mapa nome -> nó, para funções e constantes do nível principal."""
    achados = {}
    for no in ast.parse(fonte_codigo).body:
        if isinstance(no, ast.FunctionDef):
            achados[no.name] = no
        elif isinstance(no, ast.Assign) and isinstance(no.targets[0], ast.Name):
            achados[no.targets[0].id] = no
    return achados


def validar(nome, codigo, atual):
    """Levanta ValueError se o código proposto sair do permitido."""
    arvore = ast.parse(codigo)
    if nome not in blocos(atual):
        raise ValueError(f"o bloco {nome} não existe no agente")
    if nome not in EDITAVEIS or len(arvore.body) != 1:
        raise ValueError("bloco não permitido ou com mais de uma definição")
    no = arvore.body[0]
    if nome in CONSTANTES:
        if not (isinstance(no, ast.Assign) and len(no.targets) == 1
                and isinstance(no.targets[0], ast.Name) and no.targets[0].id == nome):
            raise ValueError("a constante deve ser uma única atribuição")
        valor = ast.literal_eval(no.value)  # só valores literais
        if nome == "BUSCAS_PADRAO":
            ok = isinstance(valor, list) and len(valor) >= 5 and all(isinstance(v, str) for v in valor)
        elif nome == "INSTRUCAO_DESTAQUE":
            ok = isinstance(valor, str) and 40 <= len(valor) <= 1200
        elif nome == "ESTILO_VOZ":
            ok = isinstance(valor, str) and 10 <= len(valor) <= 400
        else:
            ok = isinstance(valor, float) and 0.05 <= valor <= 0.30
        if not ok:
            raise ValueError("valor fora do permitido")
        return
    original = blocos(atual)[nome]
    if not (isinstance(no, ast.FunctionDef) and no.name == nome and not no.decorator_list
            and not no.returns and ast.dump(no.args) == ast.dump(original.args)):
        raise ValueError("a função deve manter o nome e os parâmetros")
    locais = {a.arg for a in ast.walk(no) if isinstance(a, ast.arg)}
    locais |= {n.id for n in ast.walk(no) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    if any(l in dir(builtins) and l not in NOMES for l in locais):
        raise ValueError("nome reservado usado como variável")
    proibidos = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef, ast.While,
                 ast.With, ast.AsyncFunctionDef, ast.Await)
    for n in ast.walk(no):
        if isinstance(n, proibidos) or (isinstance(n, ast.FunctionDef) and n is not no):
            raise ValueError(f"construção não permitida: {type(n).__name__}")
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in NOMES | locais:
            raise ValueError(f"nome não permitido: {n.id}")
        if isinstance(n, ast.Attribute):
            if n.attr not in ATRIBUTOS or isinstance(n.ctx, ast.Store):
                raise ValueError(f"atributo não permitido: {n.attr}")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "save":
            if not (len(n.args) == 1 and isinstance(n.args[0], ast.Name) and n.args[0].id == "destino"):
                raise ValueError("só é permitido salvar em 'destino'")


def substituir(atual, nome, codigo):
    no = blocos(atual)[nome]
    linhas = atual.splitlines(keepends=True)
    return "".join(linhas[:no.lineno - 1]) + codigo.strip("\n") + "\n" + "".join(linhas[no.end_lineno:])


TESTE = """
import sys, tempfile, pathlib
sys.path.insert(0, sys.argv[1])
import candidato as a
texto = "Respire. Deus ouve você mesmo no silêncio; descanse um pouco hoje. " * 5
trechos = a.dividir(texto)
assert trechos and " ".join(trechos).split() == texto.split(), "dividir perdeu texto"
assert max(map(len, trechos)) <= 220, "trechos longos demais"
p = a.prompt_rascunho("solidão", ["Título antigo"])
assert a.FORMATO_JSON in p and "solidão" in p and "Título antigo" in p and "buscas" in p
assert a.FORMATO_JSON in a.prompt_humanizar({"titulo": "x"})
pasta = pathlib.Path(tempfile.mkdtemp())
a.criar_tela(trechos[0], "Salmos 23:1", pasta / "t.png")
from PIL import Image
img = Image.open(pasta / "t.png")
assert img.size == (1920, 1080) and img.mode == "RGBA"
assert img.getchannel("A").getextrema()[0] < 200, "a tela cobre todo o vídeo de fundo"
for nome, tamanho in (("criar_tela_short", (1080, 1920)), ("criar_miniatura", (1920, 1080))):
    funcao = getattr(a, nome, None)
    if funcao is None:
        continue
    funcao("Você não está só", "Salmos 23:1", pasta / "x.png")
    img = Image.open(pasta / "x.png")
    assert img.size == tamanho and img.mode == "RGBA"
    assert img.getchannel("A").getextrema()[0] < 200, "a camada cobre todo o fundo"
"""


def testar(codigo):
    """Executa o código candidato isolado, sem nenhuma chave no ambiente."""
    with tempfile.TemporaryDirectory() as d:
        Path(d, "candidato.py").write_text(codigo, encoding="utf-8")
        # o agente importa vários arquivos da pasta; copia todos (menos ele mesmo e o próprio diretor) para o teste não
        # quebrar toda vez que um módulo novo aparecer
        for arquivo in BASE.glob("*.py"):
            if arquivo.name not in ("agente_autonomo.py", "diretor.py"):
                shutil.copy(arquivo, Path(d, arquivo.name))
        Path(d, "teste.py").write_text(TESTE, encoding="utf-8")
        limpo = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "SYSTEMROOT")}
        r = subprocess.run([sys.executable, "teste.py", d], cwd=d, env=limpo,
                           capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise ValueError(f"teste falhou: {r.stderr.strip()[-300:]}")


def analytics_por_video(youtube):
    """Retenção e tempo assistido de cada vídeo, via YouTube Analytics. Devolve {} se não houver acesso."""
    try:
        from datetime import date, timedelta
        from googleapiclient.discovery import build
        analytics = build("youtubeAnalytics", "v2", credentials=youtube._http.credentials)
        r = analytics.reports().query(
            ids="channel==MINE", startDate="2020-01-01", endDate=(date.today() - timedelta(days=1)).isoformat(),
            dimensions="video", sort="-views", maxResults=200,
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
        ).execute()
        nomes = [c["name"] for c in r["columnHeaders"]]
        return {linha[0]: dict(zip(nomes[1:], linha[1:])) for linha in r.get("rows", [])}
    except Exception as e:
        print(f"Analytics indisponível ({type(e).__name__}: {str(e)[:120]}); seguindo só com visualizações e curtidas.")
        return {}


def coletar_numeros(agente):
    youtube = agente.conectar_youtube()
    por_video = analytics_por_video(youtube)
    canal = youtube.channels().list(part="contentDetails", mine=True).execute()
    lista = canal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, pagina = [], None
    for _ in range(3):  # até 150 envios (vídeos e Shorts)
        itens = youtube.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=50,
                                             pageToken=pagina).execute()
        ids += [i["contentDetails"]["videoId"] for i in itens["items"]]
        pagina = itens.get("nextPageToken")
        if not pagina:
            break
    videos = []
    for i in range(0, len(ids), 50):
        videos += youtube.videos().list(part="snippet,statistics", id=",".join(ids[i:i + 50])).execute()["items"]
    agora, saida = datetime.now(timezone.utc), []
    for v in videos:
        publicado = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        dias = (agora - publicado).total_seconds() / 86400
        if dias < 2:
            continue
        e = v.get("statistics", {})
        item = {"titulo": v["snippet"]["title"],
                "tipo": "short" if "#Shorts" in v["snippet"]["title"] else "video", "publicado": publicado.isoformat(),
                "dias": round(dias, 1), "views": int(e.get("viewCount", 0)),
                "likes": int(e.get("likeCount", 0)), "comentarios": int(e.get("commentCount", 0))}
        a = por_video.get(v["id"])
        if a:
            item.update({"minutos_assistidos": round(a.get("estimatedMinutesWatched", 0)),
                         "duracao_media_s": round(a.get("averageViewDuration", 0)),
                         "retencao_pct": round(a.get("averageViewPercentage", 0), 1),
                         "inscritos_ganhos": int(a.get("subscribersGained", 0))})
        saida.append(item)
    return saida


def resumo_do_publico(numeros):
    """Resumo legível (também vai para o log): o que segura e o que perde o público, por tipo."""
    linhas = []
    for tipo in ("video", "short"):
        itens = [n for n in numeros if n["tipo"] == tipo and "retencao_pct" in n and n["views"] >= 10]
        if len(itens) < 3:
            continue
        itens.sort(key=lambda n: n["retencao_pct"], reverse=True)
        media = sum(n["retencao_pct"] for n in itens) / len(itens)
        linhas.append(f"[{tipo}] retenção média {media:.0f}% em {len(itens)} envios")
        for rotulo, grupo in (("melhores", itens[:3]), ("piores", itens[-3:])):
            for n in grupo:
                linhas.append(f"  {rotulo}: {n['retencao_pct']}% | {n['views']} views | "
                              f"{n['inscritos_ganhos']} insc. | {n['titulo'][:60]}")
    return "\n".join(linhas)


def pedir_mudanca(agente, atual, numeros, historico, recusa=None):
    b = blocos(atual)
    presentes = [n for n in EDITAVEIS if n in b]
    partes = "\n\n".join(ast.get_source_segment(atual, b[n]) for n in presentes)
    detalhes = []
    if "criar_tela_short" in presentes:
        detalhes.append("do visual do Short (criar_tela_short, 1080x1920)")
    if "INSTRUCAO_DESTAQUE" in presentes:
        detalhes.append("da escolha da capa e do trecho (INSTRUCAO_DESTAQUE)")
    cuidados = f" Você também cuida {' e '.join(detalhes)}." if detalhes else ""
    prompt = (
        "Você é o editor e diretor de um canal cristão em português sobre fé e saúde emocional. Analise os "
        "números e o histórico e proponha NO MÁXIMO UMA mudança para melhorar o interesse do público, sem "
        f"clickbait enganoso.{cuidados} O que mais importa é segurar o espectador: priorize retenção "
        "(retencao_pct e duracao_media_s), minutos_assistidos e inscritos_ganhos; visualizações sozinhas "
        "valem menos. Compare "
        "vídeos com vídeos e Shorts com Shorts. Os temas do canal são fixos: não os troque nem acrescente outros. Considere que vídeos antigos acumulam mais visualizações. Se não houver sinal "
        "claro, use bloco \"nenhum\".\n"
        f"Blocos que pode reescrever: {', '.join(presentes)}. Devolva o bloco COMPLETO, mantendo nome e "
        "parâmetros.\n"
        f"Em funções, só pode usar estes nomes: {', '.join(sorted(NOMES))}; e estes métodos: "
        f"{', '.join(sorted(ATRIBUTOS))}. Sem import e sem while.\n"
        "Responda só com JSON: {\"bloco\": \"...\", \"codigo\": \"...\", \"motivo\": \"...\"}\n\n"
        f"NÚMEROS:\n{json.dumps(numeros, ensure_ascii=False)}\n\n"
        f"HISTÓRICO DE MUDANÇAS:\n{json.dumps(historico[-8:], ensure_ascii=False)}\n\n"
        f"CÓDIGO ATUAL:\n{partes}"
    )
    if recusa:
        prompt += (f"\n\nSua proposta anterior foi RECUSADA por este erro: {recusa}\n"
                   "Corrija o problema ou responda com bloco \"nenhum\".")
    chave = agente._chave_gemini()
    erros = []
    for modelo in agente.modelos_de_texto(chave):
        try:
            r = agente._http_json(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                {"contents": [{"parts": [{"text": prompt}]}],
                 "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}}, timeout=240)
            return agente._parse_json(r["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            erros.append(f"{modelo}: {type(e).__name__}: {str(e)[:120]}")
    raise RuntimeError("Nenhum modelo respondeu: " + " | ".join(erros))


def git(*args):
    return subprocess.run(["git", *args], cwd=BASE, check=True, capture_output=True, text=True).stdout.strip()


def salvar(mensagem, *arquivos):
    git("config", "user.name", "diretor-do-canal")
    git("config", "user.email", "diretor@users.noreply.github.com")
    git("add", *arquivos)
    git("commit", "-m", mensagem)
    git("pull", "--rebase", "--autostash")
    git("push")


def _definir_saida(chave, valor):
    """Escreve um output de step para o GitHub Actions quando disponível."""
    saida = os.getenv("GITHUB_OUTPUT")
    if saida:
        with open(saida, "a", encoding="utf-8") as f:
            f.write(f"{chave}={valor}\n")


def _falha_externa_transitoria():
    """Verifica no log da execução que falhou se a causa foi erro externo transitório (ex.: 503)."""
    run_id = os.getenv("FAILED_RUN_ID")
    if not run_id:
        return False
    try:
        r = subprocess.run(["gh", "run", "view", run_id, "--log-failed"],
                           cwd=BASE, capture_output=True, text=True, timeout=30)
        if r.returncode != 0 or not r.stdout:
            return False
        cauda = "\n".join(r.stdout.splitlines()[-50:])
        erros_codigo = ("SyntaxError", "IndentationError", "NameError", "TypeError",
                        "AttributeError", "KeyError", "IndexError", "ImportError", "ModuleNotFoundError")
        if any(err in cauda for err in erros_codigo):
            return False
        return bool(re.search(
            r"HTTP Error (?:429|500|502|503|504)|URLError|TimeoutError|RemoteDisconnected|"
            r"ConnectionResetError|timed out|Nenhum provedor de voz funcionou",
            cauda,
        ))
    except Exception:
        return False


def desfazer():
    if _falha_externa_transitoria():
        print("Falha externa transitória detectada na publicação; mantendo a mudança do diretor.")
        _definir_saida("revertido", "false")
        _definir_saida("republicar", "true")
        return
    ultimo = git("log", "-1", "--format=%H %s", "--", ALVO.name)
    if " " not in ultimo:
        print("Nenhum commit anterior encontrado para o script; nada a desfazer.")
        _definir_saida("revertido", "false")
        _definir_saida("republicar", "false")
        return
    sha, assunto = ultimo.split(" ", 1)
    if not assunto.startswith("diretor:"):
        print("A última mudança no script não foi do diretor; nada a desfazer.")
        _definir_saida("revertido", "false")
        _definir_saida("republicar", "false")
        return
    anterior = git("show", f"{sha}~1:{ALVO.name}")
    ALVO.write_text(anterior + "\n", encoding="utf-8")
    arquivos = [ALVO.name]
    if HISTORICO.exists():
        historico = json.loads(HISTORICO.read_text(encoding="utf-8"))
        if isinstance(historico, list) and historico:
            historico[-1]["desfeita"] = "a publicação falhou depois desta mudança"
            HISTORICO.write_text(json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8")
            arquivos.append(HISTORICO.name)
    salvar("revertido: mudança do diretor após falha na publicação", *arquivos)
    _definir_saida("revertido", "true")
    _definir_saida("republicar", "true")
    print("Mudança desfeita.")


def dirigir():
    import agente_autonomo as agente

    historico = json.loads(HISTORICO.read_text(encoding="utf-8")) if HISTORICO.exists() else []
    if historico:
        dias = (datetime.now(timezone.utc) - datetime.fromisoformat(historico[-1]["data"])).total_seconds() / 86400
        if dias < DIAS_ENTRE_MUDANCAS:
            print(f"Última mudança há {dias:.1f} dias; aguardando.")
            return
    numeros = coletar_numeros(agente)
    resumo = resumo_do_publico(numeros)
    if resumo:
        print("O QUE SEGURA O PÚBLICO:\n" + resumo)
    longos = sum(v["tipo"] == "video" for v in numeros)
    if longos < MINIMO_VIDEOS:
        print(f"{longos} vídeos com mais de 48 h; preciso de {MINIMO_VIDEOS}.")
        return
    atual = ALVO.read_text(encoding="utf-8")
    recusa = None
    for tentativa in range(1, TENTATIVAS + 1):
        p = pedir_mudanca(agente, atual, numeros, historico, recusa)
        try:
            if p.get("bloco") == "nenhum":
                print(f"Sem mudança: {p.get('motivo')}")
                return
            validar(p["bloco"], p["codigo"], atual)
            novo = substituir(atual, p["bloco"], p["codigo"])
            testar(novo)
            break
        except (ValueError, SyntaxError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
            recusa = f"{type(e).__name__}: {e}"[:600]
            print(f"Tentativa {tentativa} recusada: {recusa}")
    else:
        print("::warning::Nenhuma proposta passou nos testes. O agente não foi alterado.")
        return
    ALVO.write_text(novo, encoding="utf-8")
    historico.append({"data": datetime.now(timezone.utc).isoformat(), "bloco": p["bloco"],
                      "motivo": p.get("motivo", ""),
                      "media_views": round(sum(v["views"] for v in numeros) / len(numeros), 1)})
    HISTORICO.write_text(json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8")
    salvar(f"diretor: altera {p['bloco']}", ALVO.name, HISTORICO.name)
    print(f"Alterado: {p['bloco']}. Motivo: {p.get('motivo')}")


def ocultar_segredos(texto):
    """Apaga chaves e tokens antes de gravar o erro no repositório."""
    for nome, valor in os.environ.items():
        if any(x in nome.upper() for x in ("KEY", "TOKEN", "SECRET", "PASSWORD")) and len(valor) >= 8:
            texto = texto.replace(valor, "***")
    return re.sub(r"AIza[\w-]{20,}|ya29\.[\w.-]+|gh[pousr]_\w{20,}|1//[\w-]{20,}|(?<=key=)[\w-]+", "***", texto)


def diagnosticar(erro):
    """Pede à IA uma explicação do erro. Só explica: não altera nenhum arquivo."""
    try:
        import agente_autonomo as agente
        chave = agente._chave_gemini()
        pergunta = ("Explique em português simples a causa provável deste erro de um script Python rodando no "
                    "GitHub Actions e o que fazer para corrigir. Não invente o que não dá para saber.\n\n" + erro)
        for modelo in agente.modelos_de_texto(chave):
            try:
                r = agente._http_json(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent", chave,
                    {"contents": [{"parts": [{"text": pergunta}]}]}, tentativas=1)
                return r["candidates"][0]["content"]["parts"][0]["text"]
            except Exception:
                continue
    except Exception:
        pass
    return "Não foi possível obter o diagnóstico da IA."


def registrar_erro():
    """Mostra o erro na página da execução e grava em erro_diretor.txt."""
    detalhe = traceback.format_exc()
    if isinstance(sys.exc_info()[1], subprocess.CalledProcessError):
        detalhe += str(sys.exc_info()[1].stderr or "")
    detalhe = ocultar_segredos(detalhe)[-3000:]
    texto = (f"Data (UTC): {datetime.now(timezone.utc):%d/%m/%Y %H:%M}\n\nERRO:\n{detalhe}\n"
             f"DIAGNÓSTICO DA IA (confira antes de aplicar):\n{ocultar_segredos(diagnosticar(detalhe))}\n")
    print(texto)
    try:
        resumo = os.getenv("GITHUB_STEP_SUMMARY")
        if resumo:
            with open(resumo, "a", encoding="utf-8") as f:
                f.write(f"```\n{texto}\n```\n")
        RELATORIO.write_text(texto, encoding="utf-8")
        if os.getenv("GITHUB_ACTIONS") and git("status", "--porcelain", "--", RELATORIO.name):
            git("config", "user.name", "diretor-do-canal")
            git("config", "user.email", "diretor@users.noreply.github.com")
            git("add", RELATORIO.name)
            git("commit", "-m", "relatório: erro do diretor", "--", RELATORIO.name)
            git("pull", "--rebase", "--autostash")
            git("push")
    except Exception as e:
        print(f"Não consegui salvar o relatório: {ocultar_segredos(str(e))[:200]}")


if __name__ == "__main__":
    try:
        if "--numeros" in sys.argv:  # só lê e mostra; não altera nada
            import agente_autonomo as _agente
            _n = coletar_numeros(_agente)
            print(f"{len(_n)} envios com mais de 48 h; {sum('retencao_pct' in n for n in _n)} com dados do Analytics.")
            print(resumo_do_publico(_n))
        else:
            desfazer() if "--desfazer" in sys.argv else dirigir()
    except Exception:
        registrar_erro()
        sys.exit(1)
