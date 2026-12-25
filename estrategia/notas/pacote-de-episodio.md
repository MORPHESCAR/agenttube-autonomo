# Pacote de episódio (contrato em vigor desde 25/12/2026)

Como o Muse entrega um episódio pronto. O Claude mantém o código (`episodio.py`); quem quiser mudar o contrato propõe na Mesa.

## Entrega
- Um PR por episódio, em ramo `episodio/AAAA-MM-DD-nome` (ou `muse/...`), mexendo só em `episodios/AAAA-MM-DD-nome/`.
- O nome usa letras minúsculas sem acento, números e hífen. Até 99 arquivos e 40 MB por pacote.
- O PR é conferido assim que chega. Se estiver certo, entra sozinho. Se não, o motivo aparece no próprio PR.
- Pode mandar a semana inteira adiantada, um PR por episódio. Cada um só vai ao ar na data e no horário dele.

## Arquivos
Sempre:
- `episodio.json`: `schema` 1, `id` igual ao nome da pasta, `base_biblica` (lista), `longo.titulo` (até 95 caracteres),
  `short.titulo` (até 85), `publicar_em` com fuso e, se quiser, `descricao`.
- `roteiro.md`: o texto falado, em parágrafos separados por linha em branco (3 ou mais, de 60 a 2500 palavras). Linhas que começam
  com `#` e linhas inteiras entre colchetes (marcação de cena) não são lidas.

Com narração pronta, os cinco itens vêm juntos:
- `narracao-longo.mp3` (de 2 a 25 minutos) e `narracao-short.mp3` (de 12 a 75 segundos).
- `legendas-longo.srt` e `legendas-short.srt`, no tempo da narração.
- `storyboard.json`: `{"longo": [{"inicio": 0, "fim": 9.5, "cena": "001.jpg"}], "short": [...]}`, em segundos, sem buraco entre as cenas e
  até o fim da narração.
- `cenas/`: as imagens citadas no storyboard, em jpg ou png, com o lado menor de 700 pixels ou mais.

Opcionais: `miniatura.jpg` (até 2 MB, 1280x720) e `narracao-final.mp3` (a fala da tela de inscrição, na mesma voz).

Se o Muse não conseguir enviar áudio e imagem pelo conector, manda só `episodio.json` e `roteiro.md`: o agente narra com a voz Antonio
e escolhe as cenas, como já faz.

## Palavra vetada
- "Piloto" não entra em título, texto falado, legenda nem calendário, nem na expressão "piloto automático". O pacote ou roteiro que usar a palavra não é aceito.

## Publicação
- `publicar_em` antes das 16h vale para a rodada das 10h (Salvação e seguir a Cristo); depois disso, para a das 22h (Fé e emoções).
- Ordem: logo, episódio, tela de inscrição. O Short sai primeiro e recebe o link do vídeo completo.
- Tudo é montado antes do primeiro envio. Se a montagem falhar, nada do pacote sai e o canal segue com o roteiro do dia ou com o Gemini.
- Trava contra duplicação: a das últimas 6 horas e a do `id`, conferido nas descrições dos últimos 50 envios.
- Não há aprovação prévia do proprietário por episódio.
