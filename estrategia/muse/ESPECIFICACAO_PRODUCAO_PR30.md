> Cópia da proposta do PR 30 (Muse, 25/12/2026). Vale com os ajustes de `estrategia/notas/decisoes-muse-claude.md` e com o contrato de
> `estrategia/notas/pacote-de-episodio.md`: sem piloto, sem aprovação por episódio e com os dois horários mantidos.

# Especificação de integração Muse + Claude via Git
## Canal Mentes Inspiradoras — novo processo de produção

**Decisão do dono (kleber, 23/12/2026):** encerrar a espera pelo experimento
(leitura prevista para 02/01/2027), reformular o processo e integrar a
plataforma Muse em paralelo com o Claude, via Git, no repositório
`MORPHESCAR/agenttube-autonomo`.

**Regra de governança inegociável:** o Claude mantém **autonomia completa**
dentro do Git — analisa, edita e modifica sem autorização prévia do kleber,
como já faz hoje. Esta especificação não reduz essa autonomia; ela define
como o Muse entra **sem disputar o volante** com o Claude.

---

## 1. Papéis

| Papel | Responsabilidade |
|---|---|
| **kleber (dono)** | Define direção, temas e formato. Não é gargalo operacional: não aprova PR a PR. Recebe relatórios e decide mudanças de rumo. |
| **Claude (operador integral do Git)** | Dono do repositório e do pipeline. Autonomia completa para analisar, editar, modificar, mergear e publicar. Revisa, corrige ou rejeita pacotes do Muse. Decide a implementação técnica. |
| **Muse (produtor de conteúdo)** | Pauta, roteiro, narração (voz aprovada na amostra), storyboard de cenas ilustrando cada trecho, legendas, miniatura, título/descrição/tags, análise de desempenho e propostas de melhoria. Entrega tudo como pacote de episódio via branch/PR. |
| **GitHub Actions** | Renderiza, valida e publica no YouTube com os secrets já existentes. Registra o resultado no repositório. |

Princípio: **um dono por camada.** Muse não edita código do pipeline;
Claude não precisa gerar conteúdo. Se o Claude quiser alterar um pacote do
Muse, altera — a palavra final dentro do Git é dele.

## 2. Formato alvo

- **1 vídeo longo por dia** (8–12 min no dia a dia; especial de ~20 min
  semanal) + **1 Short por dia do mesmo tema** (trecho mais forte do longo,
  com chamada para o vídeo completo).
- **Temas:** consolo, esperança, gratidão e recomeço, em rodízio semanal.
  A dor entra no título (é quem clica); o consolo é o que a pessoa encontra
  dentro. Cada episódio ancorado em personagem, história ou versículo nomeado.
  Pelo menos um título por dia com termo buscável. Sem repetir tema/título
  em 30 dias.
- **Visual:** cenas ilustrando diretamente cada trecho da narração
  (~5–6 cenas/minuto), paleta consistente, legendas queimadas legíveis,
  versículo na tela a cada citação.
- **Narração:** voz da amostra aprovada pelo kleber, gerada no ambiente do
  Muse e entregue como arquivo de áudio no pacote (o Actions não sintetiza
  essa voz; recebe o áudio pronto).
- **Intro/outro atuais preservados (decisão do kleber, 23/12/2026):** a tela
  inicial com o logo do canal (`inicio.mp4`, hoje cortada para 3 s em
  `ABERTURA_SEGUNDOS`) e a tela final com a mensagem para se inscrever no
  canal (`final.mp4` + `TEXTO_FINAL`, hoje narrado por cima da imagem em
  `preparar_intro`, em `agente_autonomo.py`) **devem ser mantidas como estão**.
  O episódio novo do Muse entra **no meio**: intro atual → miolo novo
  (cenas + narração do Muse) → outro atual. O que muda é o padrão do miolo e
  a narração, não as telas de abertura e encerramento. Para não trocar de voz
  no encerramento, o convite final deve ser narrado na mesma voz do Muse
  (áudio entregue no pacote ou reaproveitado), mantendo o visual e o texto
  atuais — a implementação é decisão do Claude, que mantém autonomia completa.
