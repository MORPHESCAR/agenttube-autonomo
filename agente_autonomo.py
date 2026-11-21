from pathlib import Path
import shutil, zipfile, textwrap, re, os

work = Path("/mnt/data/mentes_inspiradoras_4")
work.mkdir(exist_ok=True)

src_path = Path("/mnt/data/Texto colado.txt")
base_code = src_path.read_text(encoding="utf-8")

# Improve prompt quality and make key settings configurable without changing the core pipeline.
base_code = base_code.replace(
    'MODELO_VEO = "veo-2.0-generate-001"',
    'MODELO_VEO = os.getenv("MODELO_VEO", "veo-2.0-generate-001")'
)
base_code = base_code.replace(
    'MODELO_IMAGEN = "imagen-3.0-generate-002"',
    'MODELO_IMAGEN = os.getenv("MODELO_IMAGEN", "imagen-3.0-generate-002")'
)
base_code = base_code.replace(
    'MODELO_GEMINI_IMG = "gemini-3.1-flash-image-preview"',
    'MODELO_GEMINI_IMG = os.getenv("MODELO_GEMINI_IMG", "gemini-3.1-flash-image-preview")'
)
base_code = base_code.replace(
    'MAX_CENAS_VEO = 10',
    'MAX_CENAS_VEO = int(os.getenv("MAX_CENAS_VEO", "10"))'
)
base_code = base_code.replace(
    '"Escreva um roteiro narrado de aproximadamente 270 a 320 palavras (cerca de 2 minutos), "\n'
    '            "com gancho emocional forte nos primeiros 5 segundos, reflexão bíblica contextualizada, "\n'
    '            "aplicação psicológica prática e encerramento sereno."',
    '"Escreva um roteiro narrado de 270 a 320 palavras, com uma ideia central clara e progressão narrativa. "\n'
    '            "Abra com uma situação humana específica e um gancho forte nos primeiros 5 segundos; "\n'
    '            "evite saudações, clichês, frases genéricas e repetição da mesma ideia. "\n'
    '            "Desenvolva uma reflexão bíblica contextualizada sem inventar versículos ou atribuições; "\n'
    '            "apresente uma aplicação prática, concreta e responsável, sem prometer cura ou resultados. "\n'
    '            "Use linguagem oral natural, imagens mentais e transições suaves. Termine com uma conclusão "\n'
    '            "memorável e um convite discreto, sem pedidos insistentes de inscrição."'
)
base_code = base_code.replace(
    '"Divida o roteiro humanizado em EXATAMENTE 10 cenas curtas e sequenciais e gere os metadados e dados da capa.\\n"',
    '"Divida o roteiro humanizado em EXATAMENTE 10 cenas sequenciais e gere os metadados e dados da capa. "\n'
    '            "Cada cena deve ilustrar visualmente o trecho narrado correspondente; varie ambientes, escala, "\n'
    '            "composição, iluminação e movimento de câmera. Não repita a mesma paisagem genérica. "\n'
    '            "Crie continuidade estética entre as cenas (paleta, atmosfera e linguagem cinematográfica), "\n'
    '            "mas use enquadramentos diferentes. Evite texto dentro das imagens, logotipos, marcas d’água, "\n'
    '            "rostos deformados e cenas sem relação com a narração. Os prompts visuais devem descrever "\n'
    '            "sujeito, ambiente, ação, enquadramento, movimento de câmera, luz e atmosfera.\\n"'
)
base_code = base_code.replace(
    '"privacyStatus": "public",\n'
    '            "selfDeclaredMadeForKids": False',
    '"privacyStatus": os.getenv("YOUTUBE_PRIVACY_STATUS", "public"),\n'
    '            "selfDeclaredMadeForKids": False,\n'
    '            "containsSyntheticMedia": True'
)

(work / "studio_base.py").write_text(base_code, encoding="utf-8")

