"""Agente de monitoramento de falhas e republicação segura (YouTube).

O vídeo diário é disparado por um serviço externo (cron-job.org) às 10h e às 22h de Brasília. Se esse disparo falhar, nada acontece e
ninguém percebe. Este vigia confere, mais de 75 minutos depois de cada horário, se o fluxo "Publicar Video Diario" começou. Se
não começou, abre uma Issue (uma por horário) e dispara o fluxo uma vez. A trava contra duplicação do próprio fluxo continua valendo:
ela impede qualquer envio repetido, e o vigia só dispara quando não existe NENHUMA execução na janela.
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.getenv("GITHUB_REPOSITORY", "MORPHESCAR/agenttube-autonomo")
TOKEN = os.getenv("GITHUB_TOKEN", os.getenv("GH_TOKEN", ""))
FLUXO = "Publicar Video Diario"
HORAS_UTC = (13, 1)      # 10h e 22h de Brasília


def api(caminho):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{caminho}",
                                 headers={"Accept": "application/vnd.github+json",
                                          **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
    return json.load(urllib.request.urlopen(req, timeout=30))


def horario_mais_recente(agora):
    candidatos = []
    for dia in (0, 1):
        base = (agora - timedelta(days=dia)).replace(minute=0, second=0, microsecond=0)
        for h in HORAS_UTC:
            c = base.replace(hour=h)
            if c <= agora:
                candidatos.append(c)
    return max(candidatos)


def main():
    agora = datetime.now(timezone.utc)
    slot = horario_mais_recente(agora)
    atraso = agora - slot
    brasilia = slot.astimezone(timezone(timedelta(hours=-3)))
    rotulo = f"{brasilia:%d/%m %Hh}"
    if not (timedelta(minutes=75) <= atraso <= timedelta(hours=8)):
        print(f"::notice title=Vigia de publicação::fora da janela de conferência do horário das {rotulo} (atraso {atraso}).")
        return
    runs = api("actions/runs?per_page=50")["workflow_runs"]
    do_fluxo = [r for r in runs if r["name"] == FLUXO
                and datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= slot - timedelta(minutes=10)]
    if do_fluxo:
        estados = ", ".join(f"{r['status']}/{r['conclusion']}" for r in do_fluxo[:3])
        print(f"::notice title=Vigia de publicação::o fluxo do vídeo das {rotulo} rodou ({estados}).")
        return
    titulo = f"Vigia: o vídeo das {rotulo} não foi disparado"
    existentes = api("issues?state=all&per_page=30&labels=vigia-publicacao")
    if not any(i["title"] == titulo for i in existentes):
        corpo = (f"Passaram {int(atraso.total_seconds() // 60)} minutos do horário das {rotulo} (Brasília) e não existe nenhuma execução do fluxo "
                 f"\"{FLUXO}\". O disparo externo pode ter falhado. O vigia dispara o fluxo uma vez; a trava contra duplicação do "
                 f"fluxo continua valendo.\n\n— Vigia de publicação (agente do Claude)")
        subprocess.run(["gh", "issue", "create", "--title", titulo, "--body", corpo, "--label", "vigia-publicacao"], check=False)
    r = subprocess.run(["gh", "workflow", "run", "video_diario.yml"], capture_output=True, text=True)
    if r.returncode == 0:
        print(f"::warning title=Vigia de publicação::sem execução no horário das {rotulo}; fluxo disparado uma vez.")
    else:
        print(f"::error title=Vigia de publicação::sem execução no horário das {rotulo} e o disparo falhou: {r.stderr[:200]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
