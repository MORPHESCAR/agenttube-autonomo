#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estúdio autônomo de vídeos para YouTube (v5).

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
  python gerar_video_youtube.py            # roda um ciclo e sai
  python gerar_video_youtube.py --loop     # roda a cada 12 horas, sem parar
  python gerar_video_youtube.py --teste    # gera tudo, mas NÃO publica
"""

import os
import re
import sys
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
    except ValueError:
        return padrao


def _env_float(nome, padrao):
    try:
        return float(os.getenv(nome, str(padrao)))
    except ValueError:
        return padrao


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
USER_AGENT = "MentesInspiradorasStudio/5.0 (contact@mentesinspiradoras.local)"

FILTROS_GRADE = {
    "quente": "eq=contrast=1.07:saturation=1.12:gamma=0.97,"
              "colorbalance=rs=0.05:gs=0.01:bs=-0.06:rm=0.04:bm=-0.04:rh=0.03:bh=-0.03",
    "frio": "eq=contrast=1.07:saturation=1.05:gamma=0.98,"
            "colorbalance=rs=-0.04:bs=0.06:rm=-0.03:bm=0.04:bh=0.03",
    "neutro": "eq=contrast=1.05:saturation=1.06",
}

VARIANTES_KB = ["zoom_in", "pan_dir", "zoom_out", "pan_esq", "tilt_cima"]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# --------------------------------------------------------------------------
# Diagnóstico de API e descoberta automática de modelos
# --------------------------------------------------------------------------

ERROS_API = Counter()


def _registrar_erro(e):
    """Classifica o erro da API para o diagnóstico final."""
    s = str(e)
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
    if ERROS_API["429"]:
        dicas.append("429 = sem cota: ative o faturamento no projeto da chave (Google AI Studio) ou espere a cota renovar.")
    if ERROS_API["404"]:
        dicas.append("404 = modelo inexistente para esta chave: veja a lista 'Modelos visuais disponíveis' no início do log "
                     "e ajuste MODELO_IMAGEN, MODELO_VEO ou MODELO_GEMINI_IMG.")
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
        return (-sum(p in baixo for p in preferir), sum(e in baixo for e in evitar),
                tuple(-x for x in _versao(n)))
    return sorted(nomes, key=chave)[0]


def configurar_modelos(client):
    """Descobre quais modelos a chave realmente enxerga e escolhe os melhores automaticamente."""
    global MODELO_IMAGEN, MODELO_VEO, MODELO_GEMINI_IMG, MAX_CLIPES_OMNI, MAX_CLIPES_VEO
    MAX_CLIPES_OMNI = _env_int("MAX_CLIPES_OMNI", 2)  # restaura o orçamento a cada ciclo (modo --loop)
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
                "Gere um novo token.json no seu computador (python gerar_video_youtube.py --teste) "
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

def _extrair_json(texto):
    texto = re.sub(r"```(?:json)?", "", texto)
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini == -1 or fim == -1 or fim <= ini:
        raise ValueError(f"Não foi possível extrair JSON:\n{texto[:600]}")
    return json.loads(texto[ini:fim + 1])


def normalizar_roteiro(dados):
    """Valida e completa o JSON devolvido pelos agentes."""
    guia = dados.get("guia_estilo") or {}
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
    if guia["grade"] not in FILTROS_GRADE:
        guia["grade"] = "neutro"
    dados["guia_estilo"] = guia

    cenas = []
    for c in dados.get("cenas", []):
        narracao = str(c.get("narracao", "")).strip()
        if not narracao:
            continue
        brutos = c.get("planos") or ([c["prompt_video"]] if c.get("prompt_video") else [])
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
    for t in dados.get("tags", []):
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
                "Escreva um roteiro narrado de 280 a 330 palavras (cerca de 2 minutos e meio), com gancho "
                "emocional forte nos primeiros 5 segundos, reflexão bíblica contextualizada, aplicação "
                "psicológica prática e encerramento sereno.\n"
                "Regras: texto corrido para ser falado, sem listas, sem travessões, sem clichês como "
                "'nos dias de hoje' ou 'é importante ressaltar'. Se citar a Bíblia, use apenas versículos "
                "reais, com referência completa (livro, capítulo e versículo); se não tiver certeza do "
                "texto exato, parafraseie sem aspas. Não invente estatísticas, estudos nem histórias "
                "apresentadas como reais."
            ),
            expected_output="Roteiro completo em português.",
            agent=roteirista,
        )
        t_humaniza = Task(
            description=(
                "Revise completamente o roteiro anterior para deixá-lo o mais humano e natural possível:\n"
                "1. Comece direto no sentimento ou na pergunta profunda, sem saudações robóticas.\n"
                "2. Use frases de tamanhos variados, com pausas naturais de respiração.\n"
                "3. Mantenha tom acolhedor, maduro e profundo.\n"
                "4. Sem travessões, sem listas, sem fecho 'redondo' de resumo. Preserve os versículos "
                "e as referências exatamente como estão."
            ),
            expected_output="Texto final da narração totalmente humanizado.",
            agent=humanizador,
            context=[t_roteiro],
        )
        t_json = Task(
            description=(
                "Divida o roteiro humanizado em EXATAMENTE 9 cenas sequenciais. Cada cena tem 1 a 2 frases "
                "de narração (trecho exato do roteiro, sem alterar) e EXATAMENTE 3 planos visuais curtos.\n"
                "Antes das cenas, defina um guia_estilo único que vale para o vídeo inteiro e um ARCO VISUAL: "
                "o vídeo começa tenso, escuro ou nublado e termina aberto, luminoso e sereno, sempre na MESMA "
                "locação e com a MESMA metáfora visual central (por exemplo, uma tempestade que vai abrindo).\n"
                "Os planos devem ser escritos em inglês e descrever enquadramento, um elemento em movimento e "
                "o movimento de câmera, variando entre wide, medium, close-up de detalhe e aerial. Sem pessoas, "
                "sem texto na imagem. NÃO repita estilo nos planos, pois o guia_estilo é injetado automaticamente.\n"
                "No guia_estilo, 'grade' deve ser 'quente', 'frio' ou 'neutro' e 'ambiente' deve ser uma entre "
                "'chuva', 'vento', 'fogo', 'ondas', 'floresta' ou 'nenhum'.\n"
                "Responda APENAS com um objeto JSON válido (sem markdown ou texto extra) nesta estrutura:\n"
                "{\n"
                '  "titulo": "Título magnético com até 68 caracteres",\n'
                '  "texto_capa": "FRASE CURTA DE 3 A 4 PALAVRAS EM MAIÚSCULO",\n'
                '  "prompt_capa": "Dramatic cinematic photograph of a lone lighthouse as golden light breaks through dark storm clouds, strong contrast, no text",\n'
                '  "descricao": "Descrição acolhedora com versículo-chave real e convite para inscrição",\n'
                '  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],\n'
                '  "guia_estilo": {\n'
                '    "metafora_central": "storm clouds slowly parting over a calm sea",\n'
                '    "locacao": "a rocky coastline with a lone lighthouse",\n'
                '    "paleta": "deep teal shadows with warm amber highlights",\n'
                '    "horario": "pre-dawn blue hour turning into sunrise",\n'
                '    "lente": "35mm anamorphic lens, shallow depth of field",\n'
                '    "textura": "subtle film grain, soft sea mist",\n'
                '    "grade": "quente",\n'
                '    "ambiente": "ondas"\n'
                "  },\n"
                '  "cenas": [\n'
                "    {\n"
                '      "narracao": "Trecho exato da narração desta cena em português",\n'
                '      "planos": [\n'
                '        "Wide aerial shot slowly pushing forward over dark restless waves, low clouds rolling",\n'
                '        "Close-up of foam sliding over wet black rocks, camera drifting left",\n'
                '        "Medium shot of the lighthouse beam cutting through mist, slow tilt up"\n'
                "      ]\n"
                "    }\n"
                "  ]\n"
                "}"
            ),
            expected_output="JSON válido com titulo, texto_capa, prompt_capa, descricao, tags, guia_estilo e 9 cenas com 3 planos cada.",
            agent=diretor,
            context=[t_humaniza],
        )

        try:
            crew = Crew(
                agents=[roteirista, humanizador, diretor],
                tasks=[t_roteiro, t_humaniza, t_json],
                process=Process.sequential,
            )
            dados = normalizar_roteiro(_extrair_json(str(crew.kickoff())))
            log(f"Roteiro: {len(dados['cenas'])} cenas | Título: {dados['titulo']}")
            log(f"Guia de estilo: {dados['guia_estilo']['metafora_central']} | {dados['guia_estilo']['locacao']}")
            return dados
        except Exception as e:
            ultimo_erro = e
            log(f"Roteiro inválido na tentativa {tentativa}: {e}")

    raise RuntimeError(f"Não foi possível gerar um roteiro válido: {ultimo_erro}")


# --------------------------------------------------------------------------
# Voz com tempos por palavra
# --------------------------------------------------------------------------

def _gerar_audio_emergencia_mp3(texto, caminho_mp3):
    palavras = max(1, len(texto.split()))
    duracao = max(4.0, min(25.0, palavras * 0.42))
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{duracao:.2f}",
        "-c:a", "libmp3lame", "-b:a", "128k", caminho_mp3,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _distribuir_palavras(texto, inicio, duracao):
    """Estima o tempo de cada palavra (peso por tamanho + pausa em pontuação)."""
    palavras = texto.split()
    if not palavras:
        return []
    pesos = []
    for p in palavras:
        w = len(re.sub(r"\W", "", p)) + 2
        if p.endswith((",", ";", ":")):
            w += 3
        if p.endswith((".", "!", "?", "…")):
            w += 6
        pesos.append(w)
    total = float(sum(pesos))
    t, tokens = inicio, []
    for p, w in zip(palavras, pesos):
        d = duracao * w / total
        tokens.append((t, t + d, p))
        t += d
    return tokens


def alinhar_tokens(texto, tokens):
    """Usa as palavras originais (com pontuação) quando a contagem bate com os tempos."""
    palavras = texto.split()
    if len(palavras) == len(tokens):
        return [(t[0], t[1], p) for t, p in zip(tokens, palavras)]
    return list(tokens)


async def _edge_com_tempos(texto, voz, rate, pitch, caminho):
    kwargs = {}
    if rate:
        kwargs["rate"] = rate
    if pitch:
        kwargs["pitch"] = pitch
    try:
        com = edge_tts.Communicate(texto, voz, boundary="WordBoundary", **kwargs)
    except TypeError:
        com = edge_tts.Communicate(texto, voz, **kwargs)

    eventos = []
    with open(caminho, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                eventos.append({
                    "tipo": chunk["type"],
                    "inicio": chunk["offset"] / 1e7,
                    "dur": chunk["duration"] / 1e7,
                    "texto": chunk["text"],
                })
    return eventos


def _tts_edge(texto, caminho_mp3):
    """Retorna (ok, tokens). tokens pode ser [] se a voz não devolver marcações."""
    vozes = []
    for v in [VOZ_EDGE, "pt-BR-AntonioNeural", "pt-BR-FabioNeural", "pt-BR-FranciscaNeural"]:
        if v not in vozes:
            vozes.append(v)
    for voz in vozes:
        for tentativa in range(1, 3):
            try:
                eventos = asyncio.run(_edge_com_tempos(texto, voz, "-4%", None, caminho_mp3))
                if os.path.exists(caminho_mp3) and os.path.getsize(caminho_mp3) > 1000:
                    tokens = []
                    for ev in eventos:
                        if ev["tipo"] == "WordBoundary":
                            tokens.append((ev["inicio"], ev["inicio"] + ev["dur"], ev["texto"]))
                        else:
                            tokens.extend(_distribuir_palavras(ev["texto"], ev["inicio"], ev["dur"]))
                    tokens.sort(key=lambda x: x[0])
                    log(f"  -> Narração via edge-tts ({voz}), {len(tokens)} marcações de tempo.")
                    return True, tokens
            except Exception as e:
                log(f"  -> edge-tts ({voz}, tentativa {tentativa}) falhou: {str(e)[:160]}")
                time.sleep(2 * tentativa)
    return False, []


def _tts_google(texto, creds, caminho_mp3):
    url = "https://texttospeech.googleapis.com/v1/text:synthesize"
    headers = {"Content-Type": "application/json"}
    if creds and creds.token:
        headers["Authorization"] = f"Bearer {creds.token}"
    else:
        chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        url = f"{url}?key={chave}"
    for nome_voz in ["pt-BR-Chirp3-HD-Charon", "pt-BR-Studio-B", "pt-BR-Neural2-B"]:
        try:
            payload = {
                "input": {"text": texto},
                "voice": {"languageCode": "pt-BR", "name": nome_voz},
                "audioConfig": {"audioEncoding": "MP3", "speakingRate": 0.94},
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=25)
            if resp.status_code == 200 and "audioContent" in resp.json():
                audio = base64.b64decode(resp.json()["audioContent"])
                if len(audio) > 1000:
                    with open(caminho_mp3, "wb") as f:
                        f.write(audio)
                    log(f"  -> Narração via Google Cloud TTS ({nome_voz}).")
                    return True
        except Exception as e:
            log(f"  -> Cloud TTS ({nome_voz}) indisponível: {str(e)[:120]}")
    return False


def _tts_gtts(texto, caminho_mp3):
    try:
        from gtts import gTTS
        gTTS(text=texto, lang="pt", slow=False).save(caminho_mp3)
        if os.path.exists(caminho_mp3) and os.path.getsize(caminho_mp3) > 1000:
            log("  -> Narração via gTTS (fallback).")
            return True
    except Exception as e:
        log(f"  -> gTTS indisponível: {str(e)[:120]}")
    return False


def sintetizar_voz(texto, creds, caminho_mp3):
    """Retorna (metodo, tokens). tokens=None significa 'estime pelo tamanho do áudio'."""
    texto_limpo = re.sub(r"\s+", " ", (texto or "")).strip() or "Reflexão diária de paz e sabedoria."
    ordem = ["google", "edge"] if VOZ_PREFERIDA == "google" else ["edge", "google"]
    for metodo in ordem:
        if metodo == "edge":
            ok, tokens = _tts_edge(texto_limpo, caminho_mp3)
            if ok:
                return "edge", (tokens or None)
        else:
            if _tts_google(texto_limpo, creds, caminho_mp3):
                return "google", None
    if _tts_gtts(texto_limpo, caminho_mp3):
        return "gtts", None
    log("  -> Todos os provedores de voz falharam; áudio de contingência (silêncio).")
    _gerar_audio_emergencia_mp3(texto_limpo, caminho_mp3)
    return "emergencia", None


# --------------------------------------------------------------------------
# Geradores visuais com circuit breaker
# --------------------------------------------------------------------------

class Gerador:
    """Controla orçamento e desativa o gerador após falhas seguidas (evita perder tempo)."""

    def __init__(self, nome, limite, max_falhas_seguidas):
        self.nome = nome
        self.limite = limite
        self.max_falhas = max_falhas_seguidas
        self.reservados = 0
        self.ok = 0
        self.falhas = 0
        self.seguidas = 0
        self.lock = threading.Lock()

    def reservar(self):
        with self.lock:
            if self.seguidas >= self.max_falhas or self.reservados >= self.limite:
                return False
            self.reservados += 1
            return True

    def registrar(self, sucesso):
        with self.lock:
            if sucesso:
                self.ok += 1
                self.seguidas = 0
            else:
                self.falhas += 1
                self.seguidas += 1
                self.reservados -= 1
                if self.seguidas == self.max_falhas:
                    log(f"  !! Gerador '{self.nome}' desativado nesta execução ({self.max_falhas} falhas seguidas).")


def montar_prompt_visual(prompt_plano, guia, para_video):
    estilo = ", ".join(
        str(guia[k]) for k in ("locacao", "paleta", "horario", "lente", "textura") if guia.get(k)
    )
    prompt = f"{prompt_plano}. Consistent visual style: {estilo}. Central visual metaphor: {guia.get('metafora_central', '')}."
    if para_video:
        prompt += " Smooth continuous camera motion, natural movement inside the scene."
    prompt += " Photorealistic cinematic footage, no people, no text, no watermark."
    return prompt


def _salvar_video_de_operacao(client, operacao, caminho_mp4):
    resp = getattr(operacao, "response", None)
    if not resp:
        return False
    for item in getattr(resp, "generated_videos", None) or []:
        video_obj = getattr(item, "video", item)
        if video_obj is None:
            continue
        try:
            client.files.download(file=video_obj)
            if hasattr(video_obj, "save"):
                video_obj.save(caminho_mp4)
            elif getattr(video_obj, "video_bytes", None):
                with open(caminho_mp4, "wb") as f:
                    f.write(video_obj.video_bytes)
            if os.path.exists(caminho_mp4) and os.path.getsize(caminho_mp4) > 50000:
                return True
        except Exception:
            continue
    return False


def gerar_video_ia(client, modelo, prompt, caminho_mp4, max_polls=48):
    """Gera um clipe curto via Veo/Omni. Retorna True se salvou o arquivo."""
    operacao = None
    # Tenta do mais específico ao mais simples: cada versão do Veo aceita parâmetros diferentes
    variantes = (
        {"aspect_ratio": "16:9", "person_generation": "dont_allow", "duration_seconds": VEO_DURACAO},
        {"aspect_ratio": "16:9", "person_generation": "dont_allow"},
        {"aspect_ratio": "16:9"},
    )
    for kwargs in variantes:
        try:
            operacao = client.models.generate_videos(
                model=modelo, prompt=prompt, config=types.GenerateVideosConfig(**kwargs)
            )
            break
        except Exception as e:
            _registrar_erro(e)
            log(f"  -> {modelo}: falha ao iniciar ({str(e)[:160]})")
            if "404" in str(e) or "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                break  # trocar parâmetros não resolve modelo inexistente nem falta de cota
    if operacao is None:
        return False
    try:
        polls = 0
        while not operacao.done and polls < max_polls:
            time.sleep(5)
            operacao = client.operations.get(operacao)
            polls += 1
        if operacao.done and _salvar_video_de_operacao(client, operacao, caminho_mp4):
            log(f"  -> Clipe de vídeo gerado via {modelo}.")
            return True
        log(f"  -> {modelo}: sem arquivo final (timeout ou bloqueio de segurança).")
    except Exception as e:
        _registrar_erro(e)
        log(f"  -> {modelo}: erro no polling ({str(e)[:160]})")
    return False


def _salvar_imagem(img, caminho, largura, altura):
    img = ImageOps.fit(img.convert("RGB"), (largura, altura), Image.LANCZOS)
    img = ImageEnhance.Contrast(img).enhance(1.04)
    img.save(caminho)


def _imagen3(client, prompt, caminho, largura, altura):
    if not MODELO_IMAGEN:
        return False
    for tentativa in range(2):
        try:
            resp = client.models.generate_images(
                model=MODELO_IMAGEN,
                prompt=prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1, aspect_ratio="16:9", output_mime_type="image/png"
                ),
            )
            if resp.generated_images:
                img = Image.open(BytesIO(resp.generated_images[0].image.image_bytes))
                _salvar_imagem(img, caminho, largura, altura)
                return True
            log("  -> Imagen 3 não devolveu imagem (provável filtro de segurança).")
            return False
        except Exception as e:
            _registrar_erro(e)
            log(f"  -> Imagen ({MODELO_IMAGEN}) falhou ({str(e)[:140]})")
            if "404" in str(e) or "NOT_FOUND" in str(e):
                return False  # repetir não adianta
            if tentativa == 0:
                time.sleep(6)
    return False


def _gemini_imagem(client, prompt, caminho, largura, altura):
    if not MODELO_GEMINI_IMG:
        return False
    try:
        resp = client.models.generate_content(
            model=MODELO_GEMINI_IMG,
            contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        for part in resp.candidates[0].content.parts:
            if getattr(part, "inline_data", None):
                _salvar_imagem(Image.open(BytesIO(part.inline_data.data)), caminho, largura, altura)
                return True
    except Exception as e:
        _registrar_erro(e)
        log(f"  -> Gemini Image ({MODELO_GEMINI_IMG}) falhou ({str(e)[:140]})")
    return False


def gerar_imagem_procedural(caminho, guia, semente):
    """Último recurso: gradiente com brilho suave, coerente com a grade do vídeo."""
    rng = random.Random(semente)
    quente = guia.get("grade") != "frio"
    topo = np.array((20, 24, 36), dtype=np.float32)
    base = np.array((78, 54, 36) if quente else (30, 46, 74), dtype=np.float32)
    y = np.linspace(0, 1, ALTURA, dtype=np.float32)[:, None, None]
    grad = topo[None, None, :] * (1 - y) + base[None, None, :] * y
    arr = np.broadcast_to(grad, (ALTURA, LARGURA, 3)).copy()
    xs = np.linspace(0, 1, LARGURA, dtype=np.float32)[None, :]
    ys = np.linspace(0, 1, ALTURA, dtype=np.float32)[:, None]
    cx, cy = rng.uniform(0.3, 0.7), rng.uniform(0.3, 0.6)
    dist = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    brilho = np.clip(1 - dist / 0.6, 0, 1) ** 2
    cor = np.array((255, 190, 110) if quente else (140, 180, 255), dtype=np.float32)
    arr += brilho[..., None] * cor[None, None, :] * 0.5
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(caminho)


def produzir_visuais(client, planos, guia):
    """Gera o visual de cada plano em paralelo; falhas reaproveitam planos do próprio vídeo."""
    geradores = {
        "omni": Gerador("omni", MAX_CLIPES_OMNI, 3),
        "veo": Gerador("veo", MAX_CLIPES_VEO, 3),
        "imagen": Gerador("imagen", 10 ** 6 if MODELO_IMAGEN else 0, 4),
        "gemini_img": Gerador("gemini_img", 10 ** 6 if MODELO_GEMINI_IMG else 0, 4),
    }

    def tarefa(plano):
        try:
            idx = plano["idx"]
            # Só o primeiro plano de cada cena concorre a clipe de vídeo (planos "heróis")
            if plano["ordem"] == 0:
                prompt_v = montar_prompt_visual(plano["prompt"], guia, True)
                for chave, modelo in (("omni", MODELO_OMNI), ("veo", MODELO_VEO)):
                    g = geradores[chave]
                    if not g.reservar():
                        continue
                    destino = f"{PASTA_TEMP}/plano_{idx:02d}_{chave}.mp4"
                    ok = gerar_video_ia(client, modelo, prompt_v, destino)
                    g.registrar(ok)
                    if ok:
                        plano.update(tipo="video", arquivo=destino, fonte=chave)
                        return
            prompt_i = montar_prompt_visual(plano["prompt"], guia, False)
            destino = f"{PASTA_TEMP}/plano_{idx:02d}.png"
            for chave, fn in (("imagen", _imagen3), ("gemini_img", _gemini_imagem)):
                g = geradores[chave]
                if not g.reservar():
                    continue
                ok = fn(client, prompt_i, destino, LARGURA, ALTURA)
                g.registrar(ok)
                if ok:
                    plano.update(tipo="imagem", arquivo=destino, fonte=chave)
                    return
        except Exception as e:
            log(f"  -> Erro inesperado no plano {plano['idx']}: {e}")

    log(f"Gerando visuais de {len(planos)} planos (em paralelo, {VISUAL_WORKERS} por vez)...")
    with ThreadPoolExecutor(max_workers=VISUAL_WORKERS) as ex:
        list(ex.map(tarefa, planos))

    geradas = [p for p in planos if p["arquivo"]]
    if len(geradas) < max(1, len(planos) // 2):
        raise RuntimeError(
            f"Só {len(geradas)} de {len(planos)} planos foram gerados por IA. "
            "Abortando para não publicar um vídeo ruim. " + dica_de_erros()
        )

    for p in planos:
        if p["arquivo"]:
            continue
        candidatos = [o for o in geradas if abs(o["idx"] - p["idx"]) > 1] or geradas
        origem = random.choice(candidatos)
        p.update(tipo=origem["tipo"], arquivo=origem["arquivo"], fonte="reuso")

    resumo = Counter(p["fonte"] for p in planos)
    log("Fontes visuais usadas: " + ", ".join(f"{k}={v}" for k, v in sorted(resumo.items())))


# --------------------------------------------------------------------------
# Clipes: Ken Burns com easing e vídeo estendido
# --------------------------------------------------------------------------

def _suave(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def criar_clipe_kenburns(caminho_img, duracao, variante):
    """Movimento de câmera suave (zoom/pan/tilt) sobre imagem estática, com easing."""
    base = Image.open(caminho_img).convert("RGB").resize(
        (int(LARGURA * 1.3), int(ALTURA * 1.3)), Image.LANCZOS
    )
    bw, bh = base.size
    z0, z1, px0, px1, py0, py1 = {
        "zoom_in": (1.0, 1.22, 0.5, 0.5, 0.5, 0.5),
        "zoom_out": (1.22, 1.0, 0.5, 0.5, 0.5, 0.5),
        "pan_dir": (1.16, 1.16, 0.12, 0.88, 0.5, 0.5),
        "pan_esq": (1.16, 1.16, 0.88, 0.12, 0.5, 0.5),
        "tilt_cima": (1.16, 1.16, 0.5, 0.5, 0.9, 0.1),
    }[variante]

    def make_frame(t):
        p = _suave(t / max(duracao, 0.001))
        z = z0 + (z1 - z0) * p
        px = px0 + (px1 - px0) * p
        py = py0 + (py1 - py0) * p
        w, h = bw / z, bh / z
        x0, y0 = (bw - w) * px, (bh - h) * py
        frame = base.resize((LARGURA, ALTURA), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))
        return np.asarray(frame)

    return VideoClip(make_frame, duration=duracao)


def _estender_clipe(clipe, necessario):
    """Corta ou estende (ida e volta) um clipe até a duração necessária."""
    if clipe.duration >= necessario:
        return cortar_clipe(clipe, 0, necessario)
    dur = clipe.duration
    try:
        reverso = clipe.time_transform(
            lambda t: np.clip(dur - 0.04 - t, 0, max(dur - 0.04, 0.0)), keep_duration=True
        )
        partes, total, i = [clipe], dur, 0
        while total < necessario:
            partes.append(reverso if i % 2 == 0 else clipe)
            total += dur
            i += 1
        return cortar_clipe(concatenate_videoclips(partes, method="compose"), 0, necessario)
    except Exception:
        repeticoes = int(math.ceil(necessario / max(dur, 0.5)))
        loop = concatenate_videoclips([clipe] * repeticoes, method="compose")
        return cortar_clipe(loop, 0, necessario)


def _clipe_de_video(caminho, necessario):
    clipe = VideoFileClip(caminho, audio=False)
    if (clipe.w, clipe.h) != (LARGURA, ALTURA):
        clipe = redimensionar_clipe(clipe, (LARGURA, ALTURA))
    return _estender_clipe(clipe, necessario)


# --------------------------------------------------------------------------
# Fontes e legendas
# --------------------------------------------------------------------------

def carregar_fonte(tamanho, negrito=False):
    caminhos = []
    if os.getenv("FONTE_PATH"):
        caminhos.append(os.getenv("FONTE_PATH"))
    if negrito:
        caminhos += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
    else:
        caminhos += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    for caminho in caminhos:
        if os.path.exists(caminho):
            return ImageFont.truetype(caminho, tamanho)
    try:
        return ImageFont.load_default(tamanho)
    except TypeError:
        return ImageFont.load_default()


def agrupar_frases(tokens, max_palavras=6, max_chars=42):
    """Agrupa palavras com tempo em frases curtas de legenda: [(inicio, fim, texto)]."""
    frases, atual = [], []
    for tk in tokens:
        atual.append(tk)
        texto = " ".join(t[2] for t in atual)
        fecha_pontuacao = tk[2].endswith((".", "!", "?", "…", ",", ";", ":"))
        if len(atual) >= max_palavras or len(texto) >= max_chars or (fecha_pontuacao and len(atual) >= 3):
            frases.append(atual)
            atual = []
    if atual:
        if frases and len(atual) < 2:
            frases[-1].extend(atual)
        else:
            frases.append(atual)
    return [(f[0][0], f[-1][1], " ".join(t[2] for t in f)) for f in frases]


def criar_camada_legenda(texto, caminho_png):
    """Camada PNG transparente (faixa inferior) com a palavra mais forte em dourado."""
    W, H = LARGURA, ALT_LEGENDA
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        draw.line([(0, y), (W, y)], fill=(6, 8, 12, int((y / H) ** 1.6 * 170)))

    fonte = carregar_fonte(62, negrito=True)
    palavras = texto.split()
    espaco = draw.textlength(" ", font=fonte)

    linhas, larg = [[]], 0.0
    for p in palavras:
        wp = draw.textlength(p, font=fonte)
        if linhas[-1] and larg + espaco + wp > 1640:
            linhas.append([p])
            larg = wp
        else:
            larg += (espaco if linhas[-1] else 0) + wp
            linhas[-1].append(p)

    def limpa(s):
        return re.sub(r"[^\wÀ-ÿ]", "", s)

    candidatas = [p for p in palavras if len(limpa(p)) >= 6]
    destaque = max(candidatas, key=lambda p: len(limpa(p))) if candidatas else None

    altura_linha = 78
    y = H - 64 - len(linhas) * altura_linha
    for linha in linhas:
        larg_linha = sum(draw.textlength(p, font=fonte) for p in linha) + espaco * (len(linha) - 1)
        x = (W - larg_linha) / 2
        for p in linha:
            cor = (245, 200, 90, 255) if p == destaque else (255, 255, 255, 255)
            draw.text((x, y), p, font=fonte, fill=cor, stroke_width=4, stroke_fill=(0, 0, 0, 255))
            x += draw.textlength(p, font=fonte) + espaco
        y += altura_linha
    img.save(caminho_png)


def criar_card_final(caminho_png, caminho_fundo=None):
    """Card de inscrição de 4,5 s, sobre um dos planos desfocado."""
    if caminho_fundo and os.path.exists(caminho_fundo):
        base = ImageOps.fit(Image.open(caminho_fundo).convert("RGB"), (LARGURA, ALTURA), Image.LANCZOS)
        base = base.filter(ImageFilter.GaussianBlur(14))
        base = ImageEnhance.Brightness(base).enhance(0.45)
    else:
        base = Image.new("RGB", (LARGURA, ALTURA), (14, 18, 26))
    draw = ImageDraw.Draw(base)

    linhas = [
        (CANAL_NOME.upper(), carregar_fonte(84, True), (245, 200, 90)),
        ("Inscreva-se e volte amanhã", carregar_fonte(64, True), (255, 255, 255)),
        ("para mais uma reflexão", carregar_fonte(48, False), (225, 225, 225)),
    ]
    y = 330
    for texto, fonte, cor in linhas:
        larg = draw.textlength(texto, font=fonte)
        draw.text(((LARGURA - larg) / 2, y), texto, font=fonte, fill=cor, stroke_width=3, stroke_fill=(0, 0, 0))
        y += 120
    base.save(caminho_png)


# --------------------------------------------------------------------------
# Trilha, ambiente e masterização
# --------------------------------------------------------------------------

def _extensao_audio_valida(url_str):
    return bool(url_str) and url_str.lower().split("?")[0].endswith((".ogg", ".mp3", ".wav"))


def obter_trilha(duracao_segundos):
    """1) pasta local 'musicas'; 2) piano de domínio público no Wikimedia; 3) síntese de contingência."""
    if os.path.isdir(PASTA_MUSICAS):
        locais = [f for f in os.listdir(PASTA_MUSICAS) if f.lower().endswith(EXT_AUDIO)]
        if locais:
            escolhida = os.path.join(PASTA_MUSICAS, random.choice(locais))
            log(f"  -> Trilha local: {os.path.basename(escolhida)}")
            return escolhida

    for busca in ["filetype:audio+Chopin+Nocturne+piano", "filetype:audio+Gymnopedie+Satie+piano",
                  "filetype:audio+Clair+de+Lune+piano"]:
        try:
            api_url = (
                "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={busca}&gsrnamespace=6&gsrlimit=6&prop=imageinfo&iiprop=url|size&format=json"
            )
            resp = requests.get(api_url, headers={"User-Agent": USER_AGENT}, timeout=20)
            paginas = list(resp.json().get("query", {}).get("pages", {}).values())
            random.shuffle(paginas)
            for pag in paginas:
                info = pag.get("imageinfo", [{}])[0]
                url_audio, tamanho = info.get("url", ""), info.get("size", 0)
                if _extensao_audio_valida(url_audio) and 350000 < tamanho < 14000000:
                    ext = os.path.splitext(url_audio.split("?")[0])[1].lower()
                    destino = f"{PASTA_TEMP}/trilha_piano_real{ext}"
                    r = requests.get(url_audio, headers={"User-Agent": USER_AGENT}, timeout=40)
                    if r.status_code == 200 and len(r.content) > 350000:
                        with open(destino, "wb") as f:
                            f.write(r.content)
                        log("  -> Trilha de piano real carregada (Wikimedia).")
                        return destino
        except Exception:
            continue

    import wave
    import struct
    log("  -> Usando trilha sintética de contingência (coloque faixas na pasta 'musicas' para melhorar).")
    caminho_wav = f"{PASTA_TEMP}/trilha_piano_melodica.wav"
    sr = 22050
    total = int((duracao_segundos + 3) * sr)
    acordes = [
        [110.00, 164.81, 220.00, 261.63, 329.63],
        [87.31, 130.81, 174.61, 220.00, 261.63],
        [130.81, 196.00, 261.63, 329.63, 392.00],
        [98.00, 146.83, 196.00, 246.94, 293.66],
    ]
    arpejo = [0, 1, 2, 3, 4, 3, 2, 1]
    dur_nota = 0.65
    with wave.open(caminho_wav, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        for start in range(0, total, sr):
            buf = bytearray()
            for i in range(start, min(start + sr, total)):
                t = i / sr
                env = min(1.0, t / 3.0) * min(1.0, max(0.0, (duracao_segundos + 2.0 - t) / 3.5))
                idx = int(t / dur_nota)
                tl = t - idx * dur_nota
                ac = acordes[(idx // 8) % len(acordes)]
                f = ac[arpejo[idx % len(arpejo)]]
                ep = min(1.0, tl / 0.025) * math.exp(-2.6 * tl)
                piano = (math.sin(2 * math.pi * f * t) * 0.65 + math.sin(2 * math.pi * f * 2 * t) * 0.25
                         + math.sin(2 * math.pi * f * 3 * t) * 0.10) * ep
                cordas = math.sin(2 * math.pi * ac[0] * t) * 0.35 + math.sin(2 * math.pi * ac[2] * t) * 0.22
                buf.extend(struct.pack("<h", int(max(-32767, min(32767, (piano + cordas) * 6200 * env)))))
            w.writeframes(buf)
    return caminho_wav


def escolher_ambiente(guia):
    chave = str(guia.get("ambiente", "")).lower().strip()
    if not chave or chave == "nenhum" or not os.path.isdir(PASTA_AMBIENTE):
        return None
    candidatos = [f for f in os.listdir(PASTA_AMBIENTE) if f.lower().endswith(EXT_AUDIO) and chave in f.lower()]
    return os.path.join(PASTA_AMBIENTE, random.choice(candidatos)) if candidatos else None


def masterizar(video_bruto, narracao, trilha, ambiente, saida, duracao, grade):
    """Uma única passada: color grading, grão, vinheta, fades, mixagem com ducking e loudnorm."""
    fim_fade = max(0.0, duracao - 1.2)
    grafo_v = (
        f"[0:v]{FILTROS_GRADE.get(grade, FILTROS_GRADE['neutro'])},vignette=PI/5,noise=alls=6:allf=t,"
        f"fade=t=in:st=0:d=1.0,fade=t=out:st={fim_fade:.2f}:d=1.2,format=yuv420p[vout]"
    )
    fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
    voz = (
        "highpass=f=75,equalizer=f=135:t=q:w=1.2:g=4.0,equalizer=f=3100:t=q:w=1.5:g=2.2,"
        "acompressor=threshold=-18dB:ratio=3:attack=15:release=150,volume=1.1"
    )
    final = f"atrim=0:{duracao:.2f},asetpts=N/SR/TB,afade=t=out:st={max(0.0, duracao - 4):.2f}:d=4"

    def grafo_a(completo):
        if not completo:
            return (
                f"[1:a]{voz},{fmt},apad[voz];[2:a]lowpass=f=9500,volume=0.16,{fmt}[mus];"
                f"[voz][mus]amix=inputs=2:duration=longest:dropout_transition=0,volume=2,{final}[aout]"
            )
        g = f"[1:a]{voz},{fmt},apad,asplit=2[voz][vozsc];"
        g += f"[2:a]lowpass=f=9500,volume=0.30,{fmt}[mus0];"
        g += "[mus0][vozsc]sidechaincompress=threshold=0.03:ratio=8:attack=30:release=600[mus];"
        if ambiente:
            g += f"[3:a]volume=0.12,{fmt}[amb];"
            g += f"[voz][mus][amb]amix=inputs=3:duration=longest:dropout_transition=0,volume=3,{final},"
        else:
            g += f"[voz][mus]amix=inputs=2:duration=longest:dropout_transition=0,volume=2,{final},"
        g += "loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
        return g

    for completo in (True, False):
        cmd = ["ffmpeg", "-y", "-i", video_bruto, "-i", narracao, "-stream_loop", "-1", "-i", trilha]
        if completo and ambiente:
            cmd += ["-stream_loop", "-1", "-i", ambiente]
        cmd += [
            "-filter_complex", grafo_v + ";" + grafo_a(completo),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            "-t", f"{duracao:.2f}", saida,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            return saida
        log(f"ffmpeg ({'completo' if completo else 'simples'}) falhou: {r.stderr[-500:]}")
    raise RuntimeError("Falha na masterização com ffmpeg.")


# --------------------------------------------------------------------------
# Montagem do vídeo
# --------------------------------------------------------------------------

def montar_video(dados, creds, client, arquivo_saida="video_diario.mp4"):
    os.makedirs(PASTA_TEMP, exist_ok=True)
    guia = dados["guia_estilo"]

    # 1) Narração e tempos
    cenas, cursor, voz_falhou = [], 0.0, False
    for i, cena in enumerate(dados["cenas"]):
        log(f"Narrando cena {i + 1}/{len(dados['cenas'])}...")
        mp3 = f"{PASTA_TEMP}/cena_{i + 1:02d}.mp3"
        metodo, tokens = sintetizar_voz(cena["narracao"], creds, mp3)
        voz_falhou = voz_falhou or metodo == "emergencia"
        audio = AudioFileClip(mp3)
        dur_audio = float(audio.duration)
        atraso = ATRASO_INICIAL if i == 0 else 0.0
        dur_cena = atraso + dur_audio + PAUSA_CENA
        if tokens is None:
            tokens = _distribuir_palavras(cena["narracao"], 0.0, dur_audio)
        else:
            tokens = alinhar_tokens(cena["narracao"], tokens)
        cenas.append({
            "inicio": cursor, "atraso": atraso, "dur_audio": dur_audio, "dur_cena": dur_cena,
            "audio": audio, "tokens": tokens, "planos": cena["planos"],
        })
        cursor += dur_cena

    if voz_falhou:
        raise RuntimeError("Alguma cena ficou sem voz real (provedores de TTS indisponíveis). Abortando antes de publicar.")

    total_cenas = cursor
    log(f"Narração pronta: {total_cenas:.1f}s em {len(cenas)} cenas.")

    # 2) Planos curtos
    planos = []
    for i, c in enumerate(cenas):
        n = int(round(c["dur_cena"] / DUR_PLANO_ALVO))
        n = max(1, min(n, len(c["planos"]), int(c["dur_cena"] // DUR_PLANO_MIN) or 1))
        d = c["dur_cena"] / n
        for j in range(n):
            planos.append({
                "idx": len(planos), "cena": i, "ordem": j, "prompt": c["planos"][j],
                "inicio": c["inicio"] + j * d, "duracao": d,
                "tipo": None, "arquivo": None, "fonte": None,
            })
    log(f"{len(planos)} planos visuais (média {total_cenas / len(planos):.1f}s cada).")

    # 3) Visuais
    produzir_visuais(client, planos, guia)

    # 4) Clipes de vídeo com crossfade
    camadas = []
    for p in planos:
        necessario = p["duracao"] + OVERLAP
        if p["tipo"] == "video":
            clipe = _clipe_de_video(p["arquivo"], necessario)
        else:
            clipe = criar_clipe_kenburns(p["arquivo"], necessario, VARIANTES_KB[p["idx"] % len(VARIANTES_KB)])
        if p["idx"] > 0:
            clipe = crossfade_in(clipe, OVERLAP)
        camadas.append(definir_inicio(clipe, p["inicio"]))

    # 5) Legendas sincronizadas
    for ci, c in enumerate(cenas):
        base_audio = c["inicio"] + c["atraso"]
        frases = agrupar_frases(c["tokens"])
        for k, (ini, fim, texto) in enumerate(frases):
            t_ini = base_audio + ini
            t_fim = base_audio + (frases[k + 1][0] if k + 1 < len(frases) else fim + 0.25)
            png = f"{PASTA_TEMP}/leg_{ci + 1:02d}_{k + 1:02d}.png"
            criar_camada_legenda(texto, png)
            leg = definir_duracao(ImageClip(png), max(0.5, t_fim - t_ini))
            try:
                leg = crossfade_in(leg, 0.12)
            except Exception:
                pass
            camadas.append(definir_posicao(definir_inicio(leg, t_ini), (0, ALTURA - ALT_LEGENDA)))

    # 6) Card final
    fundo_outro = next((p["arquivo"] for p in reversed(planos) if p["tipo"] == "imagem"), None)
    card_png = f"{PASTA_TEMP}/card_final.png"
    criar_card_final(card_png, fundo_outro)
    outro = criar_clipe_kenburns(card_png, DUR_OUTRO, "zoom_in")
    outro = definir_inicio(crossfade_in(outro, OVERLAP), total_cenas)
    camadas.append(outro)

    total = total_cenas + DUR_OUTRO
    video = definir_duracao(CompositeVideoClip(camadas, size=(LARGURA, ALTURA)), total)

    video_bruto = f"{PASTA_TEMP}/video_sem_audio.mp4"
    log(f"Renderizando vídeo ({total:.1f}s)...")
    video.write_videofile(
        video_bruto, fps=FPS, codec="libx264", audio=False, preset="veryfast",
        ffmpeg_params=["-crf", "16", "-pix_fmt", "yuv420p"], logger=None,
    )

    # 7) Áudio de narração em uma faixa única
    narr_wav = f"{PASTA_TEMP}/narracao.wav"
    partes = [definir_inicio(c["audio"], c["inicio"] + c["atraso"]) for c in cenas]
    narracao = definir_duracao(CompositeAudioClip(partes), total_cenas)
    narracao.write_audiofile(narr_wav, fps=44100, logger=None)

    # 8) Masterização final
    log("Masterizando: color grading, grão, vinheta, música com ducking...")
    trilha = obter_trilha(total)
    ambiente = escolher_ambiente(guia)
    masterizar(video_bruto, narr_wav, trilha, ambiente, arquivo_saida, total, guia["grade"])
    return arquivo_saida, client


# --------------------------------------------------------------------------
# Capa
# --------------------------------------------------------------------------

def _compor_capa(base_path, texto, saida):
    img = Image.open(base_path).convert("RGB").resize((1280, 720), Image.LANCZOS)
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.2)).enhance(1.1).convert("RGBA")

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for x in range(1280):
        alpha = int(max(0.0, 1 - x / 860) ** 1.3 * 210)
        draw.line([(x, 0), (x, 720)], fill=(5, 7, 12, alpha))

    texto = texto.upper()
    n_linhas = 1 if len(texto) <= 10 else (2 if len(texto) <= 24 else 3)
    linhas = textwrap.wrap(texto, width=max(6, math.ceil(len(texto) / n_linhas) + 2))[:3]

    tamanho = 150
    while tamanho > 60:
        fonte = carregar_fonte(tamanho, negrito=True)
        larguras = [draw.textlength(l, font=fonte) for l in linhas]
        if max(larguras) <= 860 and len(linhas) * tamanho * 1.12 <= 520:
            break
        tamanho -= 6

    altura_bloco = len(linhas) * int(tamanho * 1.12)
    y = (720 - altura_bloco) // 2 + 30
    draw.rectangle([70, y - 30, 230, y - 18], fill=(235, 185, 75, 255))
    for idx, linha in enumerate(linhas):
        cor = (255, 255, 255, 255) if idx == 0 else (245, 200, 90, 255)
        draw.text((72, y), linha, font=fonte, fill=cor, stroke_width=7, stroke_fill=(0, 0, 0, 255))
        y += int(tamanho * 1.12)

    final = Image.alpha_composite(img, overlay).convert("RGB")
    final.save(saida, format="JPEG", quality=92)
    return final


def _pontuar_capa(img):
    cinza = np.asarray(img.convert("L"), dtype=np.float32)
    return float(cinza.std())


def _escolher_capa_com_gemini(client, caminhos):
    contents = []
    for i, c in enumerate(caminhos, start=1):
        with open(c, "rb") as f:
            contents.append(f"Capa {i}:")
            contents.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))
    contents.append(
        "Você é especialista em CTR no YouTube. Escolha a capa com melhor contraste, legibilidade do texto "
        "em tela de celular e impacto emocional. Responda apenas com o número da capa."
    )
    resp = client.models.generate_content(model=MODELO_JUIZ, contents=contents)
    m = re.search(r"[1-9]", resp.text or "")
    if m and int(m.group(0)) <= len(caminhos):
        return int(m.group(0)) - 1
    return None


def criar_thumbnail_personalizada(client, dados, caminho_jpg=None):
    """Gera 3 variações de capa e escolhe a melhor (juiz Gemini, com contraste local como reserva)."""
    caminho_jpg = caminho_jpg or f"{PASTA_TEMP}/thumbnail_diaria.jpg"
    log("Gerando 3 variações de capa (1280x720)...")
    guia = dados["guia_estilo"]
    variacoes = [
        "wide establishing shot with a strong silhouette and dramatic backlight",
        "close-up detail, shallow depth of field, intense contrast",
        "dramatic sky with a single bright light source, lens flare, high contrast",
    ]
    candidatos, imagens = [], []
    for i, var in enumerate(variacoes, start=1):
        prompt = (
            f"{dados['prompt_capa']}, {var}. Style: {guia['paleta']}, {guia['lente']}. "
            "High contrast, cinematic, no text, no people, no watermark."
        )
        base = f"{PASTA_TEMP}/capa_base_{i}.png"
        ok = _imagen3(client, prompt, base, 1280, 720) or _gemini_imagem(client, prompt, base, 1280, 720)
        if not ok:
            continue
        saida = f"{PASTA_TEMP}/capa_cand_{i}.jpg"
        imagens.append(_compor_capa(base, dados["texto_capa"], saida))
        candidatos.append(saida)

    if not candidatos:
        base = f"{PASTA_TEMP}/capa_base_fallback.png"
        gerar_imagem_procedural(base, guia, 7)
        _compor_capa(base, dados["texto_capa"], caminho_jpg)
        return caminho_jpg

    escolhido = None
    if len(candidatos) > 1:
        try:
            escolhido = _escolher_capa_com_gemini(client, candidatos)
            if escolhido is not None:
                log(f"  -> Juiz Gemini escolheu a capa {escolhido + 1}.")
        except Exception as e:
            log(f"  -> Juiz de capa indisponível ({str(e)[:100]}); usando contraste local.")
    if escolhido is None:
        escolhido = max(range(len(candidatos)), key=lambda k: _pontuar_capa(imagens[k]))
    shutil.copyfile(candidatos[escolhido], caminho_jpg)
    return caminho_jpg


# --------------------------------------------------------------------------
# Publicação
# --------------------------------------------------------------------------

def validar_midia_pre_postagem(arquivo_video, caminho_thumbnail):
    log("Validando mídia final antes da publicação...")
    if not os.path.exists(arquivo_video) or os.path.getsize(arquivo_video) < 100000:
        raise RuntimeError(f"Arquivo de vídeo inválido ou vazio: {arquivo_video}")
    clipe = VideoFileClip(arquivo_video)
    try:
        if (clipe.duration or 0) < 45:
            raise RuntimeError(f"Duração do vídeo inesperada ({clipe.duration}s).")
        if clipe.audio is None:
            raise RuntimeError("O vídeo final não tem faixa de áudio.")
    finally:
        clipe.close()
    if caminho_thumbnail and os.path.exists(caminho_thumbnail):
        with Image.open(caminho_thumbnail) as img:
            if img.width < 640 or img.height < 360:
                raise RuntimeError("Resolução da capa insuficiente para o YouTube.")


def _enviar_video(youtube, arquivo_video, corpo):
    media = MediaFileUpload(arquivo_video, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=corpo, media_body=media)
    response, falhas = None, 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                log(f"Enviando vídeo: {int(status.progress() * 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and falhas < 5:
                falhas += 1
                time.sleep(2 ** falhas)
                continue
            raise
    return response


def publicar_no_youtube(youtube, arquivo_video, dados, caminho_thumbnail):
    validar_midia_pre_postagem(arquivo_video, caminho_thumbnail)

    descricao = dados["descricao"].strip()
    descricao += "\n\nConteúdo produzido com auxílio de inteligência artificial (imagens, vídeo e narração)."
    corpo = {
        "snippet": {
            "title": dados["titulo"][:95],
            "description": descricao[:4900],
            "tags": dados["tags"],
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,  # declaração de conteúdo sintético exigida pelo YouTube
        },
    }
    try:
        response = _enviar_video(youtube, arquivo_video, corpo)
    except HttpError as e:
        if e.resp.status == 400 and "containsSyntheticMedia" in str(e):
            log("API não aceitou containsSyntheticMedia; reenviando sem o campo (marque manualmente no Studio).")
            corpo["status"].pop("containsSyntheticMedia", None)
            response = _enviar_video(youtube, arquivo_video, corpo)
        else:
            raise

    video_id = response["id"]
    log(f"Vídeo publicado com sucesso! ID: {video_id}")
    try:
        youtube.thumbnails().set(
            videoId=video_id, media_body=MediaFileUpload(caminho_thumbnail, mimetype="image/jpeg")
        ).execute()
        log("Capa personalizada aplicada com sucesso!")
    except Exception as e:
        log(f"Aviso ao aplicar capa: {e}")
    return video_id


# --------------------------------------------------------------------------
# Ciclo completo e modo autônomo
# --------------------------------------------------------------------------

def verificar_ambiente():
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg não encontrado no PATH.")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("Defina GEMINI_API_KEY (ou GOOGLE_API_KEY) no ambiente.")


def executar_ciclo(publicar=True):
    verificar_ambiente()
    shutil.rmtree(PASTA_TEMP, ignore_errors=True)
    os.makedirs(PASTA_TEMP, exist_ok=True)
    ERROS_API.clear()

    # Descobre os modelos ANTES de gastar tempo com roteiro e narração
    client = genai.Client()
    configurar_modelos(client)

    yt, credenciais = autenticar_google()
    ultimos, analytics_info = obter_inteligencia_canal(yt, credenciais)
    roteiro = criar_roteiro_humanizado(ultimos, analytics_info)
    video_mp4, client_ai = montar_video(roteiro, credenciais, client)
    capa_jpg = criar_thumbnail_personalizada(client_ai, roteiro)

    if publicar:
        publicar_no_youtube(yt, video_mp4, roteiro, capa_jpg)
    else:
        log(f"Modo teste: vídeo em '{video_mp4}' e capa em '{capa_jpg}' (nada foi publicado).")


def main():
    ap = argparse.ArgumentParser(description="Estúdio autônomo de vídeos para YouTube")
    ap.add_argument("--loop", action="store_true", help=f"repete a cada {INTERVALO_HORAS:g} horas, sem parar")
    ap.add_argument("--teste", action="store_true", help="gera o vídeo mas não publica")
    args = ap.parse_args()

    if not args.loop:
        executar_ciclo(publicar=not args.teste)
        return

    log(f"Modo autônomo: um vídeo a cada {INTERVALO_HORAS:g} horas.")
    while True:
        inicio = time.time()
        try:
            executar_ciclo(publicar=not args.teste)
            espera = INTERVALO_HORAS * 3600 - (time.time() - inicio)
        except Exception:
            log("Ciclo falhou:\n" + traceback.format_exc())
            espera = 30 * 60  # tenta de novo em 30 minutos
        espera = max(60.0, espera)
        proximo = datetime.now() + timedelta(seconds=espera)
        log(f"Próxima execução às {proximo.strftime('%d/%m %H:%M')}.")
        time.sleep(espera)


if __name__ == "__main__":
    log("Iniciando produção autônoma...")
    main()