runner = r'''"""
Mentes Inspiradoras Studio 4.0
Agendador persistente: gera, valida e publica um vídeo a cada 12 horas.

Este módulo chama as funções de produção do studio_base.py (código original
melhorado nos prompts e na declaração de mídia sintética).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from datetime import datetime
from difflib import SequenceMatcher
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv
from filelock import FileLock, Timeout
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.triggers.interval import IntervalTrigger

load_dotenv()

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOCK_PATH = ROOT / "pipeline.lock"
DB_PATH = ROOT / "scheduler.sqlite"

LOG_FILE = LOG_DIR / "studio.log"
logger = logging.getLogger("mentes_inspiradoras")
logger.setLevel(logging.INFO)

formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
file_handler = RotatingFileHandler(
    LOG_FILE, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
)
file_handler.setFormatter(formatter)
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(formatter)
if not logger.handlers:
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

# Importar depois de carregar .env, pois o módulo base lê as configurações.
import studio_base as studio  # noqa: E402


INTERVAL_HOURS = int(os.getenv("INTERVAL_HOURS", "12"))
MAX_TENTATIVAS_ROTEIRO = int(os.getenv("MAX_TENTATIVAS_ROTEIRO", "2"))
MIN_DURACAO_SEGUNDOS = int(os.getenv("MIN_DURACAO_SEGUNDOS", "60"))
MAX_DURACAO_SEGUNDOS = int(os.getenv("MAX_DURACAO_SEGUNDOS", "240"))
YOUTUBE_PRIVACY_STATUS = os.getenv("YOUTUBE_PRIVACY_STATUS", "public").lower()

if INTERVAL_HOURS < 1:
    raise ValueError("INTERVAL_HOURS precisa ser pelo menos 1.")
if YOUTUBE_PRIVACY_STATUS not in {"public", "unlisted", "private"}:
    raise ValueError("YOUTUBE_PRIVACY_STATUS deve ser public, unlisted ou private.")


def validar_roteiro(dados: dict) -> None:
    """Impede que roteiros incompletos ou visualmente repetitivos cheguem à edição."""
    obrigatorios = {"titulo", "texto_capa", "prompt_capa", "descricao", "tags", "cenas"}
    faltando = obrigatorios - set(dados)
    if faltando:
        raise ValueError(f"Roteiro sem campos obrigatórios: {sorted(faltando)}")

    titulo = str(dados["titulo"]).strip()
    if not titulo or len(titulo) > 95:
        raise ValueError("Título vazio ou maior que 95 caracteres.")
    if not isinstance(dados["tags"], list) or not dados["tags"]:
        raise ValueError("As tags precisam ser uma lista não vazia.")
    if not isinstance(dados["cenas"], list) or len(dados["cenas"]) != 10:
        raise ValueError("O roteiro precisa conter exatamente 10 cenas.")

    narracoes = []
    prompts = []
    for numero, cena in enumerate(dados["cenas"], start=1):
        if not isinstance(cena, dict):
            raise ValueError(f"Cena {numero} não é um objeto válido.")
        narracao = str(cena.get("narracao", "")).strip()
        prompt = str(cena.get("prompt_video", "")).strip()
        if len(narracao.split()) < 8:
            raise ValueError(f"Narração da cena {numero} muito curta.")
        if len(prompt) < 70:
            raise ValueError(f"Prompt visual da cena {numero} é superficial.")
        narracoes.append(narracao)
        prompts.append(prompt)

    total_palavras = len(" ".join(narracoes).split())
    if not 230 <= total_palavras <= 390:
        raise ValueError(
            f"Roteiro tem {total_palavras} palavras; esperado entre 230 e 390."
        )

    # Evita prompts praticamente iguais em cenas diferentes.
    for i in range(len(prompts)):
        for j in range(i + 1, len(prompts)):
            similaridade = SequenceMatcher(
                None, prompts[i].lower(), prompts[j].lower()
            ).ratio()
            if similaridade >= 0.88:
                raise ValueError(
                    f"Prompts visuais das cenas {i + 1} e {j + 1} são repetitivos."
                )

    if len(str(dados["texto_capa"]).split()) > 6:
        raise ValueError("Texto da thumbnail muito longo; limite recomendado: 3 a 6 palavras.")

    logger.info("Roteiro aprovado: %s palavras, 10 cenas.", total_palavras)


def validar_video(caminho: str) -> dict:
    """Confere integridade, duração, resolução e presença de áudio com ffprobe."""
    arquivo = Path(caminho)
    if not arquivo.exists() or arquivo.stat().st_size < 3_000_000:
        raise ValueError("Vídeo inexistente ou pequeno demais; possível renderização incompleta.")

    comando = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height",
        "-of", "json", str(arquivo),
    ]
    resultado = subprocess.run(
        comando, capture_output=True, text=True, check=True, timeout=60
    )
    info = json.loads(resultado.stdout)
    duracao = float(info.get("format", {}).get("duration", 0))
    streams = info.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"]
    audios = [s for s in streams if s.get("codec_type") == "audio"]

    if not videos:
        raise ValueError("O arquivo final não contém uma faixa de vídeo.")
    if not audios:
        raise ValueError("O arquivo final não contém uma faixa de áudio.")
    largura = int(videos[0].get("width", 0))
    altura = int(videos[0].get("height", 0))
    if largura < 1280 or altura < 720:
        raise ValueError(f"Resolução abaixo do mínimo: {largura}x{altura}.")
    if not MIN_DURACAO_SEGUNDOS <= duracao <= MAX_DURACAO_SEGUNDOS:
        raise ValueError(
            f"Duração fora do intervalo: {duracao:.1f}s "
            f"(esperado {MIN_DURACAO_SEGUNDOS}-{MAX_DURACAO_SEGUNDOS}s)."
        )

    logger.info(
        "Vídeo aprovado: %.1fs, %sx%s, %.1f MB.",
        duracao, largura, altura, arquivo.stat().st_size / 1_000_000
    )
    return {"duration": duracao, "width": largura, "height": altura}


def validar_thumbnail(caminho: str) -> None:
    from PIL import Image

    with Image.open(caminho) as img:
        if img.size != (1280, 720):
            raise ValueError(f"Thumbnail precisa ser 1280x720; recebida: {img.size}.")
        if img.mode not in {"RGB", "RGBA"}:
            raise ValueError("Formato de cor da thumbnail inválido.")
    logger.info("Thumbnail aprovada: 1280x720.")


def gerar_roteiro_validado(ultimos, analytics_info) -> dict:
    ultimo_erro = None
    for tentativa in range(1, MAX_TENTATIVAS_ROTEIRO + 1):
        try:
            logger.info("Criando roteiro (tentativa %s/%s).", tentativa, MAX_TENTATIVAS_ROTEIRO)
            roteiro = studio.criar_roteiro_humanizado(ultimos, analytics_info)
            validar_roteiro(roteiro)
            return roteiro
        except Exception as exc:
            ultimo_erro = exc
            logger.exception("Roteiro reprovado na tentativa %s.", tentativa)
            time.sleep(5 * tentativa)
    raise RuntimeError(f"Não foi possível obter roteiro aprovado: {ultimo_erro}")


def executar_pipeline() -> None:
    """Executa uma produção completa; o lock impede execuções simultâneas."""
    logger.info("========== INÍCIO DA PRODUÇÃO ==========")
    try:
        with FileLock(str(LOCK_PATH), timeout=1):
            logger.info("Autenticando nas APIs Google/YouTube.")
            youtube, credenciais = studio.autenticar_google()

            ultimos, analytics_info = studio.obter_inteligencia_canal(
                youtube, credenciais
            )
            roteiro = gerar_roteiro_validado(ultimos, analytics_info)

            logger.info("Renderizando vídeo.")
            video_mp4, client_ai = studio.montar_video(roteiro, credenciais)
            validar_video(video_mp4)

            logger.info("Criando thumbnail.")
            thumbnail = studio.criar_thumbnail_personalizada(client_ai, roteiro)
            validar_thumbnail(thumbnail)

            logger.info("Publicando no YouTube (privacidade: %s).", YOUTUBE_PRIVACY_STATUS)
            # O upload é tentado uma única vez para evitar duplicar vídeos caso
            # a conexão caia depois que o YouTube já tenha recebido o arquivo.
            studio.publicar_no_youtube(
                youtube, video_mp4, roteiro, thumbnail
            )
            logger.info("========== PRODUÇÃO CONCLUÍDA ==========")

    except Timeout:
        logger.warning("Outra produção já está em andamento; execução ignorada.")
    except Exception:
        logger.exception("Falha na produção. O agendador continuará ativo e tentará no próximo ciclo.")


def iniciar_agendador() -> None:
    """Agenda uma execução a cada 12h e persiste o agendamento em SQLite."""
    jobstores = {
        "default": SQLAlchemyJobStore(url=f"sqlite:///{DB_PATH.as_posix()}")
    }
    scheduler = BlockingScheduler(
        jobstores=jobstores,
        timezone=os.getenv("TIMEZONE", "America/Sao_Paulo"),
    )

    if scheduler.get_job("producao_12h") is None:
        scheduler.add_job(
            executar_pipeline,
            trigger=IntervalTrigger(hours=INTERVAL_HOURS),
            id="producao_12h",
            name=f"Produção automática a cada {INTERVAL_HOURS} horas",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
            replace_existing=False,
        )
        logger.info("Primeira execução agendada para agora.")
        # Executa imediatamente na primeira instalação.
        scheduler.add_job(
            executar_pipeline,
            trigger="date",
            run_date=datetime.now(),
            id="producao_inicial",
            name="Primeira produção",
            replace_existing=True,
        )
    else:
        logger.info("Agendamento existente recuperado do banco SQLite.")

    logger.info(
        "Agendador iniciado. Intervalo: %s horas. Fuso: %s.",
        INTERVAL_HOURS, os.getenv("TIMEZONE", "America/Sao_Paulo")
    )
    scheduler.start()


if __name__ == "__main__":
    iniciar_agendador()
'''
(work / "automacao_12h.py").write_text(runner, encoding="utf-8")

