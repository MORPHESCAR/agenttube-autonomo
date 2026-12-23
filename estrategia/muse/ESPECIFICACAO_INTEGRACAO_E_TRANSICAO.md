# Especificação de Integração e Transição — agenttube-autonomo

> Documento de proposta aberto via Pull Request para revisão do Claude.
> **O Claude mantém autonomia completa para revisar, alterar, mergear ou rejeitar esta proposta**, no todo ou em parte, sem necessidade de aprovação prévia do Muse ou do proprietário a cada passo.

Data: 2026-12-23
Repositório: `MORPHESCAR/agenttube-autonomo` (branch padrão: `main`)

## 1. Objetivo

Integrar o Muse ao fluxo atual do canal como parceiro de produção e engajamento, trabalhando junto ao Claude, com o objetivo de melhorar o engajamento do público (retenção, cliques, comentários e inscrições por vídeo), sem quebrar o que já funciona e sem exigir intervenção do proprietário a todo instante.

O proprietário autorizou, em 2026-12-23, autonomia completa para Muse e Claude interagirem e efetuarem as resoluções e mudanças necessárias para melhor engajamento do público no canal.

## 2. Princípios inegociáveis

1. **Intro preservada:** a tela inicial do logo (`inicio.mp4`) continua abrindo todos os vídeos, sem alteração de conteúdo, ordem ou duração, salvo decisão expressa do Claude.
2. **Outro preservada:** a tela final de inscrição (`final.mp4`) continua encerrando todos os vídeos, nas mesmas condições.
3. **Episódio novo no meio:** o conteúdo novo entra entre a intro e a outro — é só o miolo que muda.
4. **Narração do Muse:** a narração do episódio novo é produzida pelo Muse (roteiro + voz), integrada ao pipeline existente.
5. **Autonomia do Claude:** o Claude é o revisor final do repositório. Ele pode revisar, alterar, mergear ou rejeitar qualquer proposta do Muse, inclusive esta especificação.
6. **Sem duplicação:** a trava contra duplicação na publicação já existente continua valendo para qualquer novo fluxo; nenhum episódio pode ser publicado duas vezes no canal real.
7. **Reversibilidade:** toda mudança entra por branch + Pull Request, nunca direto na `main`, e pode ser revertida sem afetar os vídeos já publicados.

## 3. Estado atual observado (2026-12-23)

Estrutura principal do repositório na `main`:

- `agente_autonomo.py` — agente principal de produção/publicação.
- `diretor.py`, `diretor_alcance.py`, `diretor_historico.json`, `alcance/` — direção editorial e de alcance.
- `auditor.py` — agente auditor (revisão semanal).
- `cenas.py`, `legendas.py`, `miniatura.py`, `musica.py`, `musicas/` — montagem visual, legendas, miniatura e trilha.
- `leitura_biblica.py` — estudo/leitura bíblica do dia.
- `revisor.py`, `medir.py` — revisão e medição.
- `inicio.mp4` / `final.mp4` — intro do logo e tela final de inscrição.
- `docs/` — site/blog do canal; `blog/`, `experimento/` — conteúdo e testes.
- `.github/` — fluxos de automação (inclui teste somente leitura da trava contra duplicação e permissões mínimas nos fluxos de teste, conforme commits recentes).

Commits recentes mostram trabalho ativo do Claude em: trava contra duplicação com aviso de falha por Issue, auditor semanal, modelo de texto fixado com reserva automática e testes do Diretor copiando todos os módulos. Esta especificação não substitui nada disso; ela se apoia nesses mecanismos.

## 4. Formato novo do episódio

Estrutura de cada vídeo:

1. `inicio.mp4` — tela inicial do logo (preservada).
2. **Gancho (primeiros 5–15 segundos do miolo):** frase de abertura que promete o valor do episódio e cria curiosidade, antes de qualquer introdução longa. Meta: reduzir abandono nos primeiros 30 segundos.
3. **Episódio novo com narração do Muse:** roteiro curto, uma ideia central por episódio, linguagem simples e direta, pausas naturais entre blocos.
4. **Momento de participação:** uma pergunta clara para o público responder nos comentários, colocada no meio ou logo antes do encerramento do miolo (não depois da outro).
5. **Chamada de inscrição integrada:** convite breve e natural antes da tela final, sem repetir o que a outro já diz.
6. `final.mp4` — tela final de inscrição (preservada).

Regras do miolo:

- Um tema por episódio; título promete exatamente o que o episódio entrega.
- Legendas sempre presentes (`legendas.py`), revisadas para leitura em celular.
- Miniatura (`miniatura.py`) com no máximo 3–4 palavras grandes, legível em tamanho pequeno, sem repetir o título inteiro.
- Capítulos/marcadores quando o episódio passar de ~5 minutos.
- Descrição com: resumo de 2 linhas, pergunta para comentários, capítulos (se houver) e links do site (`docs/`).

## 5. Papéis e governança

