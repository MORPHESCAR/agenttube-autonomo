#!/usr/bin/env python3
"""Gera o site estatico (docs/) a partir de blog/posts/*.md e blog/site.json.

Uso:  python blog/build.py            -> escreve em docs/
      python blog/build.py --posts DIR --out DIR   (para testes)
Cada post e um .md com cabecalho simples:
  titulo: ...
  data: 2026-12-18
  resumo: ...
  serie: Fe e emocoes          (opcional)
  tags: Mateus 6 · Ansiedade   (opcional)
  video: ID_DO_YOUTUBE         (opcional)
  imagem: /img/arquivo.jpg     (opcional; sem ela, vale /img/<slug>.jpg ou /img/estudo-<slug>.jpg, se existir)
  ---
  texto em markdown
"""
import argparse, html, json, re, shutil
from datetime import date, datetime
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
import markdown

AQUI = Path(__file__).resolve().parent
MESES = ["janeiro","fevereiro","março","abril","maio","junho","julho","agosto","setembro","outubro","novembro","dezembro"]
MES3 = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
ICONE_IG = '<svg viewBox="0 0 24 24" width="22" height="22" style="fill:none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.3" cy="6.7" r=".7" fill="currentColor"/></svg>'
ICONE_YT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.6 12 3.6 12 3.6s-7.5 0-9.4.5A3 3 0 0 0 .5 6.2C0 8.1 0 12 0 12s0 3.9.5 5.8a3 3 0 0 0 2.1 2.1c1.9.5 9.4.5 9.4.5s7.5 0 9.4-.5a3 3 0 0 0 2.1-2.1c.5-1.9.5-5.8.5-5.8s0-3.9-.5-5.8zM9.6 15.6V8.4l6.2 3.6-6.2 3.6z"/></svg>'

def data_br(s):
    a, m, d = map(int, s.split("-"))
    return f"{d} de {MESES[m-1]} de {a}"

def data_curta(s):
    a, m, _ = map(int, s.split("-"))
    return f"{MES3[m-1]} {a}"

def slug(t):
    t = t.lower()
    for a, b in zip("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc"):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:80]

def ler_post(p):
    cab, _, corpo = p.read_text(encoding="utf-8").partition("\n---\n")
    meta = {}
    for ln in cab.splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    meta["slug"] = meta.get("slug") or slug(meta["titulo"])
    meta["corpo"] = corpo.strip()
    meta.setdefault("data", date.today().isoformat())
    meta.setdefault("resumo", "")
    return meta

def resumo_auto(txt):
    t = re.sub(r"[#>*_`\[\]]|\(http[^)]*\)|\{\{[^}]*\}\}", "", txt)
    t = " ".join(t.split())
    return (t[:155].rsplit(" ", 1)[0] + "…") if len(t) > 160 else t

def esc(x):
    return html.escape(x, quote=True)

def achar_imagem(p):
    """Só usa imagem que existe. Sem a linha 'imagem:', procura pelo nome do texto; sem arquivo, a página usa a capa escrita."""
    nomes = [p.get("imagem", ""), f"/img/{p['slug']}.jpg", f"/img/estudo-{p['slug']}.jpg"]
    return next((n for n in nomes if n.startswith("/img/") and (AQUI / n.lstrip("/")).is_file()), None)

def capa_escrita(p):
    """No lugar de uma foto que ainda não existe: a passagem bíblica do texto, em letra grande."""
    passagem = (p.get("tags") or p.get("serie") or "").split("·")[0].strip() or "Reflexão"
    return f'<span class="passagem" aria-hidden="true">{esc(passagem)}</span>'

def titulo_pagina(cfg, titulo):
    """O nome do site só entra quando cabe: o Google corta títulos com mais de 60 letras, mais ou menos."""
    if not titulo:
        return f"{cfg['nome']}: reflexões bíblicas e estudos da Bíblia"
    completo = f"{titulo} | {cfg['nome']}"
    return completo if len(completo) <= 62 else titulo

