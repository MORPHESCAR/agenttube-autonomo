#!/usr/bin/env python3
"""Gera o site estatico (docs/) a partir de blog/posts/*.md e blog/site.json.

Uso:  python blog/build.py            -> escreve em docs/
      python blog/build.py --posts DIR --out DIR   (para testes)
Cada post e um .md com cabecalho simples:
  titulo: ...
  data: 2026-12-18
  resumo: ...
  video: ID_DO_YOUTUBE   (opcional)
  imagem: URL            (opcional)
  ---
  texto em markdown
"""
import argparse, html, json, re, shutil
from datetime import date
from pathlib import Path
import markdown

AQUI = Path(__file__).resolve().parent
MESES = ["janeiro","fevereiro","março","abril","maio","junho","julho","agosto","setembro","outubro","novembro","dezembro"]

def data_br(s):
    a, m, d = map(int, s.split("-"))
    return f"{d} de {MESES[m-1]} de {a}"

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

CSS = """
:root{--ceu1:#0b1530;--ceu2:#1d2f5e;--ceu3:#c9803f;--ouro:#e8b863;--papel:#faf7f1;--tinta:#1f2433;--suave:#5b6275;--linha:#e6dfd2}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:18px/1.75 Georgia,'Times New Roman',serif;color:var(--tinta);background:var(--papel)}
a{color:#8a4b12}a:hover{color:#5c3008}
.topo{background:linear-gradient(180deg,var(--ceu1),var(--ceu2));color:#fff}
.topo .in{max-width:1040px;margin:auto;padding:14px 20px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.marca{color:#fff;text-decoration:none;font-size:1.25rem;letter-spacing:.02em}.marca b{color:var(--ouro);font-weight:700}
nav a{color:#dfe6f7;text-decoration:none;margin-left:20px;font:600 .82rem/1 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase}
nav a:hover{color:var(--ouro)}
.hero{background:linear-gradient(180deg,var(--ceu2) 0%,#5b4b7a 55%,var(--ceu3) 100%);color:#fff;text-align:center;padding:70px 20px 0;position:relative;overflow:hidden}
.hero h1{font-size:clamp(2rem,5vw,3.2rem);line-height:1.15;margin:0 auto 14px;max-width:780px;font-weight:600}
.hero p{max-width:620px;margin:0 auto 26px;color:#f1ead9;font-size:1.1rem}
.hero svg{display:block;width:calc(100% + 40px);margin:20px -20px 0;height:130px}
.botao{display:inline-block;background:var(--ouro);color:#2b1a05;padding:12px 26px;border-radius:999px;text-decoration:none;font:700 .95rem system-ui,sans-serif;margin:4px}
.botao:hover{background:#f3cb86;color:#2b1a05}.botao.vazado{background:transparent;color:#fff;border:2px solid #ffffff88}
main{max-width:1040px;margin:auto;padding:44px 20px}
h2.sec{font-size:1.6rem;margin:0 0 22px;border-bottom:2px solid var(--linha);padding-bottom:10px}
.grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:24px}
.cartao{background:#fff;border:1px solid var(--linha);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;transition:.2s}
.cartao:hover{transform:translateY(-3px);box-shadow:0 10px 24px #1d2f5e22}
.cartao .img{height:150px;background:linear-gradient(135deg,var(--ceu2),var(--ceu3)) center/cover}
.cartao .tx{padding:18px 20px 22px}.cartao h3{margin:6px 0 8px;font-size:1.2rem;line-height:1.3}
.cartao h3 a{color:var(--tinta);text-decoration:none}.cartao p{margin:0;color:var(--suave);font-size:.97rem;line-height:1.55}
.data{font:600 .75rem system-ui,sans-serif;color:#9a6a2a;letter-spacing:.06em;text-transform:uppercase}
article{max-width:720px;margin:auto}article h1{font-size:clamp(1.8rem,4vw,2.5rem);line-height:1.2;margin:.2em 0 .3em}
article .meta{color:var(--suave);font:.9rem system-ui,sans-serif;margin-bottom:28px}
article img{max-width:100%;border-radius:10px}article h2{font-size:1.45rem;margin-top:1.8em}
article blockquote{margin:1.6em 0;padding:6px 22px;border-left:4px solid var(--ouro);background:#fff;color:#3a3320;font-style:italic}
.video{position:relative;padding-top:56.25%;margin:28px 0;border-radius:12px;overflow:hidden;background:#000}
.video iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.convite{background:linear-gradient(135deg,var(--ceu1),var(--ceu2));color:#fff;border-radius:16px;padding:34px 26px;text-align:center;margin-top:56px}
.convite h3{margin:0 0 8px;font-size:1.5rem}.convite p{margin:0 0 16px;color:#dfe6f7}
.vazio{padding:50px 20px;text-align:center;color:var(--suave)}
footer{background:var(--ceu1);color:#b9c3dd;font:.9rem/1.7 system-ui,sans-serif;padding:36px 20px;text-align:center}
footer a{color:#e8b863}footer .l a{margin:0 10px}
@media(max-width:600px){body{font-size:17px}nav a{margin-left:12px}.hero{padding-top:50px}}
"""

