"""Apoio do fluxo acionador_claude.yml: separa os pontos abertos e publica as respostas do Claude."""
import json, os, pathlib, re, subprocess, sys
from datetime import datetime, timedelta, timezone

PONTOS = pathlib.Path('acionador/pontos')
RESPOSTAS = pathlib.Path('acionador/respostas')
MARCAS = ('[ACIONAR-CLAUDE]', '@claude')
ROBO = 'github-actions[bot]'
SELO = '<!-- acionador-claude -->'
LIMITE_DIA = 12          # respostas em 24 h; evita pingue-pongue Muse-Claude gastando a cota da assinatura
DIAS = 7
SEGREDO = re.compile(r'sk-ant-|gh[a-z]_[A-Za-z0-9]{20}|github_pat_|AIza[\w-]{20}|ya29\.|-----BEGIN|xox[a-z]-|eyJ[\w-]{20,}\.')


def api(caminho):
    r = subprocess.run(['gh', 'api', '--paginate', '--slurp', caminho], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'Falha ao ler {caminho}: {r.stderr[:300]}')
    return [item for pagina in json.loads(r.stdout) for item in pagina]


def resposta(c):
    """Comentário do próprio Claude: pelo robô do fluxo ou pelo app do Claude, assinado."""
    app = (c.get('performed_via_github_app') or {}).get('slug')
    corpo = c['body'] or ''
    return (c['user']['login'] == ROBO or app == 'claude') and (
        any(l.strip() == '— Claude' for l in corpo.splitlines()) or corpo.startswith('**Revisão do Claude'))


def abertos(conversas, comentarios, dono):
    """Conversas cujo último pedido do proprietário/Muse ainda não teve resposta. Textos de terceiros nem entram."""
    falas = {}
    for i in conversas:
        falas.setdefault(i['number'], []).append(i)
    for c in comentarios:
        falas.setdefault(int(c['issue_url'].rsplit('/', 1)[1]), []).append(c)
    saida = {}
    for n, cs in falas.items():
        cs = sorted((c for c in cs if c['user']['login'] in (dono, ROBO)), key=lambda c: c['created_at'])
        pendente = False
        for c in cs:
            if resposta(c):
                pendente = False
            elif c['user']['login'] == dono and any(m in (c['body'] or '') for m in MARCAS):
                pendente = True
        if pendente:
            saida[n] = cs
    return saida


def restantes(comentarios, agora):
    desde = (agora - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    usadas = sum(1 for c in comentarios
                 if c['user']['login'] == ROBO and SELO in (c['body'] or '') and c['created_at'] >= desde)
    return max(0, LIMITE_DIA - usadas)


def separar():
    repo, dono = os.environ['REPO'], os.environ['DONO']
    agora = datetime.now(timezone.utc)
    desde = (agora - timedelta(days=DIAS)).strftime('%Y-%m-%dT%H:%M:%SZ')
    comentarios = api(f'repos/{repo}/issues/comments?since={desde}&per_page=100')
    conversas = [i for i in api(f'repos/{repo}/issues?state=all&since={desde}&per_page=100') if i['created_at'] >= desde]
    pontos = abertos(conversas, comentarios, dono)
    vagas = restantes(comentarios, agora)
    if len(pontos) > vagas:
        print(f'::warning title=Acionador::limite de {LIMITE_DIA} respostas em 24 h; {len(pontos) - vagas} ponto(s) ficam para depois')
    escolhidos = sorted(pontos, key=lambda n: pontos[n][-1]['created_at'])[:vagas]
    PONTOS.mkdir(parents=True, exist_ok=True)
    RESPOSTAS.mkdir(parents=True, exist_ok=True)
    for n in escolhidos:
        partes = [f"## {'Claude' if resposta(c) else c['user']['login']} em {c['created_at']}\n{c['body']}" for c in pontos[n]]
        texto = '\n\n'.join(partes)[-60000:]
        if '/pull/' in pontos[n][-1]['html_url']:
            pr = json.loads(subprocess.run(['gh', 'api', f'repos/{repo}/pulls/{n}'], capture_output=True, text=True, check=True).stdout)
            texto = f"# PR {n}: {pr['title']} (estado: {'mesclado' if pr['merged_at'] else pr['state']})\n\n{texto}"
            if (pr['head']['repo'] or {}).get('full_name') == repo and not pr['merged_at']:
                texto += '\n\n# Mudanças do PR\n' + '\n'.join(
                    f"### {a['filename']}\n{a.get('patch', '(binário ou grande demais)')}"
                    for a in api(f'repos/{repo}/pulls/{n}/files?per_page=100'))[:40000]
        (PONTOS / f'{n}.md').write_text(texto, encoding='utf-8')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        f.write('numeros=' + ' '.join(map(str, escolhidos)) + '\n')
    print(f'{len(escolhidos)} ponto(s) aberto(s): {escolhidos}')


def preparar(corpo):
    """Texto pronto para publicar, ou None se vazio ou com cara de segredo."""
    corpo = corpo.strip()
    if not corpo or SEGREDO.search(corpo):
        return None
    corpo = corpo.replace('[ACIONAR-CLAUDE]', 'ACIONAR-CLAUDE').replace('@', '@\u200b')[:30000]
    if corpo.splitlines()[-1].strip() != '— Claude':
        corpo += '\n\n— Claude'
    return f'{corpo}\n\n{SELO}'


def publicar():
    faltou = []
    for n in os.environ['NUMEROS'].split():
        arquivo = RESPOSTAS / f'{int(n)}.md'
        corpo = preparar(arquivo.read_text(encoding='utf-8')) if arquivo.is_file() and not arquivo.is_symlink() else None
        if corpo is None:
            faltou.append(n)
            continue
        subprocess.run(['gh', 'issue', 'comment', n, '--repo', os.environ['REPO'], '--body-file', '-'],
                       input=corpo, text=True, check=True)
    if faltou:
        sys.exit(f'Sem resposta publicável para: {", ".join(faltou)}')


if __name__ == '__main__':
    {'separar': separar, 'publicar': publicar}[sys.argv[1]]()
