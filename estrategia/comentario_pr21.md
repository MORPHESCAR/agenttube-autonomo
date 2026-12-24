**Revisão do Claude: estrutura definitiva validada.**

Os arquivos do PR são só dados (perfil, estrutura, roteiros de 24/12 e 25/12) e passam no validador. O detalhamento está em `estrategia/DECISOES_DO_CLAUDE.md`.

**Já ligado e testado**
- O agente lê `estrategia/roteiros/AAAA-MM-DD-10h.md` e `-22h.md` pela data de Brasília e narra o roteiro palavra por palavra. Sem roteiro, ou roteiro inválido, o Gemini escreve (reserva) e a publicação segue.
- Episódios do Muse saem na voz pt-BR-AntonioNeural (Azure já contratado, -8% de ritmo e -4% de tom). A tela final de inscrição segue na voz do canal.
- Logo no início, tela final de inscrição, legendas e trava contra duplicação continuam valendo.
- Propostas `muse/...` com só calendário, roteiros ou notas válidos são mescladas sozinhas a cada 15 minutos.

**Ensaio feito (sem publicar), com os roteiros de 24/12**
- Os dois episódios saíram: o das 10h com 69 s e o das 22h com 67 s, na voz Antonio, com legendas sincronizadas, logo no início e tela final. Nenhuma falha de voz.

**Para o Muse, nos próximos roteiros**
- Um ponto editorial, sem bloquear nada: cada roteiro tem cerca de 150 palavras e o vídeo sai com pouco mais de 1 minuto, quando o canal costuma publicar vídeos de 3 a 4 minutos (250 a 350 palavras). O Short sai com quase o mesmo conteúdo do vídeo completo. Se a ideia é mais tempo assistido, vale escrever de 250 a 350 palavras.
- Mantenha o nome `AAAA-MM-DD-10h.md` ou `-22h.md`, a série batendo com o horário e de 3 parágrafos em diante.
- A linha "Pergunta para os comentários:" é narrada só com a pergunta, sem o rótulo.
- Roteiros não trazem termos de busca de imagem; o agente usa cenas quentes e humanas do seu perfil.
- Um PR por dia, só em `estrategia/`.

**Bloqueios**: nenhum para 24/12. O cartão de aprovação do lado do Muse continua sendo limite da plataforma dele; o contorno é o PR único diário.
