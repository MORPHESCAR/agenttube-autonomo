"""Diretor de Alcance: cuida do que acontece DEPOIS da publicação. Não mexe em código, prompts nem títulos.

Em cada execução faz, nesta ordem de prioridade (do envio mais novo para o mais antigo):
  1. playlists por série (Salvação e seguir a Cristo, Fé e emoções) e de Shorts: cria as que faltam e
     coloca cada envio na sua;
  2. descrição: o vídeo completo ganha, depois da abertura, o link da versão curta, e o Short ganha o link do completo
     se ele ainda não tiver;
  3. comentário do canal em cada envio recente, convidando a se inscrever e levando ao par (vídeo e Short).
     Só funciona se o token tiver permissão de comentar; se não tiver, registra o motivo e segue sem ele.

Limites, para não tirar cota de envio do YouTube (cada ação custa cerca de 50 unidades da cota diária):
  MAX_ACOES_POR_EXECUCAO por vez e MAX_ACOES_POR_DIA em 24 horas.

Tudo fica registrado em alcance/registro.json. Com ENSAIO=1 só mostra o que faria, sem alterar nada.
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
PASTA = BASE / "alcance"
REGISTRO = PASTA / "registro.json"
ESTADO = PASTA / "estado.json"
BRASILIA = timezone(timedelta(hours=-3))

DESDE = date(2026, 12, 14)            # só organiza envios a partir do início do esquema das 10h e 22h
DIAS_PARA_COMENTAR = 14
MAX_ACOES_POR_EXECUCAO = 8
MAX_ACOES_POR_DIA = 40
JANELA_PAR_MINUTOS = 90               # Short e vídeo completo da mesma publicação saem com pouca diferença
ESCOPO_COMENTARIOS = "https://www.googleapis.com/auth/youtube.force-ssl"
ENSAIO = os.getenv("ENSAIO", "").strip() == "1"

PLAYLISTS = {
    "salvacao": ("Salvação e seguir a Cristo",
                 "Mensagens da manhã sobre salvação, arrependimento e o seguir a Cristo, direto da Bíblia."),
    "emocoes": ("Fé e emoções",
                "Mensagens da noite para quem está cansado, ansioso ou precisando de esperança, com a Bíblia."),
    "shorts": ("Mensagens curtas",
               "Versões curtas das mensagens do canal, para ver em um minuto."),
}

COMENTARIO_COMPLETO = (
    "Se essa palavra falou com você, inscreva-se no canal. Tem mensagem nova todos os dias, de manhã e à noite.",
    "Que Deus abençoe o seu dia. Se esta mensagem ajudou, inscreva-se e compartilhe com alguém que precisa "
    "ouvir isso hoje.",
    "Se foi isso que você precisava ouvir hoje, deixe aqui o seu amém e inscreva-se para receber a próxima "
    "mensagem.",
)
COMENTARIO_SHORT = (
    "Essa é a versão curta. Inscreva-se para receber uma palavra nova todos os dias.",
    "Se tocou o seu coração, inscreva-se e compartilhe com quem precisa ouvir isso hoje.",
)


class CotaEsgotada(Exception):
    pass


def log(msg):
    print(msg, flush=True)


def conectar():
    """Cliente do YouTube e escopos do token. Usa o mesmo secret do agente (TOKEN_JSON)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = BASE / "token.json"
    if not token.exists():
        conteudo = os.getenv("GOOGLE_TOKEN_JSON") or os.getenv("TOKEN_JSON")
        if not conteudo:
            raise RuntimeError("Sem token.json e sem o secret TOKEN_JSON.")
        token.write_text(conteudo, encoding="utf-8")
    cred = Credentials.from_authorized_user_file(str(token))
    if not cred.valid:
        cred.refresh(Request())
    return build("youtube", "v3", credentials=cred), sorted(cred.scopes or [])


def ler_json(caminho, padrao):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except Exception:
        return padrao


