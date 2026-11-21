# Salve este arquivo em .github/workflows/video_12h.yml no seu repositório.
# Segredos necessários (Settings > Secrets and variables > Actions):
#   GEMINI_API_KEY       chave da API do Gemini
#   TOKEN_JSON           conteúdo do seu token.json (gerado uma vez no seu computador)
#   CLIENT_SECRETS_JSON  conteúdo do seu client_secrets.json
name: Video YouTube a cada 12h

on:
  schedule:
    - cron: "0 */12 * * *"   # 00:00 e 12:00 UTC (21:00 e 09:00 em Brasília)
  workflow_dispatch:          # permite rodar manualmente também

concurrency:
  group: video-youtube
  cancel-in-progress: false

jobs:
  gerar:
    runs-on: ubuntu-latest
    timeout-minutes: 240
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: pip

      - name: Instalar ffmpeg e fontes
        run: sudo apt-get update && sudo apt-get install -y ffmpeg fonts-dejavu-core

      - name: Instalar dependências
        run: pip install -r requirements.txt

      - name: Gravar credenciais
        env:
          TOKEN_JSON: ${{ secrets.TOKEN_JSON }}
          CLIENT_SECRETS_JSON: ${{ secrets.CLIENT_SECRETS_JSON }}
        run: |
          printf '%s' "$TOKEN_JSON" > token.json
          printf '%s' "$CLIENT_SECRETS_JSON" > client_secrets.json

      - name: Gerar e publicar vídeo
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          CANAL_NOME: "Mentes Inspiradoras"
          MAX_CLIPES_VEO: "6"
          MAX_CLIPES_OMNI: "2"
        run: python gerar_video_youtube.py

      - name: Apagar credenciais
        if: always()
        run: rm -f token.json client_secrets.json