HERO_SVG = """<svg viewBox="0 0 1200 130" preserveAspectRatio="none" aria-hidden="true"><path d="M0 130V88C170 62 300 100 470 78c170-22 290-52 470-28 120 16 190 40 260 30v50z" fill="#0b1530"/><g fill="#fff"><circle cx="160" cy="22" r="1.5"/><circle cx="420" cy="40" r="1"/><circle cx="880" cy="18" r="1.5"/><circle cx="1040" cy="48" r="1"/></g><g fill="#0b1530"><circle cx="602" cy="47" r="6"/><path d="M594 55h16l4 31h-24z"/></g></svg>"""

def tags_ads(cfg):
    if not cfg.get("adsense_client"):
        return ""
    return f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={html.escape(cfg["adsense_client"])}" crossorigin="anonymous"></script>'

def pagina(cfg, titulo, corpo, caminho, descricao=None, hero="", tipo="website", imagem=None):
    base = f"https://{cfg['dominio']}"
    url = base + caminho
    titulo_full = cfg["nome"] if not titulo else f"{titulo} | {cfg['nome']}"
    desc = html.escape(descricao or cfg["descricao"])
    if imagem and imagem.startswith("/"):
        imagem = base + imagem
    og_img = f'<meta property="og:image" content="{html.escape(imagem)}">' if imagem else ""
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titulo_full)}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{tipo}"><meta property="og:title" content="{html.escape(titulo_full)}">
<meta property="og:description" content="{desc}"><meta property="og:url" content="{url}"><meta property="og:locale" content="pt_BR">{og_img}
<link rel="stylesheet" href="/style.css">
{tags_ads(cfg)}
</head><body>
<header class="topo"><div class="in"><a class="marca" href="/">Mentes <b>Inspiradoras</b></a>
<nav><a href="/">Início</a><a href="/blog/">Blog</a><a href="/sobre/">Sobre</a><a href="{html.escape(cfg['youtube'])}" rel="noopener" target="_blank">Canal</a><a href="/contato/">Contato</a></nav></div></header>
{hero}
<main>{corpo}</main>
<footer><div class="l"><a href="/sobre/">Sobre</a><a href="/contato/">Contato</a><a href="/privacidade/">Política de Privacidade</a><a href="{html.escape(cfg['youtube'])}" target="_blank" rel="noopener">YouTube</a></div>
<p>© {date.today().year} {html.escape(cfg['nome'])}. Todos os direitos reservados.</p></footer>
</body></html>"""

def cartao(p):
    img = f' style="background-image:url(\'{html.escape(p["imagem"])}\')"' if p.get("imagem") else ""
    return (f'<div class="cartao"><a href="/blog/{p["slug"]}/" aria-label="{html.escape(p["titulo"])}"><div class="img"{img}></div></a>'
            f'<div class="tx"><span class="data">{data_br(p["data"])}</span><h3><a href="/blog/{p["slug"]}/">{html.escape(p["titulo"])}</a></h3>'
            f'<p>{html.escape(p["resumo"])}</p></div></div>')

def convite(cfg):
    return (f'<div class="convite"><h3>Receba uma palavra todos os dias</h3><p>Dois vídeos novos por dia no canal, com mensagens de fé para o seu coração.</p>'
            f'<a class="botao" target="_blank" rel="noopener" href="{html.escape(cfg["youtube"])}">Assistir no YouTube</a></div>')

def escrever(out, caminho, conteudo):
    d = out / caminho.strip("/")
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(conteudo, encoding="utf-8")

def resumo_auto(txt):
    t = re.sub(r"[#>*_`\[\]]|\(http[^)]*\)|\{\{[^}]*\}\}", "", txt)
    t = " ".join(t.split())
    return (t[:155].rsplit(" ", 1)[0] + "…") if len(t) > 160 else t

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
    for p in posts:
        if not p["resumo"]:
            p["resumo"] = resumo_auto(p["corpo"])
    posts.sort(key=lambda p: p["data"], reverse=True)

    (out / "style.css").write_text(CSS, encoding="utf-8")
    if (AQUI / "img").exists():
        shutil.copytree(AQUI / "img", out / "img")
    (out / "CNAME").write_text(cfg["dominio"] + "\n")
    (out / ".nojekyll").write_text("")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: https://{cfg['dominio']}/sitemap.xml\n")
    if cfg.get("adsense_client"):
        pub = cfg["adsense_client"].replace("ca-", "")
        (out / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")

    # posts
    for p in posts:
        corpo = p["corpo"]
        corpo = re.sub(r"\{\{youtube:([\w-]+)\}\}", r'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/\1" loading="lazy" allowfullscreen title="Vídeo"></iframe></div>', corpo)
        ht = markdown.markdown(corpo, extensions=["extra", "sane_lists"])
        topo_video = f'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{p["video"]}" loading="lazy" allowfullscreen title="Vídeo"></iframe></div>' if p.get("video") else ""
        img = f'<img src="{html.escape(p["imagem"])}" alt="{html.escape(p["titulo"])}" loading="lazy">' if p.get("imagem") and not p.get("video") else ""
        art = (f'<article><span class="data">{data_br(p["data"])}</span><h1>{html.escape(p["titulo"])}</h1>'
               f'<div class="meta">Por {html.escape(cfg["autor"])}</div>{topo_video}{img}{ht}{convite(cfg)}</article>')
        escrever(out, f"blog/{p['slug']}", pagina(cfg, p["titulo"], art, f"/blog/{p['slug']}/", p["resumo"], tipo="article", imagem=p.get("imagem")))

    # blog
    lista = '<div class="grade">' + "".join(cartao(p) for p in posts) + "</div>" if posts else '<div class="vazio">Os primeiros textos chegam em breve.</div>'
    escrever(out, "blog", pagina(cfg, "Blog", f'<h2 class="sec">Todos os textos</h2>{lista}', "/blog/", "Reflexões e mensagens de fé do Mentes Inspiradoras."))

    # home
    hero = (f'<section class="hero"><h1>{html.escape(cfg["slogan"])}</h1><p>Reflexões para ler com calma e mensagens em vídeo, para quem busca fé, sentido e um recomeço, sempre com a Bíblia como ponto de partida.</p>'
            f'<a class="botao" href="/blog/">Ler os textos</a><a class="botao vazado" target="_blank" rel="noopener" href="{html.escape(cfg["youtube"])}">Ver os vídeos</a>{HERO_SVG}</section>')
    ultimos = "".join(cartao(p) for p in posts[:6])
    sec = f'<h2 class="sec">Últimos textos</h2><div class="grade">{ultimos}</div>' if posts else ""
    home = sec + convite(cfg)
    escrever(out, "", pagina(cfg, "", home, "/", cfg["descricao"], hero=hero))
    shutil.move(str(out / "index" / "index.html"), str(out / "index.html")) if (out / "index" / "index.html").exists() else None

    # paginas fixas
    sobre = f"""<article><h1>Sobre o Mentes Inspiradoras</h1>
