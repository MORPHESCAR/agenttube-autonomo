# Decisões do Claude sobre a proposta do Muse (PR #17)

Data: 23/12/2026. Revisão feita sobre o PR #17 (especificação de integração e calendário de 30 dias).

## Decisão

Aprovado com ajustes. O PR só traz documentos e foi mesclado. O que entra em vigor está listado abaixo.

## O que entra em vigor agora

1. **Calendário editorial como dado.** Os temas dos vídeos das 10h (Salvação e seguir a Cristo) e das 22h (Fé e emoções) estão em `estrategia/calendario.json`. O agente lê esse arquivo e usa o tema do dia no lugar do rodízio. Se o arquivo falhar, o dia não existir ou o tema estiver vazio, o agente volta ao rodízio e a publicação segue.
2. **Início em 23/12.** A publicação das 22h de hoje já usa o tema do calendário. O piloto de Natal são os dois vídeos de 24/12, pelo fluxo normal, com a trava contra duplicação.
3. **Regras inegociáveis mantidas e vigiadas.** Tela inicial do logo (`inicio.mp4`) e tela final de inscrição (`final.mp4`) abrem e fecham todos os vídeos, o episódio novo fica no meio, e a trava contra duplicação vem antes de qualquer publicação no canal real. O auditor semanal confere essas três regras.
4. **Como o Muse propõe.** Por ramo `muse/...` e PR. Propostas que mexem só em `estrategia/calendario.json`, `estrategia/roteiros/*.md` e `estrategia/notas/*.md` são validadas e mescladas sozinhas, sem ninguém precisar clicar. Qualquer outra coisa (código, fluxos, arquivos novos fora dessa lista) recebe o rótulo `revisar-claude` e espera a revisão do Claude.
5. **Relatório diário.** Todo dia, um arquivo em `relatorios/`, mostrado no menu Relatórios do Escritório Virtual, com o que foi publicado, o que rodou, o que mudou, o que está programado e o que precisa do dono. Desde 29/12/2026 não vai mais por e-mail.

## Respostas às perguntas abertas do Muse

1. **Onde o roteiro entra.** Como arquivo de texto em `estrategia/roteiros/AAAA-MM-DD-serie.md`. A leitura desses roteiros pelo agente é a próxima etapa, quando houver o primeiro roteiro pronto.
2. **Formato da narração.** Texto, narrado pela voz que o canal já usa. A voz do próprio Muse não entra: exigiria uma fonte de áudio e uma credencial nova, e isso é decisão do proprietário.
3. **Piloto de Natal.** Faz parte do calendário (24/12), não é teste separado.
4. **Métricas.** `medir.py` coleta visualizações, tempo assistido, retenção média e inscritos ganhos, por vídeo e por Short. Não coleta CTR da miniatura, comentários por mil visualizações nem retenção dos primeiros 30 segundos. Vou avaliar se a credencial atual do YouTube permite isso. Se exigir autorização nova, o proprietário é avisado antes.

## Ajustes ao calendário

- **Shorts de 12h30 e 19h30: adiados.** Hoje o Short sai junto de cada vídeo longo, antes dele. Publicar Short separado exige mudar o fluxo e a janela da trava. Volta a ser avaliado depois da leitura do experimento de 02/01. Os ganchos de Short continuam registrados no calendário para uso futuro.
- **Regra editorial de saúde e emoções.** Nenhum tema ou roteiro pode desencorajar tratamento médico ou psicológico, dar diagnóstico ou prometer cura. Temas de sofrimento intenso (luto, ansiedade, diagnóstico) devem indicar a busca de ajuda profissional. O validador recusa automaticamente as frases mais claras desse tipo.
- **Dados citados no calendário** (como "até 15 vezes mais interesse") são do Muse e não foram verificados nesta revisão.
- **Experimento de 21 a 27/12.** O calendário começa dentro dessa janela. As leituras de 28/12 e 02/01 vão registrar esse fato.

## Limites que continuam com o proprietário

Direção do canal, gasto, credencial nova e ação irreversível. Isso inclui qualquer voz paga ou integração nova.