def json_ld(*blocos):
    txt = json.dumps({"@context": "https://schema.org", "@graph": list(blocos)}, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{txt}</script>'

def ficha_site(cfg):
    base = f"https://{cfg['dominio']}"
    return {"@type": "Organization", "@id": base + "/#site", "name": cfg["nome"], "url": base + "/",
            "email": cfg["email"], "sameAs": [cfg["youtube"], cfg["instagram"]]}

def ficha_texto(cfg, p):
    base = f"https://{cfg['dominio']}"
    lista, nome = ("/estudos/", "Estudos bíblicos") if p.get("tipo") == "estudo" else ("/blog/", "Textos")
    quem = {"@type": "Organization", "@id": base + "/#site", "name": cfg["nome"], "url": base + "/"}
    art = {"@type": "BlogPosting", "headline": p["titulo"][:110], "description": p["resumo"], "datePublished": p["data"],
           "inLanguage": "pt-BR", "mainEntityOfPage": base + p["url"], "author": quem, "publisher": quem}
    if p.get("imagem"):
        art["image"] = base + p["imagem"]
    caminho = [("Início", "/"), (nome, lista), (p["titulo"], p["url"])]
    trilha = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": base + u} for i, (n, u) in enumerate(caminho, 1)]}
    return json_ld(art, trilha)

def tags_ads(cfg):
    if not cfg.get("adsense_client"):
        return ""
    return f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc(cfg["adsense_client"])}" crossorigin="anonymous"></script>'

def cabecalho(cfg, home=False, caminho="/"):
    itens = [("/", "Início"), ("/sobre/", "Sobre"), ("/blog/", "Textos"), ("/estudos/", "Estudos"), ("/contato/", "Contato")]
    atual = lambda u: caminho == u if u == "/" else caminho.startswith(u)
    links = "".join(f'<a href="{u}"{" aria-current=" + chr(34) + "page" + chr(34) if atual(u) else ""}>{n}</a>' for u, n in itens)
    return f"""<a class="pular" href="#conteudo">Ir para o texto</a>
<header class="topo"><div class="wrap">
<a class="marca" href="/"><b>Mentes Inspiradoras</b><small>Reflexões de fé e vida</small></a>
<nav class="menu" aria-label="Principal">{links}<a href="{esc(cfg['instagram'])}" target="_blank" rel="noopener">Instagram</a>
<a class="caixa" href="{esc(cfg['youtube'])}" target="_blank" rel="noopener">Canal no YouTube</a></nav></div></header>"""

def autoria(cfg, p):
    """Marca de autoria no fim de cada texto. Vale para todos os posts e estudos, pelo modelo."""
    ano = (p.get("data") or "")[:4] or str(date.today().year)
    return (f'<p class="autoria">© {esc(ano)} {esc(cfg["nome"])} — texto de autoria de Kleber. Todos os direitos reservados. '
            "Reprodução somente com autorização, crédito e link para o original.</p>")

def rodape(cfg):
    return f"""<footer><div class="wrap">
<a class="marca" href="/"><b>Mentes Inspiradoras</b><small>Reflexões de fé e vida</small></a>
<nav aria-label="Rodapé"><a href="/sobre/">Sobre</a><a href="/blog/">Textos</a><a href="/estudos/">Estudos</a><a href="/contato/">Contato</a><a href="/privacidade/">Privacidade</a><a href="{esc(cfg['youtube'])}" target="_blank" rel="noopener">YouTube</a><a href="{esc(cfg['instagram'])}" target="_blank" rel="noopener">Instagram</a></nav>
<div class="fim">© {date.today().year} {esc(cfg['nome'])} — texto de autoria de Kleber. Todos os direitos reservados. Reprodução somente com autorização, crédito e link para o original.</div></div></footer>"""

