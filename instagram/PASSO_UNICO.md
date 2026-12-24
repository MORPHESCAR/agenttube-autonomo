# Passo único para o Instagram começar a publicar

Tudo já está montado: o fluxo "Instagram" monta o carrossel (10h), o Reel (22h) e o story diário, guarda o conteúdo e publica
sozinho assim que existir o segredo `IG_ACCESS_TOKEN` no GitHub. Falta só gerar esse token na conta do projeto e cadastrá-lo.
Nunca cole o token no chat: ele vai direto do site da Meta para o campo do GitHub.

## 1. Gerar o token (na Conta Meta do projeto, a do e-mail mentesinspiradoras7@gmail.com)

1. Abra https://developers.facebook.com/apps e entre com a Conta Meta do projeto.
2. Clique no app "Mentes Inspiradoras Publicador".
3. No menu da esquerda, abra "Casos de uso" e clique em "Personalizar" no caso "Gerenciar mensagens e conteúdo no Instagram".
4. Escolha "Configuração da API com login do Instagram" (se só aparecer "login unificado", use a opção do Instagram, sem Página do Facebook).
5. Na seção de tokens de acesso, clique em "Adicionar conta", entre no Instagram @mentesinspiradoras72026 e aceite as permissões.
6. Ao lado da conta, clique em "Gerar token" e depois em "Copiar". É um token de longa duração (60 dias).

Se a Meta pedir "Confirmação de conta necessária" na conta de desenvolvedor (foi o que travou em 11/12), é preciso concluir essa confirmação antes. Os nomes dos botões podem variar um pouco, mas a sequência é essa.

## 2. Cadastrar no GitHub

1. Abra https://github.com/MORPHESCAR/agenttube-autonomo/settings/secrets/actions/new
2. Em "Name", escreva exatamente: IG_ACCESS_TOKEN
3. Em "Secret", cole o token copiado e clique em "Add secret".

Pronto. A cada 3 horas o fluxo confere e publica o que estiver montado (até 36 horas depois de montado), sempre com a trava contra duplicação.

## 3. Renovação

O token dura 60 dias. O relatório diário avisa a partir do dia 50. Para renovar, repita o passo 1 e substitua o valor do mesmo segredo (passo 2, clicando no lápis do IG_ACCESS_TOKEN).