<p>O Mentes Inspiradoras nasceu de um desejo simples: levar uma palavra de esperança a quem está cansado, em dúvida ou procurando um recomeço. O ponto de partida é sempre a Bíblia, lida com calma e sem fórmulas prontas.</p>
<p>No canal do YouTube publicamos mensagens em vídeo todos os dias, sobre salvação, seguir a Cristo e a vida de fé no meio das emoções do dia a dia. Aqui no blog ficam os textos para ler com tempo, reflexões mais longas e os vídeos que acompanham cada tema.</p>
<p>Não estamos ligados a nenhuma denominação. A ideia é ajudar, não dividir.</p>
<h2>Como produzimos o conteúdo</h2>
<p>As mensagens são escritas e revisadas com apoio de ferramentas de inteligência artificial, e os vídeos usam narração sintética e imagens geradas ou licenciadas. Dizemos isso com clareza porque o leitor merece saber. O conteúdo é preparado com cuidado e voltado à edificação.</p>
{convite(cfg)}</article>"""
    escrever(out, "sobre", pagina(cfg, "Sobre", sobre, "/sobre/", "Conheça o Mentes Inspiradoras e a proposta do canal e do blog."))
    contato = f"""<article><h1>Contato</h1><p>Quer enviar um pedido de oração, uma sugestão de tema ou um comentário? Escreva para nós:</p>