def pagina(cfg, titulo, corpo, caminho, descricao=None, home=False, tipo="website", imagem=None, extra="", indexar=True):
    base = f"https://{cfg['dominio']}"
    url = base + caminho
    titulo_full = titulo_pagina(cfg, titulo)
    desc = esc(descricao or cfg["descricao"])
    imagem = imagem or "/img/compartilhar.jpg"
    if imagem.startswith("/"):
        imagem = base + imagem
    og_img = f'<meta property="og:image" content="{esc(imagem)}">' if imagem else ""
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(titulo_full)}</title>
<meta name="description" content="{desc}">
{f'<link rel="canonical" href="{url}">' if indexar else '<meta name="robots" content="noindex">'}
<link rel="alternate" type="application/rss+xml" title="{esc(cfg['nome'])}" href="/feed.xml">
<meta name="theme-color" content="{'#0d1226' if home else '#fafaf8'}">
<meta property="og:site_name" content="{esc(cfg['nome'])}">
<meta property="og:type" content="{tipo}"><meta property="og:title" content="{esc(titulo_full)}">
<meta property="og:description" content="{desc}"><meta property="og:url" content="{url}"><meta property="og:locale" content="pt_BR">{og_img}<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="/fonts/cormorant-garamond-latin-300-normal.woff2" as="font" type="font/woff2" crossorigin>
{'<link rel="preload" as="image" type="image/webp" href="/img/hero-cel.webp" media="(max-width:900px)" fetchpriority="high"><link rel="preload" as="image" type="image/webp" href="/img/hero.webp" media="(min-width:901px)" fetchpriority="high">' if home else ''}
<link rel="stylesheet" href="/style.css">
{extra}
{tags_ads(cfg) if indexar else ''}
</head><body class="{'home' if home else ''}">
{cabecalho(cfg, home, caminho)}
{corpo}
{rodape(cfg)}
</body></html>"""

def item(p, n):
    serie = (p.get("serie") or "Reflexão").upper()
    foto = f'<img src="{esc(p["imagem"])}" alt="" width="1200" height="630" loading="lazy">' if p.get("imagem") else capa_escrita(p)
    tags = f'<div class="tags">{esc(p["tags"])}</div>' if p.get("tags") else ""
    return (f'<article class="item"><a class="foto" href="{p["url"]}" tabindex="-1" aria-hidden="true">{foto}</a>'
            f'<div class="meta"><span>{esc(serie)} · {data_curta(p["data"])}</span><span class="num">{n:02d}</span></div>'
            f'<h3><a href="{p["url"]}">{esc(p["titulo"])}</a></h3><p>{esc(p["resumo"])}</p>{tags}</article>')

def secao_contato(cfg):
    yt, ig = esc(cfg["youtube"]), esc(cfg["instagram"])
    gmail = f"https://mail.google.com/mail/?view=cm&fs=1&to={esc(cfg['email'])}&su=Contato%20pelo%20site"
    return f"""<section class="sec bege"><div class="wrap contato">
<div><p class="eyebrow">Contato</p><h2>Escreva para nós, com a calma de quem conversa.</h2>
<p class="t">Se você quer um pedido de oração, uma sugestão de tema ou apenas dizer como um texto chegou até você, a porta está aberta.</p>
<div class="info"><div><div class="r">E-mail</div><div class="v">{esc(cfg['email'])}</div></div>
<div><div class="r">Canal</div><div class="v"><a href="{yt}" target="_blank" rel="noopener">Mentes Inspiradoras</a></div></div>
<div><div class="r">Instagram</div><div class="v"><a href="{ig}" target="_blank" rel="noopener">@mentesinspiradoras72026</a></div></div>
<div><div class="r">Assuntos</div><div class="v">Oração, temas e sugestões</div></div>
<div><div class="r">Resposta</div><div class="v">Assim que possível</div></div></div>
<div class="social"><a href="{yt}" target="_blank" rel="noopener" aria-label="YouTube">{ICONE_YT}</a><a href="{ig}" target="_blank" rel="noopener" aria-label="Instagram">{ICONE_IG}</a></div></div>
<div class="cartao"><h3>Pedido de oração ou sugestão de tema</h3>
<p>Escreva em poucas linhas. Cada mensagem é lida com respeito, e nada é publicado sem a sua permissão.</p>
<a class="btn" target="_blank" rel="noopener" href="{gmail}">Escrever pelo Gmail</a></div></div></section>"""

def secao_sobre(cfg, completo=False):
    extra = ""
    if completo:
        extra = """<p class="t">Cada mensagem parte da Bíblia e é preparada com cuidado, para edificar. Confira sempre as passagens na sua Bíblia. Se notar qualquer diferença nas referências citadas, fale com a gente e nós conferimos.</p>
<p class="t">Não estamos ligados a nenhuma denominação. A ideia é ajudar, não dividir.</p>"""
    return f"""<section class="sec"><div class="wrap dois">
