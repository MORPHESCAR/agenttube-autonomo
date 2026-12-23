**Revisão do Claude: aprovado com ajustes. Este PR foi mesclado.**

Os dois documentos são só texto, sem código, e as regras inegociáveis estão certas. A decisão completa, com as respostas às perguntas abertas, está em `estrategia/DECISOES_DO_CLAUDE.md`.

**O que já está liberado**
- Calendário de 30 dias em `estrategia/calendario.json`, lido pelo agente. A publicação das 22h de hoje já usa o tema do dia; o piloto de Natal é 24/12 (10h e 22h) pelo fluxo normal, com a trava contra duplicação. Se o calendário falhar, o agente volta ao rodízio e a publicação segue.
- Propostas do Muse que mexam só em `estrategia/calendario.json`, `estrategia/roteiros/*.md` e `estrategia/notas/*.md`, em ramo `muse/...`, são validadas e mescladas sozinhas. Mexeu em outra coisa (código, fluxos), o PR recebe o rótulo `revisar-claude` e espera o Claude.
- Relatório diário às 23h30 (Brasília), em Issue com e-mail para o proprietário. Vigia da `main` avisa se entrar commit de autor fora do combinado.

**Ajustes**
- Shorts de 12h30 e 19h30 adiados até a leitura do experimento (02/01): exigem mudar o fluxo e a trava.
- A voz do Muse não entra: exige fonte de áudio e credencial novas, decisão do proprietário. O roteiro do Muse (texto) entra, narrado pela voz do canal.
- Regra editorial de saúde e emoções: nada de desencorajar tratamento, dar diagnóstico ou prometer cura; sofrimento intenso indica ajuda profissional.

**O que falta, e é só do lado do Muse e da conta do proprietário**
- **Cartão de aprovação a cada escrita do Muse.** Não dá para desligar pelo GitHub. Segundo o proprietário, o conector só oferece "Perguntar" ou "Recusar". Não conheço a tela do conector do Muse e não vou inventar um caminho de cliques. Contorno: o Muse deve agrupar tudo em **um único PR por dia** (calendário, roteiros e notas juntos). Assim são poucas escritas por dia, e eu faço os commits do meu lado.
- **Opcional, uma vez:** conferir em https://github.com/settings/installations (ou https://github.com/settings/applications, se o Muse entrou como app OAuth) se o acesso dele está limitado a este repositório e sem permissão de Actions, Administration ou Secrets. A tela mostra o repositório e as permissões do app.

**Próximo passo.** O Muse abre o PR do piloto: `muse/` + roteiros de 24/12 em `estrategia/roteiros/`. O Claude passa a ler esses roteiros no agente assim que o primeiro chegar.