requirements = """# Python 3.10+
requests>=2.31
edge-tts>=6.1
python-dotenv>=1.0
Pillow>=10.0
google-genai
crewai
google-auth
google-auth-oauthlib
google-api-python-client
google-api-python-client-stubs
moviepy>=2.0
imageio-ffmpeg
APScheduler>=3.10,<4
SQLAlchemy>=2.0
filelock>=3.13
"""
(work / "requirements.txt").write_text(requirements, encoding="utf-8")

env_example = """# Chave da Gemini API (necessária para o cliente genai)
GEMINI_API_KEY=COLOQUE_SUA_CHAVE_AQUI

# Modelo usado pelo CrewAI (confira o modelo habilitado na sua conta)
MODEL=gemini/gemini-3.5-flash-lite

# Modelos de geração visual. Mantenha somente IDs disponíveis no seu projeto Google.
MODELO_VEO=veo-2.0-generate-001
MODELO_IMAGEN=imagen-3.0-generate-002
MODELO_GEMINI_IMG=gemini-3.1-flash-image-preview

# Produção automática
INTERVAL_HOURS=12
TIMEZONE=America/Sao_Paulo
MAX_TENTATIVAS_ROTEIRO=2
MAX_CENAS_VEO=10
MIN_DURACAO_SEGUNDOS=60
MAX_DURACAO_SEGUNDOS=240

# public publica diretamente; use unlisted para validar os primeiros testes
YOUTUBE_PRIVACY_STATUS=public
"""
(work / ".env.example").write_text(env_example, encoding="utf-8")