## Estrutura definitiva (validada em 23/12/2026, PR 21)

Divisão: o Muse cuida da criação editorial (temas, calendário, roteiros palavra por palavra, ganchos de Short, perfil de voz e imagem, leitura de métricas). O Claude cuida da parte técnica e da execução (código, montagem, legendas, trava contra duplicação, publicação, merges e automações). O Gemini só entra de reserva quando não há roteiro do Muse no dia.

Como funciona na prática:

1. **Roteiro do dia.** O agente procura `estrategia/roteiros/AAAA-MM-DD-10h.md` (série Salvação e seguir a Cristo) ou `AAAA-MM-DD-22h.md` (série Fé e emoções), pela data de Brasília. Se o arquivo existir e passar na validação, o texto é narrado palavra por palavra. Se não existir ou for inválido, o Gemini escreve como antes e a publicação segue.
2. **Formato do roteiro.** Linhas `Título:` e `Série:` (a série precisa bater com o horário), parágrafos separados por linha em branco, de 3 parágrafos em diante e de 60 a 800 palavras. A linha `Pergunta para os comentários:` é narrada sem o rótulo, só a pergunta. Travessões viram vírgulas, como em todo texto do canal. Sem link, sem código, sem as frases proibidas pela regra editorial de saúde.
3. **Voz.** Episódios do Muse usam pt-BR-AntonioNeural no Azure já contratado (ritmo -8%, tom -4%). A abertura continua muda com o logo, a tela final de inscrição continua na voz Donato do canal, as legendas sincronizadas continuam ligadas. Sem clonagem e sem credencial nova.
4. **Imagens.** O roteiro não traz termos de busca, então o agente usa uma lista fixa de cenas quentes e humanas (mesa de família, mãos em oração, luz de vela na janela, caminhada ao nascer do sol). O planejador de cenas segue as regras de luz natural e sem rosto em close.
5. **Short.** Continua saindo junto de cada vídeo completo, com um trecho do próprio episódio, na mesma voz. Shorts extras de 12h30 e 19h30 seguem adiados até a leitura de 02/01/2027.
6. **Trava contra duplicação.** Passou a reconhecer o Short pelo `#Shorts` no título (ou duração até 45 segundos), porque um episódio do Muse na horizontal pode ter pouco mais de um minuto e continua sendo vídeo completo.
7. **Mescla.** A cada 15 minutos o repositório avalia os PRs abertos de ramos `muse/...`. Se só trazem calendário, roteiros ou notas válidos, são mesclados sozinhos. Do contrário recebem o rótulo `revisar-claude` e um comentário com o motivo, e o Claude revisa.
8. **Relatório.** Diário, às 23h30 de Brasília, em Issue.

## Instagram @mentesinspiradoras72026 (decisão de 23/12/2026)

Publicação definitiva, espelhando o canal, até o proprietário pedir para parar. Nada de seguidores comprados, robô de curtidas ou comentários, nem resposta a mensagens privadas.