<figure class="retrato"><img src="/img/sobre.jpg" alt="Uma figura pequena caminhando em direção à luz do amanhecer" width="900" height="1125" loading="lazy"></figure>
<div><p class="eyebrow">O projeto</p><h2>Fé lida com calma, vida vivida com direção.</h2>
<p class="t">O Mentes Inspiradoras nasceu de um desejo simples: levar uma palavra de esperança a quem está cansado, em dúvida ou procurando um recomeço. No canal do YouTube publicamos mensagens em vídeo todos os dias. Aqui ficam os textos para ler com tempo, partindo sempre da Bíblia.</p>{extra}
<div class="lista">
<div class="li"><span class="n">01</span><h3>O texto bíblico primeiro</h3><p>Cada reflexão parte de uma passagem, lida no seu contexto e sem forçar o sentido.</p></div>
<div class="li"><span class="n">02</span><h3>Cristo no centro</h3><p>As dores e as dúvidas da vida são olhadas a partir de quem Jesus é e do que ele fez.</p></div>
<div class="li"><span class="n">03</span><h3>Um olhar para a mente</h3><p>A psicologia ajuda a entender o que sentimos, sem tomar o lugar do cuidado profissional.</p></div>
<div class="li"><span class="n">04</span><h3>Linguagem simples</h3><p>Textos para qualquer pessoa, escritos como quem conversa, sem pressa e sem jargão.</p></div>
</div></div></div></section>"""

def cuidado(p):
    """Regra editorial do canal: tema de sofrimento sempre aponta ajuda profissional."""
    if p.get("serie") != "Fé e emoções":
        return ""
    return ('<p class="cuidado">Se a dor está pesada demais, você não precisa passar por isso sem companhia. O CVV atende de graça, 24 horas, '
            'pelo telefone <a href="tel:188">188</a>. Procurar um psicólogo ou um médico também é cuidado, e não falta de fé.</p>')

def link_whats(*linhas):
    return "https://wa.me/?text=" + quote("\n\n".join(linhas), safe="")

DESENHOS = {
    "whats": ("6 6 12 12", "M12.031 6.172c-3.181 0-5.767 2.586-5.768 5.766-.001 1.298.38 2.27 1.019 3.287l-.582 2.128 2.182-.573c.978.58 1.911.928 3.145.929 3.178 0 5.767-2.587 5.768-5.766.001-3.187-2.575-5.77-5.764-5.771zm3.392 8.244c-.144.405-.837.774-1.17.824-.299.045-.677.063-1.092-.069-.252-.08-.575-.187-.988-.365-1.739-.751-2.874-2.502-2.961-2.617-.087-.116-.708-.94-.708-1.793s.448-1.273.607-1.446c.159-.173.346-.217.462-.217l.332.006c.106.005.249-.04.39.298.144.347.491 1.2.534 1.287.043.087.072.188.014.304-.058.116-.087.188-.173.289l-.26.304c-.087.086-.177.18-.076.354.101.174.449.741.964 1.201.662.591 1.221.774 1.394.86s.274.072.376-.043c.101-.116.433-.506.549-.68.116-.173.231-.145.39-.087s1.011.477 1.184.564.289.13.332.202c.045.072.045.419-.1.824z"),
    "audio": ("0 0 24 24", "M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm5.91-3c-.49 0-.9.36-.98.85C16.52 14.2 14.47 16 12 16s-4.52-1.8-4.93-4.15c-.08-.49-.49-.85-.98-.85-.61 0-1.09.54-1 1.14.49 3 2.89 5.35 5.91 5.78V20c0 .55.45 1 1 1s1-.45 1-1v-2.08c3.02-.43 5.42-2.78 5.91-5.78.1-.6-.39-1.14-1-1.14z"),
    "mais": ("0 0 24 24", "M18 16.08c-.76 0-1.44.3-1.96.77L8.91 12.7c.05-.23.09-.46.09-.7s-.04-.47-.09-.7l7.05-4.11c.54.5 1.25.81 2.04.81 1.66 0 3-1.34 3-3s-1.34-3-3-3-3 1.34-3 3c0 .24.04.47.09.7L8.04 9.81C7.5 9.31 6.79 9 6 9c-1.66 0-3 1.34-3 3s1.34 3 3 3c.79 0 1.5-.31 2.04-.81l7.12 4.16c-.05.21-.08.43-.08.65 0 1.61 1.31 2.92 2.92 2.92s2.92-1.31 2.92-2.92c0-1.61-1.31-2.92-2.92-2.92z"),
    "x": ("0 0 24 24", "M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"),
    "copiar": ("0 0 24 24", "M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z"),
}

def desenho(nome):
    caixa, traco = DESENHOS[nome]
    return f'<svg viewBox="{caixa}" aria-hidden="true"><path d="{traco}"/></svg>'

def botao(acao, nome):
    """Nasce escondido: o compartilhar.js só mostra o que o aparelho consegue fazer."""
    return f'<button type="button" data-acao="{acao}" hidden>{desenho(acao)}<b aria-live="polite">{nome}</b></button>'

def dados_compartilhar(cfg, p, mp3):
    """O que o compartilhar.js precisa saber do texto, em atributos do <article>."""
    link = f"https://{cfg['dominio']}{p['url']}"
    dados = {"link": link, "titulo": p["titulo"], "resumo": p["resumo"]}
    if mp3:
        dados.update({"audio": f"/audio/{mp3}", "arquivo": f"{p['slug'][:60]}.mp3",
                      "whats-audio": link_whats(f"*{p['titulo']}*", "Dá para ouvir o texto aqui:", link)})
    return "".join(f' data-{k}="{esc(v)}"' for k, v in dados.items())

def compartilhar(cfg, p, mp3):
    link = f"https://{cfg['dominio']}{p['url']}"
    whats = link_whats(f"*{p['titulo']}*", p["resumo"], link)
    x = f"https://x.com/intent/post?text={quote(p['titulo'], safe='')}&url={quote(link, safe='')}"
    return ('<section class="compartilhar" aria-labelledby="enviar"><h2 id="enviar">Conhece alguém que precisa desta mensagem?</h2>'
            '<p class="sub">Espalhe fé e inspiração enviando este conteúdo para quem você ama.</p><div class="botoes">'
            f'<a class="forte" href="{esc(whats)}" target="_blank" rel="noopener">{desenho("whats")}<b>Enviar no WhatsApp</b></a>'
            f'{botao("audio", "Enviar o áudio") if mp3 else ""}{botao("mais", "Instagram e outros")}'
            f'<a href="{esc(x)}" target="_blank" rel="noopener">{desenho("x")}<b>Postar no X</b></a>{botao("copiar", "Copiar link")}</div></section>')

def continuar(p, posts, estudos):
    """Fim da página: capítulo anterior e próximo nos estudos; textos da mesma série nas reflexões."""
    if p.get("tipo") == "estudo":
        i = estudos.index(p)
        viz = [("Capítulo anterior", estudos[i - 1])] if i else []
        viz += [("Próximo capítulo", estudos[i + 1])] if i + 1 < len(estudos) else []
        titulo, todos = "Continue a leitura", ("/estudos/", "Todos os estudos")
    else:
        i = posts.index(p)
        roda = posts[i + 1:] + posts[:i]          # a partir deste texto, para cada página indicar textos diferentes
        iguais = [x for x in roda if x.get("serie") == p.get("serie")]
        viz = [((x.get("tags") or x.get("serie") or "Reflexão").split("·")[0].strip(), x) for x in iguais[:3]]
        titulo, todos = "Leia também", ("/blog/", "Todos os textos")
    if not viz:
        return ""
    lis = "".join(f'<li><span>{esc(r)}</span><a href="{x["url"]}">{esc(x["titulo"])}</a></li>' for r, x in viz)
    return f'<nav class="continuar" aria-label="{titulo}"><h2>{titulo}</h2><ul>{lis}</ul><a class="todos" href="{todos[0]}">{todos[1]} →</a></nav>'

def convite(cfg):
    return (f'<div class="convite"><h3>Uma palavra todos os dias</h3><p>Mensagens novas em vídeo no canal, para ouvir no seu ritmo.</p>'
            f'<a class="btn" target="_blank" rel="noopener" href="{esc(cfg["youtube"])}">Assistir no YouTube</a>'
            f'<a class="outro" target="_blank" rel="noopener" href="{esc(cfg["instagram"])}">Seguir no Instagram</a></div>')

def escrever(out, caminho, conteudo):
    d = out / caminho.strip("/")
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(conteudo, encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--posts", default=str(AQUI / "posts"))
    ap.add_argument("--out", default=str(AQUI.parent / "docs"))
    a = ap.parse_args()
    cfg = json.loads((AQUI / "site.json").read_text(encoding="utf-8"))
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    posts = [ler_post(p) for p in sorted(Path(a.posts).glob("*.md"))]
    pasta_est = Path(a.posts).parent / "estudos"
    estudos = [ler_post(p) for p in sorted(pasta_est.glob("*.md"))] if pasta_est.exists() else []
    for p in posts:
        p["url"] = f"/blog/{p['slug']}/"
    for p in estudos:
        p["url"] = f"/estudos/{p['slug']}/"
        p["tipo"] = "estudo"
        p.setdefault("ordem", "0")
    for p in posts + estudos:
        if not p["resumo"]:
            p["resumo"] = resumo_auto(p["corpo"])
        p["imagem"] = achar_imagem(p)
    posts.sort(key=lambda p: p["data"], reverse=True)
    estudos.sort(key=lambda p: int(p["ordem"]))
    recentes_est = sorted(estudos, key=lambda p: (p["data"], int(p["ordem"])), reverse=True)

    for arquivo in ("style.css", "compartilhar.js"):
        shutil.copy(AQUI / arquivo, out / arquivo)
    for pasta in ("img", "fonts", "audio"):
        if (AQUI / pasta).exists():
            shutil.copytree(AQUI / pasta, out / pasta)
    (out / "CNAME").write_text(cfg["dominio"] + "\n")
    (out / ".nojekyll").write_text("")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: https://{cfg['dominio']}/sitemap.xml\n")
    if cfg.get("adsense_client"):
        pub = cfg["adsense_client"].replace("ca-", "")
        (out / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")

    # posts
    for p in posts + estudos:
        corpo = re.sub(r"\{\{youtube:([\w-]+)\}\}", r'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/\1" loading="lazy" allowfullscreen title="Vídeo"></iframe></div>', p["corpo"])
        ht = markdown.markdown(corpo, extensions=["extra", "sane_lists"])
        ht = ht.replace("<p>Texto base:", '<p class="base">Texto base:', 1)
        topo = ""
        if p.get("video"):
            topo = f'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{esc(p["video"])}" loading="lazy" allowfullscreen title="Vídeo"></iframe></div>'
        elif p.get("imagem"):
            topo = f'<div class="capa"><img src="{esc(p["imagem"])}" alt="{esc(p["titulo"])}" width="1200" height="630" fetchpriority="high"></div>'
        serie = (p.get("serie") or "Reflexão").upper()
        aviso = ""
        if p.get("tipo") == "estudo":
            serie = "ESTUDO BÍBLICO · " + serie
            aviso = ""
        nome_mp3 = f"{'estudo' if p.get('tipo') == 'estudo' else 'blog'}-{p['slug']}.mp3"
        ouvir = ""
        mp3 = nome_mp3 if (AQUI / "audio" / nome_mp3).exists() else ""
        if mp3:
            ouvir = ('<div class="ouvir"><span>Ouça este texto</span>'
                     f'<audio controls preload="none" src="/audio/{nome_mp3}">Seu navegador não toca áudio.</audio>{botao("audio", "Enviar o áudio")}</div>')
        art = (f'<main id="conteudo"><article class="artigo"{dados_compartilhar(cfg, p, mp3)}><p class="eyebrow">{esc(serie)}</p><h1>{esc(p["titulo"])}</h1>'
               f'<div class="meta"><time datetime="{p["data"]}">{data_br(p["data"])}</time> · Por {esc(cfg["autor"])}</div>{ouvir}{topo}{ht}{aviso}{cuidado(p)}{compartilhar(cfg, p, mp3)}{autoria(cfg, p)}{continuar(p, posts, estudos)}{convite(cfg)}</article></main>')
        escrever(out, p["url"].strip("/"), pagina(cfg, p["titulo"], art, p["url"], p["resumo"], tipo="article", imagem=p.get("imagem"),
                 extra=f'<meta property="article:published_time" content="{p["data"]}">' + ficha_texto(cfg, p) + '<script src="/compartilhar.js" defer></script>'))

    # lista de textos
    if posts:
        lista = '<div class="grade">' + "".join(item(p, i + 1) for i, p in enumerate(posts)) + "</div>"
    else:
        lista = '<div class="vazio">Os primeiros textos chegam em breve.</div>'
    corpo = (f'<main id="conteudo"><section class="titulo"><div class="wrap"><p class="eyebrow">Os textos</p><h1>Reflexões para ler com calma</h1>'
             f'<p>Cada texto parte de uma passagem da Bíblia, olha para Cristo e para o que acontece dentro de nós.</p></div></section>'
             f'<section class="sec"><div class="wrap">{lista}</div></section></main>')
    escrever(out, "blog", pagina(cfg, "Textos", corpo, "/blog/", "Reflexões bíblicas sobre fé, emoções e vida, com Cristo no centro."))

    # pagina de estudos (ordem biblica, agrupada por livro)
    if estudos:
        blocos, livro_atual, n = "", None, 0
        for p in estudos:
            if p.get("livro") != livro_atual:
                if livro_atual is not None:
                    blocos += "</div>"
                livro_atual = p.get("livro")
                blocos += f'<h2 class="livro">{esc(livro_atual or "")}</h2><div class="grade">'
            n += 1
            blocos += item(p, n)
        blocos += "</div>"
    else:
        blocos = '<div class="vazio">Os primeiros estudos chegam em breve.</div>'
    corpo = (f'<main id="conteudo"><section class="titulo"><div class="wrap"><p class="eyebrow">Estudos bíblicos</p><h1>A Bíblia, capítulo por capítulo</h1>'
             f'<p>Um estudo novo a cada dia, seguindo a ordem da Bíblia a partir de Gênesis. Cada estudo traz o contexto histórico, a leitura que aponta para Cristo e para o fim, e a aplicação para os dias de hoje. Cada mensagem parte da Bíblia e é preparada com cuidado, para edificar. Confira sempre as passagens na sua Bíblia. Se notar qualquer diferença nas referências citadas, fale com a gente e nós conferimos.</p></div></section>'
             f'<section class="sec"><div class="wrap">{blocos}</div></section></main>')
    escrever(out, "estudos", pagina(cfg, "Estudos bíblicos", corpo, "/estudos/", "Estudos bíblicos diários, capítulo por capítulo, com contexto histórico, leitura escatológica e aplicação para hoje."))

    # home
    hero = f"""<section class="hero"><div class="wrap"><p class="eyebrow">Mentes Inspiradoras · Reflexões bíblicas</p>