- **Instagram só em vídeo curto (decisão do kleber, 24/12/2026):** a
  publicação do Instagram é o Reel a partir do Short de cada vídeo do dia,
  no mesmo estilo do YouTube (vertical, voz do episódio, legenda palavra a
  palavra, gancho nos 2 primeiros segundos, fechamento chamando para o
  YouTube). **Sem carrossel estático** como publicação — imagem parada não
  substitui o vídeo curto.

## 3. O pacote de episódio (contrato entre Muse e Claude)

Cada episódio é uma pasta versionada. O Muse abre uma branch
`episodio/AAAA-MM-DD-<slug>` e um PR com:

```
episodios/AAAA-MM-DD-<slug>/
  episodio.json        # manifesto (ver abaixo)
  roteiro.md           # roteiro completo com marcações de cena
  narracao-longo.mp3   # áudio do vídeo longo (ou referência a release asset)
  narracao-short.mp3   # áudio do Short
  legendas-longo.srt
  legendas-short.srt
  cenas/               # imagens na ordem do storyboard
  storyboard.json      # cena -> trecho da narração -> timing
  miniatura.jpg
  metadados.md         # título, descrição, tags, comentário fixado sugerido
```

`episodio.json` (campos mínimos):

```json
{
  "schema": 1,
  "id": "2026-12-24-consolo-natal",
  "data": "2026-12-24",
  "pilar": "consolo",
  "tema": "...",
  "base_biblica": ["Lucas 2:10-11"],
  "longo": { "titulo": "...", "duracao_alvo_s": 600, "audio": "narracao-longo.mp3" },
  "short": { "titulo": "...", "audio": "narracao-short.mp3" },
  "publicar_em": "2026-12-24T20:00:00-03:00",
  "status": "pronto"
}
```

Regras do contrato:
- **Idempotência:** `id` é a chave única. Se já existir registro de
  publicação para esse `id`, o workflow não publica de novo — resolve o
  achado crítico da análise (duplicação).
- **Arquivos pesados** (áudio, imagens) vão como assets de GitHub Release
  ou Git LFS, com hash no manifesto, para não inchar o repositório
  (hoje ~150 MB). O Claude escolhe o mecanismo; o contrato é o manifesto.
- **Status** evolui no próprio manifesto: `pronto` → `publicado`
  (com `video_id` e `short_id` gravados pelo workflow) ou `falhou`
  (com motivo). O histórico do Git é o registro de auditoria.

## 4. Fluxo diário

1. **Muse produz** o pacote do dia seguinte em horário agendado e abre o PR.
2. **Claude revisa com autonomia total:** pode mergear como está, corrigir
   qualquer arquivo (roteiro, título, cenas, código) ou rejeitar com motivo
   registrado no PR. Sem precisar de autorização do kleber.
3. **Merge na main dispara o workflow** `publicar_episodio.yml`, que:
   valida o manifesto e os arquivos, confere idempotência pelo `id`,
   renderiza longo e Short com ffmpeg (longo = `inicio.mp4` atual + episódio
   novo + `final.mp4` atual, ver seção 2), sobe para o YouTube com os secrets
   existentes, fixa o comentário com link entre Short e longo, e commita
   o resultado (`video_id`, `short_id`, horário) de volta no manifesto.
4. **Muse confere no dia seguinte:** publicação saiu? duplicou? Como
   performou? Ajusta pauta, título e roteiro dos próximos episódios e
   reporta ao kleber em resumo curto — sem exigir ação dele.

Validações automáticas mínimas antes de publicar: manifesto válido, áudio
presente e com duração compatível, cenas presentes para todos os trechos,
título dentro do limite, `id` inédito, nenhum secret em arquivo do pacote.

## 5. O que o Claude precisa implementar (ele decide o como)

1. Workflow `publicar_episodio.yml` (render + upload + registro de resultado),
   reaproveitando o que já existe de upload/concurrency.