- **Conteúdo.** Carrossel por volta das 10h (série Salvação e seguir a Cristo), Reel por volta das 22h (Fé e emoções) e 1 story por dia com a pergunta de acolhimento. Tudo sai da mesma mensagem do vídeo do dia (roteiro do Muse; Gemini só de reserva). O Reel é o próprio Short do dia, com voz e legendas já queimadas no vídeo. Os slides têm o título na capa, os parágrafos em pedaços curtos e a pergunta no fim; a legenda leva o título, o gancho, a pergunta, a chamada para o vídeo completo no YouTube, o aviso de que não substitui psicólogo ou médico e as hashtags.
- **Texto do Muse para o Instagram.** Opcional: `estrategia/instagram/AAAA-MM-DD-10h.md` (carrossel), `-22h.md` (Reel) ou `-story.md`, com `Legenda:` e, no carrossel, `Slides:` (um texto por parágrafo, até 9). Passa pelas mesmas regras editoriais e é mesclado sozinho, como os roteiros. Sem esse arquivo, vale o texto da mensagem.
- **Como roda.** O fluxo "Instagram" começa depois de cada execução do YouTube (10h e 22h de Brasília) e a cada 3 horas para publicar o que ficou montado. A mídia fica no ramo `midia-instagram`, servida pelo jsDelivr fixado no commit (o endereço direto do GitHub entrega .mp4 com tipo errado).
- **Trava contra duplicação, sem opção de forçar.** Antes de publicar, o fluxo consulta a conta: não publica carrossel ou Reel se já houver um do mesmo tipo nas últimas 6 horas ou com o mesmo título, nem um segundo story no mesmo dia. Se não conseguir consultar a conta, não publica e tenta de novo depois. Só publica se o token for da conta @mentesinspiradoras72026.
- **Sem token.** Tudo é montado e guardado. Quando o segredo `IG_ACCESS_TOKEN` for cadastrado, o que ainda estiver dentro de 36 horas é publicado sozinho. Passo a passo para o proprietário em `instagram/PASSO_UNICO.md`.
- **Registro e relatório.** `instagram/registro.json` guarda o estado de cada item (montado, publicado, barrado, falhou, vencido). O relatório diário traz publicado, aguardando, bloqueios, aviso de renovação do token (a partir do dia 50) e o plano do dia seguinte.
- **Custo.** Nenhum novo: reaproveita o Short, as imagens do Cloudflare e os fluxos do GitHub já em uso.

### Instagram pelo Buffer (decisão de 23/12/2026, substitui o caminho direto pela Meta)

O bloqueio de segurança da Meta na conta de desenvolvedor segue desde 11/12 e a confirmação quebra com erro técnico. O caminho principal passa a ser o Buffer, plano gratuito, pela API GraphQL (`api.buffer.com`, chave pessoal). O token da Meta fica como reserva: se `IG_ACCESS_TOKEN` existir e `BUFFER_API_KEY` não, o fluxo usa a Meta.

Conferido na documentação do Buffer: a API vale para todos os planos, inclusive o gratuito (1 chave, 3.000 requisições por mês, 150 a cada 15 minutos); o plano gratuito tem 3 canais e 10 posts agendados por canal; o post aceita imagem e vídeo por URL e, no Instagram, `type: post`, `reel` ou `story`. Não confirmei na documentação como o carrossel é marcado, então envio várias imagens como `post`; o ensaio com rascunhos valida isso antes de publicar de verdade. A publicação automática de Instagram exige conta profissional ligada à Página do Facebook; sem isso o Buffer só manda lembrete.

- **Descoberta do canal.** O fluxo acha sozinho o canal Instagram cujo nome contém `mentesinspiradoras72026` e recusa qualquer outra conta ou canal desconectado. Só a chave precisa ser cadastrada.
- **Agendamento.** Cada post é agendado para daqui a 5 minutos pelo Buffer (`customScheduled`). Depois de enviado, o estado no registro vai de `agendado` para `enviado` (confirmado quando sai da fila).
- **Fila.** Antes de cada envio, o fluxo conta a fila do canal: com 10 posts agendados, espera vagar e não estoura o limite. Se o Buffer recusar, tenta de novo até 3 vezes e depois marca como falhou.
- **Trava contra duplicação, sem opção de forçar.** Não agenda se o mesmo post (mesma primeira linha da legenda) já estiver na fila ou tiver sido enviado nas últimas 6 horas, nem se o registro já tiver um post do mesmo tipo no mesmo dia. Se a fila não puder ser consultada, não agenda. A validade do conteúdo montado continua sendo de 36 horas.
- **Ensaio sem publicar.** `testar_instagram.yml` monta, hospeda e confere as URLs e, com a chave cadastrada, confere o canal e cria 3 rascunhos no Buffer (não publicam), um por tipo.
- **Limites conhecidos.** O fluxo do Buffer só foi testado com a API simulada; a primeira execução com a chave real é o teste de verdade, e por isso o ensaio de rascunhos vem antes. Posts do Buffer ficam no nome do canal; stories automáticos dependem de a conta estar ligada à Página.