<h1>Palavras de fé, esperança e direção para o seu dia</h1>
<div class="base"><a class="ver" href="#textos">Ler os textos ↓</a>
<p>Reflexões para ler com calma e mensagens em vídeo, para quem busca fé, sentido e um recomeço, sempre com a Bíblia como ponto de partida.</p></div></div></section>"""
    recentes = ""
    if posts:
        recentes = (f'<section class="sec" id="textos"><div class="wrap"><div class="cab"><div><p class="eyebrow">Os textos</p><h2>Reflexões recentes</h2></div>'
                    f'<a class="todos" href="/blog/">Ver todos os textos →</a></div>'
                    f'<div class="grade">{"".join(item(p, i + 1) for i, p in enumerate(posts[:6]))}</div></div></section>')
    destaque = ""
    if recentes_est:
        e = recentes_est[0]
        img = f'<img src="{esc(e["imagem"])}" alt="" width="1200" height="630">' if e.get("imagem") else capa_escrita(e)
        destaque = (f'<section class="sec bege destaque"><div class="wrap"><a class="foto" href="{e["url"]}" tabindex="-1" aria-hidden="true">{img}</a>'
                    f'<div><p class="eyebrow">Estudo do dia · {data_br(e["data"])}</p><h2>{esc(e["titulo"])}</h2>'
                    f'<p class="t">{esc(e["resumo"])}</p><a class="btn" href="{e["url"]}">Ler o estudo</a>'
                    f' <a class="todos" href="/estudos/">Todos os estudos →</a></div></div></section>')
    est_home = ""
    if len(recentes_est) > 1:
        est_home = (f'<section class="sec"><div class="wrap"><div class="cab"><div><p class="eyebrow">Estudos bíblicos</p><h2>Estudos recentes</h2></div>'
                    f'<a class="todos" href="/estudos/">Ver todos os estudos →</a></div>'
                    f'<div class="grade">{"".join(item(p, i + 1) for i, p in enumerate(recentes_est[1:5]))}</div></div></section>')
    home = '<main id="conteudo">' + hero + destaque + secao_sobre(cfg) + recentes + est_home + secao_contato(cfg) + "</main>"
    (out / "index.html").write_text(pagina(cfg, "", home, "/", cfg["descricao"], home=True,
        extra=json_ld({"@type": "WebSite", "name": cfg["nome"], "url": f"https://{cfg['dominio']}/", "inLanguage": "pt-BR",
                       "publisher": {"@id": f"https://{cfg['dominio']}/#site"}}, ficha_site(cfg))), encoding="utf-8")

    # paginas fixas
    sobre = (f'<main id="conteudo"><section class="titulo"><div class="wrap"><p class="eyebrow">Sobre</p><h1>Quem somos e como escrevemos</h1></div></section>'
             f'{secao_sobre(cfg, True)}</main>')
    escrever(out, "sobre", pagina(cfg, "Sobre", sobre, "/sobre/", "Conheça o Mentes Inspiradoras e a proposta do canal e do blog."))
    contato = f'<main id="conteudo"><section class="titulo"><div class="wrap"><p class="eyebrow">Fale com a gente</p><h1>Contato</h1></div></section>{secao_contato(cfg)}</main>'
    escrever(out, "contato", pagina(cfg, "Contato", contato, "/contato/", "Fale com o Mentes Inspiradoras."))
    priv = f"""<main id="conteudo"><article class="artigo"><p class="eyebrow">Legal</p><h1>Política de Privacidade</h1><div class="meta">Atualizada em {data_br(cfg["privacidade_atualizada"])}</div>