<p style="font-size:1.25rem"><strong>{html.escape(cfg['email'])}</strong></p>
<p><a class="botao" target="_blank" rel="noopener" href="https://mail.google.com/mail/?view=cm&fs=1&to={html.escape(cfg['email'])}&su=Contato%20pelo%20site">Escrever pelo Gmail</a>
<a class="botao" href="mailto:{html.escape(cfg['email'])}">Abrir meu programa de e-mail</a></p>
<p style="color:var(--suave);font-size:.95rem">Se nenhum botão funcionar no seu aparelho, copie o endereço acima e escreva do e-mail que você costuma usar.</p>
<p>Respondemos assim que possível. Você também pode falar com a gente pelos comentários dos vídeos no <a href="{html.escape(cfg['youtube'])}" target="_blank" rel="noopener">YouTube</a>.</p></article>"""
    escrever(out, "contato", pagina(cfg, "Contato", contato, "/contato/", "Fale com o Mentes Inspiradoras."))
    priv = f"""<article><h1>Política de Privacidade</h1><p>Atualizada em {data_br(date.today().isoformat())}.</p>
<p>Esta política explica como o site {html.escape(cfg['dominio'])} trata informações dos visitantes, de acordo com a Lei Geral de Proteção de Dados (Lei 13.709/2018).</p>
<h2>Informações coletadas</h2><p>Não pedimos cadastro e não vendemos dados. Ao navegar, o site pode registrar dados técnicos anônimos, como páginas visitadas, tipo de aparelho e navegador. Se você nos escrever por e-mail, usamos o seu endereço apenas para responder.</p>
<h2>Cookies e publicidade</h2><p>Este site pode exibir anúncios do Google AdSense. O Google e seus parceiros usam cookies para mostrar anúncios com base nas suas visitas a este e a outros sites. Você pode gerenciar ou desativar a publicidade personalizada em <a href="https://adssettings.google.com" rel="noopener" target="_blank">adssettings.google.com</a> e saber mais em <a href="https://policies.google.com/technologies/ads?hl=pt-BR" rel="noopener" target="_blank">policies.google.com/technologies/ads</a>. Você também pode bloquear cookies nas configurações do seu navegador.</p>
<h2>Vídeos incorporados</h2><p>Os vídeos são do YouTube, exibidos pelo modo de privacidade aprimorado (youtube-nocookie.com). Ao reproduzi-los, valem os termos e a política de privacidade do Google.</p>
<h2>Links externos</h2><p>O site pode ter links para outros endereços. Não controlamos o conteúdo nem as práticas de privacidade desses sites.</p>
<h2>Seus direitos</h2><p>Você pode pedir informações sobre os seus dados, a correção ou a exclusão deles, escrevendo para <a href="mailto:{html.escape(cfg['email'])}">{html.escape(cfg['email'])}</a>.</p></article>"""
    escrever(out, "privacidade", pagina(cfg, "Política de Privacidade", priv, "/privacidade/", "Como o Mentes Inspiradoras trata os dados dos visitantes."))
    (out / "404.html").write_text(pagina(cfg, "Página não encontrada", '<div class="vazio"><h1>Página não encontrada</h1><p><a href="/">Voltar ao início</a></p></div>', "/404.html"), encoding="utf-8")

    urls = ["/", "/blog/", "/sobre/", "/contato/", "/privacidade/"] + [f"/blog/{p['slug']}/" for p in posts]
    sm = "".join(f"<url><loc>https://{cfg['dominio']}{u}</loc></url>" for u in urls)
    (out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    print(f"ok: {len(posts)} post(s), {len(urls)} paginas em {out}")

if __name__ == "__main__":
    main()
