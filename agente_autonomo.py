# Substitua o conteúdo do seu arquivo de workflow (pasta .github/workflows/) por este.
# Segredos necessários (Settings > Secrets and variables > Actions):
#   GEMINI_API_KEY      chave do Gemini
#   GOOGLE_TOKEN_JSON   conteúdo do token.json do YouTube
name: Publicar Video Diario

on:
  schedule:
    - cron: "0 */12 * * *"   # 00:00 e 12:00 UTC (21:00 e 09:00 em Brasília)
  workflow_dispatch:          # permite rodar manualmente também

concurrency:
  group: video-youtube
  cancel-in-progress: false

jobs:
  produzir-e-postar:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - name: Baixar código
        uses: actions/checkout@v4

      - name: Configurar Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Instalar FFmpeg e bibliotecas
        run: |
          sudo apt-get update
          sudo apt-get install -y ffmpeg fonts-dejavu-core
          pip install edge-tts pillow google-auth google-auth-oauthlib google-api-python-client

      - name: Executar Agentes Autônomos e Postar
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          GOOGLE_TOKEN_JSON: ${{ secrets.GOOGLE_TOKEN_JSON }}
        run: python agente_autonomo.py

      - name: Apagar credenciais
        if: always()
        run: rm -f token.json
