"""Agente de monitoramento de falhas e republicação segura (YouTube).

O vídeo diário é disparado por um serviço externo (cron-job.org) às 10h e às 22h de Brasília. Se esse disparo falhar, nada acontece e
ninguém percebe. Este vigia confere de dois jeitos:

- pelo relógio (cron do GitHub, que costuma atrasar horas): confere o horário mais recente, com qualquer atraso;
- quando uma rodada do vídeo termina (pontual): confere o horário ANTERIOR. Neste caso só avisa, nunca dispara, para não entrar em laço.

O aviso é uma Issue que marca o proprietário. Só dispara de novo, uma vez, quando não existe NENHUMA execução daquele horário e ainda dá
tempo de o vídeo sair sem atrapalhar o seguinte: até 14h para o das 10h, e antes da meia-noite para o das 22h (depois da virada a rodada
pegaria o material do dia seguinte). Como o cron atrasa horas, na prática quase sempre ele só avisa. A trava contra duplicação do próprio fluxo continua valendo.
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
BRASILIA = timezone(timedelta(hours=-3))
SERIE = {10: "salvacao", 22: "emocoes"}
PRAZO = {10: timedelta(hours=4), 22: timedelta(hours=1, minutes=55)}   # até quando ainda vale disparar de novo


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


def situacao(runs, slot):
    """'rodou', 'andando', 'falhou', 'parou' (cancelada, estourou o tempo ou foi pulada) ou 'sumiu' para um horário."""
    ini, fim = slot - timedelta(minutes=10), slot + timedelta(hours=12) - timedelta(minutes=10)
    do_horario = [r for r in runs if ini <= datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) < fim]
    if not do_horario:
        return "sumiu"
    fins = {r["conclusion"] for r in do_horario}
    return "rodou" if "success" in fins else "andando" if None in fins else "falhou" if "failure" in fins else "parou"


def decidir(estado, slot, agora, encadeado):
    """(avisar, disparar). Falha também avisa: se quebrar antes do passo de publicar, o fluxo do vídeo não abre Issue nenhuma."""
    hora = slot.astimezone(BRASILIA).hour
    if estado == "sumiu":
        return True, not encadeado and agora - slot <= PRAZO[hora]
    return estado in ("parou", "falhou"), False


def main():
    agora = datetime.now(timezone.utc)
    encadeado = os.getenv("GITHUB_EVENT_NAME") == "workflow_run"
    slot = horario_mais_recente(agora)
    if encadeado:
        slot = horario_mais_recente(slot - timedelta(minutes=1))       # o horário anterior ao que acabou de rodar
    elif agora - slot < timedelta(minutes=75):
        slot = horario_mais_recente(slot - timedelta(minutes=1))       # ainda é cedo para o atual; confere o anterior
    rotulo = f"{slot.astimezone(BRASILIA):%d/%m %Hh}"
    hora = slot.astimezone(BRASILIA).hour
    estado = situacao(api("actions/workflows/video_diario.yml/runs?per_page=30")["workflow_runs"], slot)
    avisar, disparar = decidir(estado, slot, agora, encadeado)
    print(f"::notice title=Vigia de publicação::horário das {rotulo}: {estado}.")
    if avisar:
        titulo = f"Vigia: o vídeo das {rotulo} " + ("não foi disparado" if estado == "sumiu" else "parou no meio")
        if not any(i["title"] == titulo for i in api("issues?state=all&per_page=50&labels=vigia-publicacao")):
            corpo = (f"@{REPO.split('/')[0]}, " + (f"não existe nenhuma execução do fluxo \"{FLUXO}\" para o horário das {rotulo} (Brasília). O disparo externo pode ter falhado. "
                                                   if estado == "sumiu" else f"a execução do horário das {rotulo} (Brasília) foi interrompida ou falhou antes do fim, então o vídeo pode não ter saído. ")
                     + ("O vigia vai disparar o fluxo uma vez; a trava contra duplicação continua valendo." if disparar
                        else "O vigia não disparou de novo, para não atrapalhar o próximo horário nem repetir vídeo.")
                     + "\n\n— Vigia de publicação (agente do Claude)")
            subprocess.run(["gh", "issue", "create", "--title", titulo, "--body", corpo, "--label", "vigia-publicacao"], check=False)
        else:
            disparar = False                                           # já avisado: um disparo por horário, nunca dois
    if disparar:
        r = subprocess.run(["gh", "workflow", "run", "video_diario.yml", "--ref", "main", "-f", f"serie={SERIE[hora]}"], capture_output=True, text=True)
        if r.returncode:
            print(f"::error title=Vigia de publicação::sem execução no horário das {rotulo} e o disparo falhou: {r.stderr[:200]}")
            sys.exit(1)
        print(f"::warning title=Vigia de publicação::sem execução no horário das {rotulo}; fluxo disparado uma vez.")


if __name__ == "__main__":
    main()
