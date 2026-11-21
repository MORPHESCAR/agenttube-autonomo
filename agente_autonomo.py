#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estúdio autônomo de vídeos para YouTube (v5.2).

Mudanças principais em relação à v4:
  - Planos visuais curtos (3 a 5 s) em vez de uma imagem por 12 s.
  - Guia de estilo único injetado em todos os prompts + arco visual (tenso -> sereno).
  - Crossfade entre planos, grão de filme, vinheta e color grading único no final.
  - Legendas sincronizadas com a voz (edge-tts WordBoundary) e palavra-chave em dourado.
  - Fallback melhor: sem foto aleatória; reaproveita planos do próprio vídeo.
  - Música com ducking (abaixa quando a voz fala), ambiente opcional e loudnorm.
  - Capa: 3 variações, escolhida por um juiz Gemini (ou por contraste local).
  - Circuit breaker por gerador, geração em paralelo e relatório de qual gerador foi usado.
  - Execução autônoma: --loop (a cada 12 h) ou via GitHub Actions (veja video_12h.yml).

Uso:
  python agente_autonomo.py            # roda um ciclo e sai
  python agente_autonomo.py --loop     # roda a cada 12 horas, sem parar
  python agente_autonomo.py --teste    # gera tudo, mas NÃO publica
"""

import os
import re
import sys
import ast
import json
import math
import time
import base64
import random
import shutil
import asyncio
import argparse
import textwrap
import threading
import traceback
import subprocess
from io import BytesIO
from collections import Counter
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests
import edge_tts
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter, ImageOps

from google import genai
from google.genai import types
from crewai import Agent, Task, Crew, Process

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

try:
    from moviepy import (
        ImageClip, VideoClip, VideoFileClip, AudioFileClip,
        CompositeVideoClip, CompositeAudioClip, concatenate_videoclips,
    )
except ImportError:
    from moviepy.editor import (
        ImageClip, VideoClip, VideoFileClip, AudioFileClip,
        CompositeVideoClip, CompositeAudioClip, concatenate_videoclips,
    )

load_dotenv()

# --------------------------------------------------------------------------
# Configuração
# --------------------------------------------------------------------------

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/cloud-platform",
]


def _env_int(nome, padrao):
    try:
        return int(os.getenv(nome, str(padrao)))
    except (TypeError, ValueError):
        return padrao


def _env_float(nome, padrao):
    try:
        return float(os.getenv(nome, str(padrao)))
    except (TypeError, ValueError):
        return padrao


def _env_bool(nome, padrao=False):
    val = os.getenv(nome)
    if val is None:
        return padrao
    return val.strip().lower() in ("1", "true", "sim", "yes", "on")


MODELO_TEXTO = os.getenv("MODEL", "gemini/gemini-3.5-flash-lite")
MODELO_OMNI = os.getenv("MODELO_OMNI", "gemini-omni-1.2-flash")
MODELO_JUIZ = os.getenv("MODELO_JUIZ", "gemini-2.5-flash")

# Modelos visuais: se a variável de ambiente existir, ela manda. Se não, o script
# descobre sozinho o melhor modelo disponível para a sua chave (configurar_modelos).
_FIXO = {
    "imagen": bool(os.getenv("MODELO_IMAGEN")),
    "veo": bool(os.getenv("MODELO_VEO")),
    "gemini_img": bool(os.getenv("MODELO_GEMINI_IMG")),
}
MODELO_IMAGEN = os.getenv("MODELO_IMAGEN", "imagen-4.0-generate-001")
MODELO_VEO = os.getenv("MODELO_VEO", "veo-3.0-fast-generate-001")
MODELO_GEMINI_IMG = os.getenv("MODELO_GEMINI_IMG", "gemini-2.5-flash-image")

DECLARAR_MIDIA_SINTETICA = _env_bool("DECLARAR_MIDIA_SINTETICA", False)

LARGURA, ALTURA, FPS = 1920, 1080, 24

# Orçamento de clipes de vídeo por execução (o restante vira imagem com movimento de câmera)
MAX_CLIPES_OMNI = _env_int("MAX_CLIPES_OMNI", 2)
MAX_CLIPES_VEO = _env_int("MAX_CLIPES_VEO", 6)
VEO_DURACAO = _env_int("VEO_DURACAO", 5)
VISUAL_WORKERS = _env_int("VISUAL_WORKERS", 3)

# Ritmo do vídeo
DUR_PLANO_ALVO = _env_float("DUR_PLANO_ALVO", 4.5)
DUR_PLANO_MIN = 3.0
OVERLAP = 0.7            # duração do crossfade entre planos
PAUSA_CENA = 0.35        # respiro após cada cena de narração
ATRASO_INICIAL = 0.5     # a voz entra 0,5 s depois do fade in
DUR_OUTRO = 4.5
ALT_LEGENDA = 300

# Voz: "edge" (legenda sincronizada exata) ou "google" (Chirp3 HD, legenda estimada)
VOZ_PREFERIDA = os.getenv("VOZ_PREFERIDA", "edge").lower()
VOZ_EDGE = os.getenv("VOZ_EDGE", "pt-BR-AntonioNeural")

CANAL_NOME = os.getenv("CANAL_NOME", "Mentes Inspiradoras")
INTERVALO_HORAS = _env_float("INTERVALO_HORAS", 12)

PASTA_TEMP = "temp_build"
PASTA_MUSICAS = "musicas"      # coloque aqui 15 a 20 faixas de piano/ambient livres de direitos
PASTA_AMBIENTE = "ambiente"    # opcional: chuva.mp3, vento.mp3, fogo.mp3, ondas.mp3, floresta.mp3
EXT_AUDIO = (".mp3", ".wav", ".ogg", ".m4a", ".flac")
USER_AGENT = "MentesInspiradorasStudio/5.2 (contact@mentesinspiradoras.local)"

FILTROS_GRADE = {
    "quente": (
        "eq=contrast=1.07:saturation=1.12:gamma=0.97,"
        "colorbalance=rs=0.05:gs=0.01:bs=-0.06:rm=0.04:bm=-0.04:rh=0.03:bh=-0.03"
    ),
    "frio": (
        "eq=contrast=1.07:saturation=1.05:gamma=0.98,"
        "colorbalance=rs=-0.04:bs=0.06:rm=-0.03:bm=0.04:bh=0.03"
    ),
    "neutro": "eq=contrast=1.05:saturation=1.06",
}

VARIANTES_KB = ["zoom_in", "pan_dir", "zoom_out", "pan_esq", "tilt_cima"]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Diagnóstico de API e descoberta automática de modelos
# --------------------------------------------------------------------------

ERROS_API = Counter()
_ERROS_LOCK = threading.Lock()


def _registrar_erro(e):
    """Classifica o erro da API para o diagnóstico final."""
    s = str(e)
    with _ERROS_LOCK:
        if "429" in s or "RESOURCE_EXHAUSTED" in s:
            ERROS_API["429"] += 1
        elif "404" in s or "NOT_FOUND" in s:
            ERROS_API["404"] += 1
        elif "403" in s or "PERMISSION_DENIED" in s:
            ERROS_API["403"] += 1
        elif "400" in s or "INVALID_ARGUMENT" in s:
            ERROS_API["400"] += 1
        else:
            ERROS_API["outro"] += 1


def dica_de_erros():
    dicas = []
    with _ERROS_LOCK:
        if ERROS_API["429"]:
            dicas.append("429 = sem cota: ative o faturamento no projeto da chave (Google AI Studio) ou espere a cota renovar.")
        if ERROS_API["404"]:
            dicas.append(
                "404 = modelo inexistente para esta chave: veja a lista 'Modelos visuais disponíveis' no início do log "
                "e ajuste MODELO_IMAGEN, MODELO_VEO ou MODELO_GEMINI_IMG."
            )
        if ERROS_API["403"]:
            dicas.append("403 = chave sem permissão ou região sem acesso a esses modelos.")
        if ERROS_API["400"]:
            dicas.append("400 = parâmetro recusado pelo modelo (veja a mensagem acima no log).")
    return " ".join(dicas) or "Veja as mensagens de erro acima no log."


def _versao(nome):
    m = re.search(r"(\d+(?:\.\d+)*)", nome)
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def _melhor(nomes, preferir=(), evitar=()):
    """Escolhe o nome com maior versão, favorecendo/evitando certas palavras."""
    def chave(n):
        baixo = n.lower()
        return (
            -sum(p in baixo for p in preferir),
            sum(e in baixo for e in evitar),
            tuple(-x for x in _versao(n)),
        )
    return sorted(nomes, key=chave)[0]


def configurar_modelos(client):
    """Descobre quais modelos a chave realmente enxerga e escolhe os melhores automaticamente."""
    global MODELO_IMAGEN, MODELO_VEO, MODELO_GEMINI_IMG, MAX_CLIPES_OMNI, MAX_CLIPES_VEO
    MAX_CLIPES_OMNI = _env_int("MAX_CLIPES_OMNI", 2)
    MAX_CLIPES_VEO = _env_int("MAX_CLIPES_VEO", 6)
    try:
        disp = {}
        for m in client.models.list():
            disp[str(m.name).replace("models/", "")] = list(getattr(m, "supported_actions", None) or [])
    except Exception as e:
        log(f"Aviso: não consegui listar os modelos da chave ({str(e)[:140]}); usando os nomes padrão.")
        return
    if not disp:
        log("Aviso: a lista de modelos veio vazia; usando os nomes padrão.")
        return

    def com(acao, filtro):
        return [n for n, a in disp.items() if acao in a and filtro(n.lower())]

    imagens = com("predict", lambda n: "imagen" in n)
    videos = com("predictLongRunning", lambda n: "veo" in n)
    gemini_imgs = com("generateContent", lambda n: "image" in n and "imagen" not in n)

    log("Modelos visuais disponíveis nesta chave:")
    log(f"  Imagen: {imagens or 'nenhum'}")
    log(f"  Veo: {videos or 'nenhum'}")
    log(f"  Gemini Image: {gemini_imgs or 'nenhum'}")

    if not _FIXO["imagen"]:
        MODELO_IMAGEN = _melhor(imagens, evitar=("ultra", "fast")) if imagens else None
    if not _FIXO["veo"]:
        if videos:
            MODELO_VEO = _melhor(videos, preferir=("fast",))
        else:
            MAX_CLIPES_VEO = 0
    if not _FIXO["gemini_img"]:
        MODELO_GEMINI_IMG = _melhor(gemini_imgs, preferir=("flash",)) if gemini_imgs else None
    if MODELO_OMNI not in disp:
        log(f"  Modelo Omni '{MODELO_OMNI}' não existe nesta chave; desativado.")
        MAX_CLIPES_OMNI = 0

    log(
        f"Modelos escolhidos: Imagen={MODELO_IMAGEN} | Gemini Image={MODELO_GEMINI_IMG} | "
        f"Veo={MODELO_VEO if MAX_CLIPES_VEO else 'desativado'} | Omni={MODELO_OMNI if MAX_CLIPES_OMNI else 'desativado'}"
    )
    if not MODELO_IMAGEN and not MODELO_GEMINI_IMG:
        raise RuntimeError(
            "Nenhum modelo de geração de imagem está disponível para esta chave. "
            "Ative o faturamento no projeto da chave no Google AI Studio ou use outra chave."
        )


# --------------------------------------------------------------------------
# Compatibilidade moviepy 1.x / 2.x
# --------------------------------------------------------------------------

def definir_duracao(clipe, duracao):
    return clipe.with_duration(duracao) if hasattr(clipe, "with_duration") else clipe.set_duration(duracao)


def definir_inicio(clipe, inicio):
    return clipe.with_start(inicio) if hasattr(clipe, "with_start") else clipe.set_start(inicio)


def definir_posicao(clipe, posicao):
    return clipe.with_position(posicao) if hasattr(clipe, "with_position") else clipe.set_position(posicao)


def redimensionar_clipe(clipe, tamanho):
    return clipe.resized(tamanho) if hasattr(clipe, "resized") else clipe.resize(tamanho)


def cortar_clipe(clipe, inicio, fim):
    return clipe.subclipped(inicio, fim) if hasattr(clipe, "subclipped") else clipe.subclip(inicio, fim)


def crossfade_in(clipe, duracao):
    try:
        from moviepy import vfx
        return clipe.with_effects([vfx.CrossFadeIn(duracao)])
    except Exception:
        return clipe.crossfadein(duracao)


def fechar_clipe(clipe):
    if clipe is None:
        return
    try:
        clipe.close()
    except Exception:
        pass


# --------------------------------------------------------------------------
# Autenticação e inteligência do canal
# --------------------------------------------------------------------------

def _ambiente_headless():
    return (
        os.getenv("CI") == "true"
        or os.getenv("GITHUB_ACTIONS") == "true"
        or not sys.stdin.isatty()
    )


def autenticar_google():
    """Autentica no YouTube, YouTube Analytics e Google Cloud usando token.json."""
    log("Autenticando credenciais Google...")
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if creds and not creds.valid and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            try:
                with open("token.json", "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
            except OSError:
                pass
        except Exception as e:
            log(f"Falha ao renovar token: {e}")
            creds = None

    if not creds or not creds.valid:
        if _ambiente_headless():
            raise RuntimeError(
                "token.json ausente, inválido ou expirado e não há navegador disponível. "
                "Gere um novo token.json no seu computador (python agente_autonomo.py --teste) "
                "e atualize o segredo TOKEN_JSON."
            )
        flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
        creds = flow.run_local_server(port=0)
        with open("token.json", "w", encoding="utf-8") as f:
            f.write(creds.to_json())

    youtube = build("youtube", "v3", credentials=creds)
    log("Autenticação Google concluída.")
    return youtube, creds


def obter_inteligencia_canal(youtube, creds, max_results=12):
    """Consulta últimos vídeos e métricas reais do YouTube Analytics API."""
    log("Consultando histórico e métricas do canal...")
    titulos = []
    mapa_titulos = {}
    try:
        res = youtube.search().list(
            part="snippet", forMine=True, type="video", order="date", maxResults=max_results
        ).execute()
        for item in res.get("items", []):
            vid_id = item["id"]["videoId"]
            titulo = item["snippet"]["title"]
            titulos.append(titulo)
            mapa_titulos[vid_id] = titulo
    except Exception as e:
        log(f"Aviso ao listar vídeos: {e}")

    relatorio = "Sem métricas suficientes ainda; foque em abertura magnética nos primeiros 5 segundos."
    try:
        analytics = build("youtubeAnalytics", "v2", credentials=creds)
        hoje = datetime.now().strftime("%Y-%m-%d")
        inicio = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        query = analytics.reports().query(
            ids="channel==MINE",
            startDate=inicio,
            endDate=hoje,
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes",
            dimensions="video",
            sort="-views",
            maxResults=8,
        ).execute()
        linhas = []
        for row in query.get("rows", []):
            vid_id, views, _min, dur_media, retencao, likes = row
            nome = mapa_titulos.get(vid_id, vid_id)
            linhas.append(
                f"- '{nome}': {int(views)} views | Retenção média: {retencao:.1f}% | "
                f"Tempo médio: {int(dur_media)}s | Likes: {int(likes)}"
            )
        if linhas:
            relatorio = "Desempenho real dos últimos 30 dias no canal:\n" + "\n".join(linhas)
            log("Relatório do YouTube Analytics carregado com sucesso.")
    except Exception as e:
        log(f"Aviso YouTube Analytics (usando histórico básico): {e}")

    return (titulos if titulos else ["Nenhum vídeo anterior encontrado."]), relatorio


# --------------------------------------------------------------------------
# Roteiro: equipe de agentes
# --------------------------------------------------------------------------

def _garantir_dict(valor):
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str):
        s = valor.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {}


def _extrair_json(texto):
    limpo = re.sub(r"```(?:json)?|```", "", str(texto or ""), flags=re.IGNORECASE).strip()
    ini, fim = limpo.find("{"), limpo.rfind("}")
    if ini == -1 or fim == -1 or fim <= ini:
        raise ValueError(f"Não foi possível extrair JSON:\n{limpo[:600]}")
    bloco = limpo[ini:fim + 1]
    try:
        return json.loads(bloco)
    except json.JSONDecodeError:
        sem_virgula = re.sub(r",\s*([}\]])", r"\1", bloco)
        try:
            return json.loads(sem_virgula)
        except Exception:
            avaliado = ast.literal_eval(sem_virgula)
            if isinstance(avaliado, dict):
                return avaliado
            raise


def normalizar_roteiro(dados):
    """Valida e completa o JSON devolvido pelos agentes sem quebrar por tipos inesperados."""
    dados = _garantir_dict(dados)
    guia = dict(_garantir_dict(dados.get("guia_estilo")))

    padroes = {
        "metafora_central": "dawn light slowly breaking through storm clouds",
        "locacao": "a calm coastline with distant mountains",
        "paleta": "deep blue shadows with warm golden highlights",
        "horario": "pre-dawn blue hour turning into sunrise",
        "lente": "35mm cinematic lens, shallow depth of field",
        "textura": "subtle film grain, soft atmospheric haze",
        "grade": "quente",
        "ambiente": "nenhum",
    }
    for chave, valor in padroes.items():
        if not str(guia.get(chave, "")).strip():
            guia[chave] = valor
    if guia.get("grade") not in FILTROS_GRADE:
        guia["grade"] = "neutro"
    dados["guia_estilo"] = guia

    cenas_raw = dados.get("cenas")
    if not isinstance(cenas_raw, list):
        cenas_raw = []

    cenas = []
    for c in cenas_raw:
        if isinstance(c, str):
            c = {"narracao": c.strip()}
        elif not isinstance(c, dict):
            continue

        narracao = str(c.get("narracao", "")).strip()
        if not narracao:
            continue

        brutos = c.get("planos")
        if not isinstance(brutos, list):
            brutos = [c["prompt_video"]] if c.get("prompt_video") else []

        planos = []
        for p in brutos:
            if isinstance(p, dict):
                p = p.get("prompt") or p.get("prompt_video") or ""
            p = str(p).strip()
            if p:
                planos.append(p)

        if not planos:
            planos = [guia["metafora_central"]]
        while len(planos) < 3:
            planos.append(planos[len(planos) % len(planos)] + ", different framing, closer detail")
        cenas.append({"narracao": narracao, "planos": planos[:4]})

    if len(cenas) < 5:
        raise ValueError(f"Roteiro com poucas cenas ({len(cenas)}).")

    dados["cenas"] = cenas
    dados["titulo"] = str(dados.get("titulo", "Reflexão do dia")).strip()[:95]
    dados["texto_capa"] = str(dados.get("texto_capa", "DESCANSE A SUA ALMA")).strip()
    dados["prompt_capa"] = str(dados.get("prompt_capa", guia["metafora_central"])).strip()
    dados["descricao"] = str(dados.get("descricao", "")).strip()

    tags, total = [], 0
    tags_raw = dados.get("tags") if isinstance(dados.get("tags"), list) else []
    for t in tags_raw:
        t = str(t).strip()
        if t and total + len(t) + 1 <= 450:
            tags.append(t)
            total += len(t) + 1
    dados["tags"] = tags
    return dados


def criar_roteiro_humanizado(titulos_anteriores, relatorio_analytics, tentativas=3):
    """Equipe de 3 agentes orientados por dados reais de retenção do YouTube Analytics."""
    historico_str = "\n- ".join(titulos_anteriores)
    ultimo_erro = None

    for tentativa in range(1, tentativas + 1):
        log(f"Iniciando equipe de agentes (tentativa {tentativa}/{tentativas})...")

        roteirista = Agent(
            role="Teólogo, Conselheiro Cristão e Psicólogo Clínico",
            goal="Criar roteiros profundos e magnéticos unindo psicologia emocional, sabedoria bíblica e dados de audiência.",
            backstory=(
                "Você domina a psicologia humana (regulação emocional, ansiedade, propósito, cura interior) "
                "e as Escrituras Sagradas. Você analisa o desempenho real do canal para escolher temas "
                "que geram alta retenção desde o primeiro segundo."
            ),
            llm=MODELO_TEXTO, verbose=True, allow_delegation=False,
        )
        humanizador = Agent(
            role="Editor-Chefe de Oratória e Humanização de Texto",
            goal="Reescrever o roteiro para soar 100% humano, íntimo, sereno e falado de coração para coração.",
            backstory=(
                "Você elimina qualquer frase robótica ou introdução genérica. Você escreve com cadência "
                "natural de voz humana, criando conexão emocional imediata nos primeiros 5 segundos."
            ),
            llm=MODELO_TEXTO, verbose=True, allow_delegation=False,
        )
        diretor = Agent(
            role="Diretor de Fotografia IA e Estrategista de CTR/SEO para YouTube",
            goal="Transformar o roteiro em um filme visualmente coerente, com ritmo de cortes e uma única metáfora visual.",
            backstory=(
                "Você pensa como diretor de fotografia: uma locação, uma paleta, uma metáfora central, "
                "e um arco visual que acompanha a emoção da narração. Você escreve prompts em inglês "
                "com enquadramento, elemento em movimento e movimento de câmera."
            ),
            llm=MODELO_TEXTO, verbose=True, allow_delegation=False,
        )

        t_roteiro = Task(
            description=(
                f"Vídeos já publicados no canal (NÃO repita estes temas):\n- {historico_str}\n\n"
                f"Dados reais de audiência:\n{relatorio_analytics}\n\n"
                "Escolha um tema inédito e profundo envolvendo inspiração diária, sabedoria bíblica "
                "ou psicologia emocional com base bíblica.\n"
                "Escreva um roteiro narrado de 280 a 330 palavras (cerca de 2 minutos e meio), com
