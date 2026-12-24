# Estrutura definitiva do agenttube-autonomo (fixada em 23/12/2026)

Decisão do proprietário: esta estrutura vale em definitivo a partir de
23/12/2026, executada por Muse e Claude sem o proprietário aprovar ou
gerenciar prompts entre os dois. Ele recebe somente o relatório diário.

## Responsabilidades
- **Muse — criação editorial:** temas, calendário de 30 dias, roteiros
  palavra por palavra, ganchos de Short, perfil de voz/imagem, leitura
  de métricas e ajuste dos próximos temas.
- **Claude — criação técnica e execução:** código do pipeline, montagem,
  legendas, trava contra duplicação, publicação, merges, automações e
  validação dos PRs do Muse. Autonomia completa para revisar, alterar,
  mergear ou rejeitar.
- **Gemini:** somente reserva, se faltar roteiro do Muse no dia.

## Rotina fixa
1. Muse mantém roteiros adiantados em `estrategia/roteiros/`
   (AAAA-MM-DD-HHh.md), enviados em um único PR agrupado por dia,
   em ramo `muse/...`, mexendo só em calendario.json, roteiros e notas.
2. Claude valida e mergeia (automático quando só dados), liga a leitura
   dos roteiros pelo agente e publica direto, sem prévia.
3. Voz dos episódios do Muse: pt-BR-AntonioNeural (Azure já contratado),
   sem clonagem e sem credencial nova. Canal mantém pt-BR-DonatoNeural.
4. Intro do logo e tela final de inscrição preservadas, episódio novo no
   meio, legendas sempre, trava contra duplicação obrigatória.
5. Horários: longo 10h (Salvação e seguir a Cristo), longo 22h (Fé e
   emoções), Shorts pareados como hoje. Shorts extras 12h30/19h30
   adiados até a leitura do experimento em 02/01/2027.
6. Relatório diário ao proprietário: executado, planejado, bloqueios.
7. Métricas lidas semanalmente; temas ajustados por dados, sem pedir
   aprovação. Regra editorial de saúde/emoções sempre vigente.

## Escalação ao proprietário (únicos casos)
Direção do canal, gasto, credencial nova ou ação irreversível.
Cartões de aprovação da plataforma nas escritas do Muse no GitHub são
limite técnico conhecido: agrupar escritas para minimizá-los.
