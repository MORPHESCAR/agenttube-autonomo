import os
import re
import json
import math
import time
import base64
import random
import asyncio
import textwrap
import subprocess
import urllib.parse
from io import BytesIO
from datetime import datetime, timedelta

import requests
import edge_tts
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

from google import genai
from google.genai import types
from crewai import Agent, Task, Crew, Process

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

try:
    from moviepy import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips
except ImportError:
    from moviepy.editor import ImageClip, VideoFileClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/cloud-platform"
]

MODELO_TEXTO = os.getenv("MODEL", "gemini/gemini-3.5-flash-lite")
MODELO_VEO = "veo-2.0-generate-001"
MODELO_IMAGEN = "imagen-3.0-generate-002"
MODELO_GEMINI_IMG = "gemini-3.1-flash-image-preview"

# Quantidade máxima de cenas geradas com vídeo real Google Veo por execução (restante usa Imagen 3 + zoom)
MAX_CENAS_VEO = 10

USER_AGENT = "MentesInspiradorasStudio/3.0 (contact@mentesinspiradoras.local)"


# --- Compatibilidade entre MoviePy 1.x e 2.x ---
def definir_duracao(clipe, duracao):
    return clipe.with_duration(duracao) if hasattr(clipe, "with_duration") else clipe.set_duration(duracao)


def definir_audio(clipe, audio):
    return clipe.with_audio(audio) if hasattr(clipe, "with_audio") else clipe.set_audio(audio)


def sem_audio(clipe):
    return clipe.without_audio() if hasattr(clipe, "without_audio") else clipe


def redimensionar_clipe(clipe, tamanho):
    return clipe.resized(tamanho) if hasattr(clipe, "resized") else clipe.resize(tamanho)


def cortar_clipe(clipe, inicio, fim):
    return clipe.subclipped(inicio, fim) if hasattr(clipe, "subclipped") else clipe.subclip(inicio, fim)


def autenticar_google():
    """Autentica no YouTube, YouTube Analytics e Google Cloud usando token.json."""
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())

    youtube = build("youtube", "v3", credentials=creds)
    return youtube, creds


def obter_inteligencia_canal(youtube, creds, max_results=12):
    """Consulta últimos vídeos e métricas reais do YouTube Analytics API (retenção e views)."""
    titulos = []
    mapa_titulos = {}
    try:
        req = youtube.search().list(
            part="snippet",
            forMine=True,
            type="video",
            order="date",
            maxResults=max_results
        )
        res = req.execute()
        for item in res.get("items", []):
            vid_id = item["id"]["videoId"]
            titulo = item["snippet"]["title"]
            titulos.append(titulo)
            mapa_titulos[vid_id] = titulo
    except Exception as e:
        print(f"Aviso ao listar vídeos: {e}")

    relatorio_analytics = "Sem métricas suficientes ainda; foque em abertura magnética nos primeiros 5 segundos."
    try:
        analytics = build("youtubeAnalytics", "v2", credentials=creds)
        hoje = datetime.now().strftime("%Y-%m-%d")
        inicio = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        query = analytics.reports().query(
            ids="channel==MINE",
            startDate=inicio,
            endDate=hoje,
            metrics="views,estimatedMinutesWatched,average
