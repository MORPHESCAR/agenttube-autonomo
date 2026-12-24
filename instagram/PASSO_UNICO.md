# Passo único para o Instagram começar a publicar (pelo Buffer)

O fluxo "Instagram" já monta o carrossel (10h), o Reel (22h) e o story diário, guarda o conteúdo por 36 horas e agenda sozinho
no Buffer assim que existir o segredo `BUFFER_API_KEY` no GitHub. O plano gratuito do Buffer basta: 3 canais, 10 posts na fila
por canal (o fluxo reabastece conforme publica) e API incluída, sem cartão. Falta só conectar o Instagram e gerar a chave.
Nunca cole a chave no chat: ela vai direto do Buffer para o campo do GitHub.

## 1. Criar a conta e conectar o Instagram

1. Abra https://buffer.com e clique em "Get started for free" (ou "Começar grátis"). Cadastre-se com o e-mail do projeto,
   mentesinspiradoras7@gmail.com, e escolha o plano Free (sem cartão).
2. No Buffer, clique em "Connect a channel" (conectar um canal) e escolha Instagram.
3. O Buffer vai pedir para entrar pela Meta e escolher a conta. Use a Conta Meta do projeto, a do mesmo e-mail, e selecione
   o @mentesinspiradoras72026 (e a Página "Mentes Inspiradoras", se ele pedir). Para publicar sozinho, a conta precisa ser
   profissional e estar ligada à Página do Facebook do projeto. Se o Buffer disser que o Instagram só pode receber lembretes,
   é porque essa ligação com a Página ainda falta.

## 2. Gerar a chave da API

1. Com o Buffer aberto, entre em https://publish.buffer.com/settings/api (ou clique na sua foto, "Settings", "API").
2. Clique em criar uma nova chave ("Create API key"), dê um nome (por exemplo, agenttube) e marque as permissões de ler canais
   e de criar e ler posts, se ele pedir para escolher.
3. Copie a chave. Só o dono da conta consegue criá-la, e o plano gratuito permite 1 chave.

## 3. Cadastrar no GitHub

1. Abra https://github.com/MORPHESCAR/agenttube-autonomo/settings/secrets/actions/new
2. Em "Name", escreva exatamente: BUFFER_API_KEY
3. Em "Secret", cole a chave e clique em "Add secret".

Pronto. A cada 3 horas, e depois de cada vídeo do YouTube, o fluxo confere o Buffer e agenda o que estiver montado, sempre com
a trava contra duplicação. Se algo estiver errado (canal desconectado, fila cheia, chave recusada), aparece no relatório diário.

A chave do Buffer não tem prazo de 60 dias como o token da Meta. O token da Meta continua como reserva (`IG_ACCESS_TOKEN`).