<p>Esta política explica como o site {esc(cfg['dominio'])} trata informações dos visitantes, de acordo com a Lei Geral de Proteção de Dados (Lei 13.709/2018).</p>
<h2>Informações coletadas</h2><p>Não pedimos cadastro e não vendemos dados. Ao navegar, o site pode registrar dados técnicos anônimos, como páginas visitadas, tipo de aparelho e navegador. Se você nos escrever por e-mail, usamos o seu endereço apenas para responder.</p>
<h2>Cookies e publicidade</h2><p>Este site pode exibir anúncios do Google AdSense. O Google e seus parceiros usam cookies para mostrar anúncios com base nas suas visitas a este e a outros sites. Você pode gerenciar ou desativar a publicidade personalizada em <a href="https://adssettings.google.com" rel="noopener" target="_blank">adssettings.google.com</a> e saber mais em <a href="https://policies.google.com/technologies/ads?hl=pt-BR" rel="noopener" target="_blank">policies.google.com/technologies/ads</a>. Você também pode bloquear cookies nas configurações do seu navegador.</p>
<h2>Fontes e vídeos incorporados</h2><p>As fontes de letra são servidas pelo próprio site. Os vídeos são do YouTube, exibidos pelo modo de privacidade aprimorado (youtube-nocookie.com). Ao reproduzi-los, valem os termos e a política de privacidade do Google.</p>
<h2>Links externos</h2><p>O site pode ter links para outros endereços. Não controlamos o conteúdo nem as práticas de privacidade desses sites.</p>
<h2>Seus direitos</h2><p>Você pode pedir informações sobre os seus dados, a correção ou a exclusão deles, escrevendo para <a href="mailto:{esc(cfg['email'])}">{esc(cfg['email'])}</a>.</p></article></main>"""
    escrever(out, "privacidade", pagina(cfg, "Política de Privacidade", priv, "/privacidade/", "Como o Mentes Inspiradoras trata os dados dos visitantes."))
    (out / "404.html").write_text(pagina(cfg, "Página não encontrada", '<main id="conteudo"><div class="vazio"><h1>Página não encontrada</h1><p><a href="/">Voltar ao início</a></p></div></main>', "/404.html", indexar=False), encoding="utf-8")

    # mapa do site: data só onde ela é verdadeira (a do texto, e a do texto mais novo nas listas)
    novo = lambda ps: max((p["data"] for p in ps), default="")
    urls = [("/", novo(posts + estudos)), ("/blog/", novo(posts)), ("/estudos/", novo(estudos)), ("/sobre/", ""), ("/contato/", ""),
            ("/privacidade/", cfg["privacidade_atualizada"])] + [(p["url"], p["data"]) for p in posts + estudos]
    sm = "".join(f"<url><loc>https://{cfg['dominio']}{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for u, d in urls)
    (out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>', encoding="utf-8")

    # feed: os 20 textos mais novos
    rfc = lambda d: format_datetime(datetime.fromisoformat(d + "T09:00:00-03:00"))
    itens = "".join(f"<item><title>{esc(p['titulo'])}</title><link>https://{cfg['dominio']}{p['url']}</link><guid>https://{cfg['dominio']}{p['url']}</guid>"
                    f"<pubDate>{rfc(p['data'])}</pubDate><description>{esc(p['resumo'])}</description></item>"
                    for p in sorted(posts + estudos, key=lambda p: p["data"], reverse=True)[:20])
    (out / "feed.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{esc(cfg["nome"])}</title><link>https://{cfg["dominio"]}/</link>'
                                  f'<description>{esc(cfg["descricao"])}</description><language>pt-BR</language>{itens}</channel></rss>', encoding="utf-8")
    print(f"ok: {len(posts)} post(s), {len(estudos)} estudo(s), {len(urls)} paginas em {out}")

if __name__ == "__main__":
    main()