def serie_de(publicado):
    """As 10h (Brasília) são da série Salvação; as 22h, de Fé e emoções."""
    local = publicado.astimezone(BRASILIA)
    manha = 6 <= local.hour < 17
    try:
        import planejamento      # desde 01/01/2027 há um longo por dia, e a série dele alterna
        if planejamento.um_longo(local.date().isoformat()):
            return planejamento.serie_da_rodada(manha, local.date().isoformat())
    except Exception:
        pass
    return "salvacao" if manha else "emocoes"


def listar_envios(youtube):
    canal = youtube.channels().list(part="id,contentDetails", mine=True).execute()["items"][0]
    lista = canal["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, pagina = [], None
    for _ in range(3):
        itens = youtube.playlistItems().list(part="contentDetails", playlistId=lista, maxResults=50,
                                             pageToken=pagina).execute()
        ids += [i["contentDetails"]["videoId"] for i in itens["items"]]
        pagina = itens.get("nextPageToken")
        if not pagina:
            break
    videos = []
    for i in range(0, len(ids), 50):
        videos += youtube.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()["items"]
    envios = []
    for v in videos:
        sn = v["snippet"]
        publicado = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        if publicado.astimezone(BRASILIA).date() < DESDE:
            continue
        envios.append({"id": v["id"], "titulo": sn["title"], "descricao": sn.get("description", ""),
                       "tipo": "short" if "#Shorts" in sn["title"] else "video", "publicado": publicado,
                       "serie": serie_de(publicado), "snippet": sn})
    envios.sort(key=lambda e: e["publicado"], reverse=True)
    return canal["id"], envios


def parear(envios):
    """Liga cada vídeo completo ao Short publicado junto com ele. Devolve {id: id do par}."""
    pares, usados = {}, set()
    for v in (e for e in envios if e["tipo"] == "video"):
        candidatos = [s for s in envios if s["tipo"] == "short" and s["id"] not in usados
                      and abs((s["publicado"] - v["publicado"]).total_seconds()) <= JANELA_PAR_MINUTOS * 60]
        if candidatos:
            s = min(candidatos, key=lambda x: abs((x["publicado"] - v["publicado"]).total_seconds()))
            pares[v["id"]], pares[s["id"]] = s["id"], v["id"]
            usados.add(s["id"])
    return pares


class Orcamento:
    """Conta as ações, aplica os limites e registra cada uma."""

    def __init__(self, registro):
        self.registro = registro
        limite = datetime.now(timezone.utc) - timedelta(hours=24)
        self.no_dia = sum(1 for r in registro if r["quando"] >= limite.isoformat())
        self.nesta = 0

    def pode(self):
        return self.nesta < MAX_ACOES_POR_EXECUCAO and self.no_dia + self.nesta < MAX_ACOES_POR_DIA

    def agir(self, acao, alvo, funcao):
        """Executa (ou, no ensaio, só anuncia). Devolve True se deu certo."""
        if not self.pode():
            return False
        self.nesta += 1
        if ENSAIO:
            log(f"[ensaio] {acao}: {alvo}")
            return True
        try:
            funcao()
            resultado = "ok"
        except Exception as e:
            texto = f"{type(e).__name__}: {str(e)[:300]}"
            resultado = f"erro: {texto}"
            if "quotaExceeded" in texto or "rateLimitExceeded" in texto:
                self._anotar(acao, alvo, resultado)
                raise CotaEsgotada(texto)
        self._anotar(acao, alvo, resultado)
        log(f"{acao}: {alvo} -> {resultado[:140]}")
        return resultado == "ok"

    def _anotar(self, acao, alvo, resultado):
        self.registro.append({"quando": datetime.now(timezone.utc).isoformat(), "acao": acao, "alvo": alvo,
                              "resultado": resultado})


def garantir_playlists(youtube, orc):
    """Devolve {chave: {"id": ..., "itens": {ids de vídeos}}} das playlists do canal, criando as que faltam."""
    existentes = {}
    pagina = None
    for _ in range(3):
        r = youtube.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=pagina).execute()
        for p in r.get("items", []):
            existentes[p["snippet"]["title"]] = p["id"]
        pagina = r.get("nextPageToken")
        if not pagina:
            break
    saida = {}
    for chave, (titulo, descricao) in PLAYLISTS.items():
        pid = existentes.get(titulo)
        nova = False
        if pid is None:
            criada = {}

            def criar(t=titulo, d=descricao, c=criada):
                c["id"] = youtube.playlists().insert(part="snippet,status", body={
                    "snippet": {"title": t, "description": d, "defaultLanguage": "pt-BR"},
                    "status": {"privacyStatus": "public"}}).execute()["id"]
            if orc.agir("playlist_criada", titulo, criar):
                pid = criada.get("id") or ("(nova)" if ENSAIO else None)
                nova = True    # o YouTube demora a enxergar a playlist recém-criada: os itens entram na próxima execução
        if pid is None:
            continue
        itens, pagina = set(), None
        try:
            for _ in range(0 if nova else 4):
                r = youtube.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50,
                                                 pageToken=pagina).execute()
                itens |= {i["contentDetails"]["videoId"] for i in r.get("items", [])}
                pagina = r.get("nextPageToken")
                if not pagina:
                    break
        except Exception as erro:
            log(f"Não consegui ler a playlist {titulo} ({str(erro)[:100]}); ela fica para a próxima execução.")
            nova = True
        saida[chave] = {"id": pid, "itens": itens, "nova": nova}
    return saida


