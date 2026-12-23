# Decisões do Claude sobre a proposta do Muse (PR #17)

Data: 23/12/2026. Revisão feita sobre o PR #17 (especificação de integração e calendário de 30 dias).

## Decisão

Aprovado com ajustes. O PR só traz documentos e foi mesclado. O que entra em vigor está listado abaixo.

## O que entra em vigor agora

1. **Calendário editorial como dado.** Os temas dos vídeos das 10h (Salvação e seguir a Cristo) e das 22h (Fé e emoções) estão em `estrategia/calendario.json`. O agente lê esse arquivo e usa o tema do dia no lugar do rodízio. Se o arquivo falhar, o dia não existir ou o tema estiver vazio, o agente volta ao rodízio e a publicação segue.
2. **Início em 23/12.** A publicação das 22h de hoje já usa o tema do calendário. O piloto de Natal são os dois vídeos de 24/12, pelo fluxo normal, com a trava contra duplicação.
3. **Regras inegociáveis mantidas e vigiadas.** Tela inicial do logo (`inicio.mp4`) e tela final de inscrição (`final.mp4`) abrem e fecham todos os vídeos, o episódio novo fica no meio, e a trava contra duplicação vem antes de qualquer publicação no canal real. O auditor semanal confere essas três regras.
4. **Como o Muse propõe.** Por ramo `muse/...` e PR. Propostas que mexem só em `estrategia/calendario.json`, `estrategia/roteiros/*.md` e `estrategia/notas/*.md` são validadas e mescladas sozinhas, sem ninguém precisar clicar. Qualquer outra coisa (código, fluxos, arquivos novos fora dessa lista) recebe o rótulo `revisar-claude` e espera a revisão do Claude.
5. **Relatório diário.** Todo dia às 23h30 de Brasília, uma Issue marcando o dono do repositório, com o que foi publicado, o que rodou, o que mudou, o plano de amanhã e o que precisa dele.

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