2. Validador do pacote (schema do manifesto + checagens acima) rodando no PR.
3. Trava anti-duplicação por `id` de episódio (e, idealmente, retroativa
   para o fluxo atual enquanto ele existir).
4. Desligamento programado do formato antigo (2 horizontais + 2 Shorts
   gerados pelo Gemini) **somente após o piloto novo aprovado** — com o
   caminho de volta preservado (workflows antigos desativados, não apagados).
5. Encerramento formal do experimento atual no LEIAME: leitura antecipada,
   resultado com ressalvas (amostra pequena, feriados) e decisão registrada.
6. Correções da pauta anterior que continuam válidas: bug do teste do
   Diretor, `.gitignore`, permissions mínimas, fim do `git add -A`,
   modelo Gemini fixado onde ele ainda for usado (blog/Diretor/Alcance).
7. `CLAUDE.md`/`OPERACAO.md` documentando o novo processo, papéis e o
   contrato do pacote — para nenhum dos dois agentes depender de conversa.

O Diretor do Canal permanece pausado até o formato novo estabilizar;
a reativação é decisão do Claude com o kleber, não automática.

## 6. Plano de transição (sem buraco no canal)

**Fase A — Conexão e contrato (imediato)**
- kleber conecta o GitHub ao Muse e seleciona o repositório.
- Claude recebe esta especificação, contesta o que discordar e implementa
  o workflow receptor numa branch. Sistema atual segue publicando.

**Fase B — Piloto (1 episódio)**
- Muse produz o primeiro pacote completo no formato novo (sugestão: tema
  de consolo/esperança de Natal, aproveitando a data).
- Claude revisa com autonomia total, mergeia e o workflow publica.
- kleber assiste e aprova (ou pede ajustes) voz, ritmo, cenas e embalagem.
- Se algo falhar, o formato antigo continua no ar — nenhum dia sem vídeo.

**Fase C — Rotina paralela (7 dias)**
- Novo formato publica 1 longo + 1 Short/dia; formato antigo é reduzido
  ou pausado conforme decisão do Claude com o kleber.
- Muse reporta desempenho diário; ajustes finos de título/miniatura/tema.

**Fase D — Virada (após piloto + semana estáveis)**
- Formato antigo desativado (workflows preservados para rollback).
- Novo formato vira o padrão; experimento de 30 dias medindo mediana de
  views, CTR e retenção contra a linha de base registrada na análise
  de 23/12/2026 (mediana ~3 views nos horizontais, 22 inscritos).
- Revisão ao fim dos 30 dias: manter, ajustar cadência ou escalar.

## 7. Riscos e proteções

- **Dois agentes, um repositório:** fronteiras por camada (seção 1),
  branches nomeadas por episódio, Claude como dono final da main.
- **Dependência da produção do Muse:** se um pacote não chegar, o
  workflow não inventa episódio — o Claude pode gerar um episódio de
  contingência pelo fluxo antigo ou pular o dia registrando o motivo.
- **Custo e cota:** 1 longo + 1 Short/dia reduz uploads e chamadas de API
  em relação aos 4/dia atuais; narração e cenas são geradas fora do Actions.
- **Qualidade teológica:** versículos conferidos no roteiro, sem promessa
  de prosperidade/cura, parábola declarada como imaginação — mesmas regras
  editoriais que o sistema já usa.
- **Rollback:** qualquer fase pode voltar ao formato anterior reativando
  os workflows antigos; nenhum dado é apagado na transição.

## 8. Critérios de sucesso (30 dias do formato novo)

- Publicação diária sem duplicação e sem buraco.
- Mediana de visualizações do longo acima da linha de base atual (~3),
  com tendência de crescimento semana a semana.
- Short gerando tráfego mensurável para o longo (comentário fixado/CTA).
- Inscritos crescendo acima dos 22 atuais de forma consistente.
- kleber sem precisar operar nada no dia a dia — só direção e relatórios.