def link_curto(video_id):
    return f"https://youtube.com/shorts/{video_id}"


def link_completo(video_id):
    return f"https://youtu.be/{video_id}"


def nova_descricao(envio, par_id):
    """Descrição com o link do par no topo, ou None se não precisar mudar."""
    if not par_id or par_id in envio["descricao"]:
        return None
    linha = (f"Versão curta: {link_curto(par_id)}" if envio["tipo"] == "video"
             else f"Mensagem completa: {link_completo(par_id)}")
    # depois da primeira frase: a abertura é o que aparece na busca e não pode virar um endereço
    abertura, sep, resto = envio["descricao"].partition("\n\n")
    return (f"{abertura}\n\n{linha}\n\n{resto}" if sep else f"{abertura}\n\n{linha}".strip())[:4900]


def atualizar_descricao(youtube, envio, nova):
    sn = envio["snippet"]
    corpo = {"id": envio["id"], "snippet": {"title": sn["title"], "description": nova,
                                            "categoryId": sn.get("categoryId", "22")}}
    if sn.get("tags"):
        corpo["snippet"]["tags"] = sn["tags"]
    for campo in ("defaultLanguage", "defaultAudioLanguage"):
        if sn.get(campo):
            corpo["snippet"][campo] = sn[campo]
    youtube.videos().update(part="snippet", body=corpo).execute()


def ja_comentou(youtube, video_id, canal_id):
    r = youtube.commentThreads().list(part="snippet", videoId=video_id, maxResults=50, order="time").execute()
    for t in r.get("items", []):
        autor = t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value")
        if autor == canal_id:
            return True
    return False


def texto_do_comentario(envio, par_id):
    opcoes = COMENTARIO_COMPLETO if envio["tipo"] == "video" else COMENTARIO_SHORT
    texto = opcoes[sum(map(ord, envio["id"])) % len(opcoes)]
    if par_id:
        if envio["tipo"] == "video":
            texto += f" A versão curta está aqui: {link_curto(par_id)}"
        else:
            texto += f" A mensagem completa está aqui: {link_completo(par_id)}"
    return texto


def sem_permissao(motivo):
    motivo = motivo.lower()
    return "insufficient" in motivo and ("scope" in motivo or "permission" in motivo)


def comentar(youtube, video_id, texto):
    youtube.commentThreads().insert(part="snippet", body={"snippet": {
        "videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": texto}}}}).execute()


