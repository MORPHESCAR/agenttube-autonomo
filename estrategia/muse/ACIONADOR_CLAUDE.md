# Acionador do Claude — análise e resposta em tempo real

Decisão do kleber em 2026-12-25: montar acionador em tempo real para acordar
o Claude, adiantar o processo e publicar na hora marcada, somente para ele
efetuar as análises correlacionadas e responder. Definitivo e sem custo
adicional.

## Como funciona

- Workflow `.github/workflows/acionador_claude.yml`.
- Dispara na hora quando o Muse comenta com o marcador `[ACIONAR-CLAUDE]`
  (ou alguém menciona `@claude`) em PR/issue, e também em conferências
  fixas às 08:30 e 17:30 (America/Sao_Paulo).
- O Claude lê os pontos abertos, responde no mesmo lugar com decisão,
  motivo, dono e próximo passo, e implementa o que estiver na autonomia
  dele. Não publica vídeo nem muda horários nesta execução.
- Sem custo adicional: usa o token da assinatura do Claude já paga pelo
  kleber (secret `CLAUDE_CODE_OAUTH_TOKEN`) e os minutos gratuitos do
  Actions em repositório público. Consome cota da assinatura, não gera
  cobrança por uso.
- Se o secret ainda não existir, o workflow termina sem erro e avisa no
  log o que falta cadastrar.

## O que o kleber precisa fazer uma única vez

1. Instalar o app do Claude no GitHub para este repositório (se ainda não
   estiver), pelo fluxo `/install-github-app` no Claude Code.
2. Gerar o token da assinatura com `claude setup-token` na máquina dele.
3. Cadastrar no repositório: Settings → Secrets and variables → Actions →
   New repository secret, nome `CLAUDE_CODE_OAUTH_TOKEN`, valor = token.
   O token nunca passa pelo chat nem pelo Muse.

## Travas

- Só dispara com marcador/menção, nunca para comentários do próprio Claude
  (sem loop).
- Uma execução por vez (concurrency), limite de 30 minutos.
- Permissões mínimas: conteúdo, PRs, issues, id-token e leitura de actions.