readme = """# Mentes Inspiradoras Studio 4.0 — produção automática a cada 12 horas

Esta versão reaproveita o motor de produção original e adiciona:
- agendamento persistente em SQLite;
- primeira execução automática na instalação;
- execução recorrente a cada 12 horas;
- bloqueio contra duas produções simultâneas;
- logs rotativos;
- validação do roteiro (10 cenas, tamanho, prompts repetidos);
- validação do MP4 (áudio, vídeo, resolução e duração);
- validação da thumbnail (1280x720);
- nova tentativa quando o roteiro não passa na validação;
- declaração de conteúdo sintético na publicação do YouTube;
- privacidade configurável por variável de ambiente.

## 1. Estrutura

Mantenha estes arquivos na mesma pasta:

- `automacao_12h.py`
- `studio_base.py`
- `requirements.txt`
- `.env` (criado a partir de `.env.example`)
- `client_secrets.json` (OAuth Desktop do Google, não incluído)
- `token.json` (gerado no primeiro login, não incluído)

## 2. Instalação no Windows

Instale Python 3.10 ou superior e FFmpeg (incluindo `ffmpeg` e `ffprobe` no PATH).

Abra o terminal nesta pasta e execute:

```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Edite `.env` e coloque sua `GEMINI_API_KEY`.

No Google Cloud:
1. Ative YouTube Data API v3 e YouTube Analytics API.
2. Configure OAuth 2.0 como aplicativo Desktop.
3. Baixe o JSON OAuth e salve como `client_secrets.json`.
4. Garanta que a conta Google autenticada seja a do canal correto.

Na primeira execução, o navegador será aberto para autorizar o canal. Depois, o token será reutilizado.

## 3. Executar

```powershell
python automacao_12h.py
```

Na primeira instalação, o programa inicia uma produção imediatamente e agenda as próximas para cada 12 horas. Mantenha o computador ligado, conectado à internet e o processo aberto.

Para iniciar automaticamente com o Windows, crie uma tarefa no Agendador de Tarefas do Windows:
- Disparador: ao iniciar sessão ou ao iniciar o computador;
- Ação: iniciar `CAMINHO\\DA\\PASTA\\.venv\\Scripts\\python.exe`;
- Argumento: `CAMINHO\\DA\\PASTA\\automacao_12h.py`;
- Iniciar em: a pasta do projeto;
- Marque para reiniciar em caso de falha.

O SQLite preserva o agendamento entre reinicializações. O bloqueio impede execuções simultâneas.

## 4. Publicação e segurança

`YOUTUBE_PRIVACY_STATUS=public` publica diretamente. Para testar sem expor vídeos, altere para `unlisted` ou `private`.

O código marca `containsSyntheticMedia=True` porque utiliza conteúdo audiovisual gerado por IA. Confira também as regras atuais do YouTube para divulgação de conteúdo sintético/alterado.

Não compartilhe `.env`, `client_secrets.json`, `token.json`, `scheduler.sqlite` ou logs com tokens. Não coloque esses arquivos em repositórios públicos.

## 5. Limites importantes

- O programa não consegue garantir viralização nem qualidade artística perfeita. As verificações automáticas detectam problemas técnicos e sinais simples de roteiro repetitivo, mas não substituem uma avaliação humana.
- A produção a cada 12 horas pode gerar custos relevantes de Gemini, Veo, Imagen e Text-to-Speech. Configure limites e alertas de faturamento no Google Cloud/AI Studio.
- O Veo pode falhar ou ter limites de disponibilidade; confira se os IDs de modelo definidos no `.env` continuam habilitados na sua conta.
- A primeira autenticação OAuth exige intervenção humana. Depois disso, a execução é automática enquanto o token continuar válido e renovável.
- Se a máquina ficar desligada, nenhuma produção ocorre enquanto estiver desligada. Use um servidor/VM sempre ligado para disponibilidade contínua.
- O upload é tentado uma vez por ciclo para reduzir o risco de duplicidade quando a conexão cai após o YouTube receber o vídeo.

## 6. Diagnóstico

Consulte `logs/studio.log`. O agendador usa `scheduler.sqlite`; não apague esse arquivo enquanto o serviço estiver rodando.
"""
(work / "README.md").write_text(readme, encoding="utf-8")

# Small Windows launcher for manual startup/testing.
bat = r"""@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente virtual nao encontrado. Consulte README.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "automacao_12h.py"
pause
"""
(work / "iniciar_windows.bat").write_text(bat, encoding="utf-8")

# Compile-check the generated Python modules.
import py_compile
py_compile.compile(str(work / "studio_base.py"), doraise=True)
py_compile.compile(str(work / "automacao_12h.py"), doraise=True)

zip_path = Path("/mnt/data/Mentes_Inspiradoras_Studio_4_0.zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for p in work.iterdir():
        zf.write(p, arcname=f"Mentes_Inspiradoras_Studio_4_0/{p.name}")

print("Pacote criado e arquivos Python passaram na verificação de sintaxe.")
print(f"ZIP: {zip_path}")
print("Arquivos:", ", ".join(p.name for p in work.iterdir()))