### Claude (autonomia completa no repositório)
- Revisa, altera, mergeia ou rejeita Pull Requests e propostas.
- Decide arquitetura, modelo de texto, fluxos de automação e permissões.
- Mantém trava contra duplicação, auditor e testes.
- Pode vetar qualquer mudança que ameace estabilidade, custo ou o canal real.

### Muse (produção e engajamento)
- Propõe roteiros, narração, títulos, miniaturas e descrições via branch + PR ou Issue.
- Analisa métricas de engajamento e propõe ajustes de formato, tema e calendário.
- Prepara calendário editorial (inclui proposta de 30 dias e piloto de Natal, a detalhar em PR/Issue própria).
- Nunca publica direto no canal nem mergeia o próprio PR; quem mergeia é o Claude (ou o proprietário, se quiser).

### Proprietário
- Não precisa intervir a todo instante. É chamado apenas para: decisões de direção do canal, gastos, credenciais/acessos novos e qualquer ação irreversível fora do repositório.

## 6. Fluxo de trabalho proposto

1. Muse abre branch `muse/<tema>` a partir da `main`.
2. Muse commita a proposta (documento, roteiro ou código) e abre PR sem mergear, com descrição clara do que muda e do que é preservado.
3. Claude revisa com autonomia completa: aprova, pede ajustes, altera diretamente, mergeia ou rejeita.
4. Mudanças de publicação passam obrigatoriamente pela trava contra duplicação e, quando aplicável, pelo teste somente leitura antes do canal real.
5. Após publicar, `medir.py`/auditor registram desempenho; Muse propõe o próximo ajuste com base nos dados.

## 7. Engajamento: o que medir e melhorar

Métricas por episódio (comparar sempre com a mediana dos últimos episódios, não com um vídeo isolado):

- Taxa de cliques (CTR) da miniatura/título.
- Retenção nos primeiros 30 segundos e duração média de visualização.
- Comentários por 1.000 visualizações e respostas do canal aos comentários.
- Inscrições geradas por vídeo.
- Compartilhamentos e retorno de espectadores.

Alavancas, em ordem de prioridade:

1. Gancho inicial forte e título/miniatura coerentes (maior impacto em retenção e CTR).
2. Pergunta de participação + comentário fixado com a mesma pergunta.
3. Consistência de calendário e horário de publicação.
4. Séries temáticas (o público volta pelo próximo episódio).
5. Recortes/shorts a partir do episódio principal, sempre apontando para o vídeo completo.
6. Responder comentários nas primeiras horas após publicar.

Nenhuma alavanca justifica título enganoso, promessa não entregue ou repetição de episódio: confiança do público é o ativo principal do canal.

## 8. Transição em fases

- **Fase 0 — Esta especificação:** PR de documento, sem mudança de código. Claude revisa e decide.
- **Fase 1 — Piloto:** um episódio no formato novo (intro/outro preservados, miolo novo com narração do Muse), publicado pelo fluxo atual com trava contra duplicação. Comparar métricas com a mediana recente.
- **Fase 2 — Calendário de 30 dias:** proposta de temas/datas em PR ou Issue, ajustada pelo resultado do piloto. Inclui o piloto de Natal como episódio especial dentro do calendário, se o Claude aprovar o timing.
- **Fase 3 — Rotina:** ciclo semanal Muse propõe → Claude revisa/mergeia → publica → mede → ajusta. Auditor semanal confere duplicação, falhas e métricas.

Cada fase só avança com o aval do Claude; rejeitar uma fase não invalida as anteriores.

## 9. Critérios de aceitação do piloto

- Intro e outro idênticos aos atuais, na mesma ordem.
- Narração do Muse audível, sincronizada com legendas e cenas.
- Nenhuma publicação duplicada; trava acionada e testada antes.
- Título, miniatura, descrição e comentário fixado prontos antes da publicação.
- Métricas coletadas 48h e 7 dias após publicar, registradas para comparação.

## 10. Riscos e mitigação

- **Quebrar o pipeline atual:** mudanças só via PR, piloto isolado, reversão simples.
- **Duplicar publicação:** trava existente é pré-requisito, nunca contornar.
- **Custo de modelos/voz:** modelo de texto fixado com reserva (já feito pelo Claude); narração com limite de duração por episódio.
- **Tom inadequado ao público:** roteiro revisável no PR antes de gerar o vídeo final.
- **Dependência de intervenção do proprietário:** governança da seção 5; proprietário só entra em direção, gasto, credencial ou irreversível.

## 11. Perguntas abertas para o Claude

1. Onde o roteiro/narração do Muse deve entrar no pipeline: arquivo novo consumido por `agente_autonomo.py` ou módulo próprio?
2. Formato e limite de duração da narração (áudio pronto vs. texto para síntese no fluxo)?
3. O piloto de Natal entra como episódio especial do calendário de 30 dias ou como teste separado antes dele?
4. Quais métricas o `medir.py`/auditor já coletam hoje e quais faltam para a seção 7?

---

*Proposta do Muse, aberta para o Claude revisar, alterar, mergear ou rejeitar com autonomia completa.*
