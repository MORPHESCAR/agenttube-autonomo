"""Gera um novo token do YouTube com permissão de gerenciar o canal e ler o Analytics.

Rode no SEU computador (não no GitHub). Precisa do arquivo client_secrets.json ao lado deste script.
Abre o navegador, você entra na conta do canal e aceita. O resultado fica em token_novo.json,
que você copia para o secret TOKEN_JSON do GitHub. Nunca cole esse conteúdo em chat nem em e-mail.
Instalação: pip install google-auth-oauthlib
"""
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

ESCOPOS = [
    "https://www.googleapis.com/auth/youtube",                 # enviar vídeos, playlists, editar
    "https://www.googleapis.com/auth/youtube.force-ssl",       # comentar (usado pelo Diretor de Alcance)
    "https://www.googleapis.com/auth/yt-analytics.readonly",   # ler retenção e desempenho
]

segredos = Path(sys.argv[1] if len(sys.argv) > 1 else "client_secrets.json")
if not segredos.exists():
    sys.exit(f"Não achei {segredos}. Coloque o client_secrets.json na mesma pasta deste script.")

fluxo = InstalledAppFlow.from_client_secrets_file(str(segredos), ESCOPOS)
cred = fluxo.run_local_server(port=0, access_type="offline", prompt="consent")
if not cred.refresh_token:
    sys.exit("O Google não devolveu o refresh_token. Rode de novo e aceite todas as permissões.")
Path("token_novo.json").write_text(cred.to_json(), encoding="utf-8")
print("Pronto: token_novo.json criado. Copie TODO o conteúdo dele para o secret TOKEN_JSON no GitHub.")
