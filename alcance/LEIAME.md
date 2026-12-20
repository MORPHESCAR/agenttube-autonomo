# Diretor de Alcance

Cuida do que acontece depois da publicação. Não mexe em código, prompts nem títulos (isso é com o Diretor do Canal).

## O que faz
1. Playlists por série: "Salvação e seguir a Cristo" (envios das 10h), "Fé e emoções" (envios das 22h) e "Mensagens curtas" (Shorts). Cria as que faltam e coloca cada envio na sua.
2. Descrição: o vídeo completo ganha no topo "Versão curta: link", e o Short ganha "Mensagem completa: link" se ainda não tiver.
3. Comentário do canal em cada envio dos últimos 14 dias, convidando a se inscrever e levando ao par (vídeo e Short). Precisa da permissão de comentar (veja abaixo).

Só organiza envios a partir de 14/12/2026, quando começou o esquema das 10h e 22h.

## Quando roda
- Depois de cada "Publicar Video Diario" concluído com sucesso.
- Duas vezes por dia como reforço (11h30 e 23h30 de Brasília).
- Quando alguém sobe uma versão nova do `diretor_alcance.py`.
- Manualmente: Actions, "Diretor de Alcance", Run workflow. A opção **ensaio** só mostra o que faria, sem alterar nada.

## Limites de segurança
Cada ação custa cerca de 50 unidades da cota diária do YouTube, e os envios de vídeo são o que mais gasta. Por isso: no máximo 8 ações por execução e 40 por 24 horas. Se a cota acabar, ele para sozinho. Ele roda num grupo próprio, então nunca atrasa nem cancela uma publicação.

## Registro
`alcance/registro.json` guarda cada ação (quando, o quê, em qual vídeo, resultado). `alcance/estado.json` guarda se os comentários estão bloqueados por falta de permissão.

## Ligar os comentários
O YouTube só deixa comentar com a permissão `youtube.force-ssl`. O token atual provavelmente não a tem; nesse caso o diretor registra o motivo e segue sem comentar. Para ativar: rodar de novo `autorizar_youtube.py` (que agora pede essa permissão) e atualizar o secret `TOKEN_NOVO_JSON` com o `token_novo.json` gerado. O diretor percebe a mudança de permissões sozinho e passa a comentar.

O YouTube não permite fixar comentário por API: o comentário sai automático, e fixar é um toque no YouTube Studio.
