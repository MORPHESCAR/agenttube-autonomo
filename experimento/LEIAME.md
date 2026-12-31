# Experimento de uma semana (21/12 a 27/12/2026)

Objetivo: ver se o pacote de mudanças aumenta visualizações e inscritos, comparando a semana anterior com a semana seguinte.

## O que muda
- Imagens de transição naturais e humanizadas (20/12).
- Rodízio de temas sem repetição, com reforço dos que mais renderam (a partir de 21/12).
- Ajustes de alcance: comentário fixado ligando Short e vídeo completo, mais Shorts por dia, playlists por série (entram conforme forem aprovados e ficam anotados aqui).

As mudanças entram juntas, então a medição avalia o pacote, não cada uma sozinha.

## Janelas de comparação
- Antes: envios publicados de 13/12 a 19/12.
- Transição: 20/12 (fica de fora).
- Depois: envios publicados de 21/12 a 27/12.

Cada envio é medido só nos 4 primeiros dias (visualizações, retenção, inscritos ganhos), para comparar vídeos de idades diferentes em condições iguais. Entram só envios com pelo menos 6 dias de vida.

## Como medir
No GitHub: Actions, "Medir experimento (antes e depois)", Run workflow, branch main. O resultado aparece no log e fica salvo em `experimento/medicao_AAAA-MM-DD.json`.
- Rodar hoje (20/12): guarda o número de inscritos de partida.
- Leitura parcial: 28/12.
- Leitura completa: 02/01/2027, quando o último vídeo da semana de teste completa 6 dias.

## Cuidados para a comparação valer
- O "Diretor do Canal" continua podendo reescrever prompts 3 vezes por semana. O histórico dele (`diretor_historico.json`) mostra as datas das mudanças; olhe lá antes de concluir qualquer coisa.
- Poucos envios por grupo dão resultado instável: um único vídeo muito bom ou muito ruim mexe na média. Compare também a mediana.
- Feriados e fim de ano mudam o comportamento do público.

## Ajustes feitos durante o experimento

- 20/12: o Diretor do Canal ficou em pausa (só a análise agendada) de 21/12 até 02/01/2027 e volta sozinho em 03/01/2027. O socorro de falhas de publicação continua ligado.
- 20/12: a narração passou a ler citações bíblicas por extenso ("Lucas, capítulo 18, versículos 9 ao 14", em vez de "Lucas 18 horas e 9 minutos"). Vale para todos os vídeos do período "depois", então não separa efeito de imagem e de tema, mas corrige um erro de áudio que existia desde o primeiro vídeo.
- 20/12: o vídeo completo (não o Short) passou a abrir com a passagem dita por extenso ("A palavra de hoje está em Lucas, capítulo 18, versículos 9 ao 14."), porque a voz só citava a referência quando a IA a escrevia no texto. Vale para os vídeos de 20/12 à noite em diante.
- 20/12 (tarde): os prompts da mensagem passaram a exigir que a passagem bíblica seja citada na própria fala, com o contexto, e que cada mensagem traga uma parábola ou caso imaginado (dito como imaginação, nunca como fato real) ligado ao tema. Isso muda o conteúdo dos vídeos do período "depois" e é o fator mais forte a considerar na leitura de 02/01, junto com as imagens e o rodízio de temas.
- 20/12: a medição passou a rodar sozinha em 20/12 (19h, ponto de partida), 28/12 (09h, parcial) e 02/01 (09h, completa). Também pode ser disparada à mão em Actions. Os resultados ficam em `experimento/medicao_AAAA-MM-DD.json`.
- 20/12: as leituras agendadas (20/12, 28/12 e 02/01) abrem uma Issue no repositório marcando o dono, com o resumo dos números. O GitHub manda isso por e-mail sozinho, sem depender de aprovação. Se a medição falhar, a Issue avisa. Os números ficam públicos, como os arquivos de medição.
- 31/12: os Shorts de 21/12 (22h) em diante quase não foram exibidos. O YouTube confirmou uma falha geral nos Shorts em 21/12. A comparação de 02/01 deve separar vídeos longos de Shorts e não usar os Shorts desse período para julgar o pacote.