def rodar():
    PASTA.mkdir(exist_ok=True)
    registro = ler_json(REGISTRO, [])
    estado = ler_json(ESTADO, {})
    orc = Orcamento(registro)
    log(f"Diretor de Alcance{' (ENSAIO)' if ENSAIO else ''}: {orc.no_dia} ações nas últimas 24 h "
        f"(limite {MAX_ACOES_POR_DIA}).")
    if not orc.pode():
        log("Limite do dia atingido; nada a fazer agora.")
        return
    youtube, escopos = conectar()
    canal_id, envios = listar_envios(youtube)
    pares = parear(envios)
    log(f"{len(envios)} envios desde {DESDE:%d/%m}; {len(pares) // 2} pares de vídeo e Short.")

    comentarios = estado.get("comentarios_bloqueados_com_escopos") != escopos
    if not comentarios:
        log("Comentários desligados: o token ainda não tem a permissão de comentar (reautorizar o YouTube "
            f"com {ESCOPO_COMENTARIOS}).")
    limite_comentario = datetime.now(timezone.utc) - timedelta(days=DIAS_PARA_COMENTAR)

    try:
        playlists = garantir_playlists(youtube, orc)
        for e in envios:
            chave = "shorts" if e["tipo"] == "short" else e["serie"]
            pl = playlists.get(chave)
            if pl and not pl["nova"] and e["id"] not in pl["itens"]:
                if orc.agir("playlist_item", f"{e['titulo'][:50]} -> {PLAYLISTS[chave][0]}", lambda e=e, pl=pl:
                            youtube.playlistItems().insert(part="snippet", body={"snippet": {
                                "playlistId": pl["id"],
                                "resourceId": {"kind": "youtube#video", "videoId": e["id"]}}}).execute()):
                    pl["itens"].add(e["id"])
            nova = nova_descricao(e, pares.get(e["id"]))
            if nova:
                orc.agir("descricao", e["titulo"][:60], lambda e=e, nova=nova: atualizar_descricao(youtube, e, nova))
            if comentarios and e["publicado"] >= limite_comentario and orc.pode():
                try:
                    if not ENSAIO and ja_comentou(youtube, e["id"], canal_id):
                        continue
                except Exception as erro:
                    if sem_permissao(str(erro)):     # vale para todos os vídeos: insistir só gastaria um pedido recusado por vídeo
                        estado["comentarios_bloqueados_com_escopos"] = escopos
                        comentarios = False
                        log("Sem permissão para ler e escrever comentários com este token; desligados até reautorizar.")
                        continue
                    log(f"Não consegui ver os comentários de {e['id']} ({str(erro)[-160:]}); pulando.")
                    continue
                texto = texto_do_comentario(e, pares.get(e["id"]))
                orc.agir("comentario", e["titulo"][:60], lambda e=e, texto=texto: comentar(youtube, e["id"], texto))
                ultimo = registro[-1] if registro else {}
                if not ENSAIO and ultimo.get("acao") == "comentario" and sem_permissao(ultimo.get("resultado", "")):
                    estado["comentarios_bloqueados_com_escopos"] = escopos
                    comentarios = False
                    log("Sem permissão para comentar com este token; comentários desligados até reautorizar.")
            if not orc.pode():
                break
    except CotaEsgotada as e:
        log(f"Cota diária do YouTube esgotada; parando por hoje ({str(e)[:100]}).")
    finally:
        if not ENSAIO:
            registro[:] = registro[-400:]
            REGISTRO.write_text(json.dumps(registro, ensure_ascii=False, indent=1), encoding="utf-8")
            ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"Fim: {orc.nesta} ações nesta execução.")


if __name__ == "__main__":
    falha = PASTA / "ultima_falha.txt"
    try:
        rodar()
        if falha.exists():
            falha.unlink()
    except Exception as e:
        texto = f"{datetime.now(timezone.utc).isoformat()}\n{type(e).__name__}: {str(e)[:500]}"
        print(f"Falhou: {texto}")
        try:
            PASTA.mkdir(exist_ok=True)
            falha.write_text(texto, encoding="utf-8")   # o workflow guarda este arquivo, para ver o motivo sem abrir o log
        except Exception:
            pass
        sys.exit(1)
