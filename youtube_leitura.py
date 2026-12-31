"""Leitura do YouTube só com o Python puro: renova o acesso e faz consultas (GET). Não envia, não altera e não apaga nada.

Serve para fluxos que só precisam de números: assim a chave do canal não divide a máquina com bibliotecas de fora.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/youtube/v3/"
RENOVAR = "https://oauth2.googleapis.com/token"
RECURSOS = {"channels", "playlistItems", "videos"}


class NaoAchou(Exception):
    pass


def conectar():
    """Devolve uma função ler(recurso, **filtros)."""
    try:
        t = json.loads(os.environ["TOKEN_JSON"])
        corpo = urllib.parse.urlencode({"client_id": t["client_id"], "client_secret": t["client_secret"], "refresh_token": t["refresh_token"], "grant_type": "refresh_token"}).encode()
    except (KeyError, ValueError):
        raise RuntimeError("o segredo do YouTube não está disponível ou está incompleto") from None
    try:
        with urllib.request.urlopen(urllib.request.Request(RENOVAR, data=corpo), timeout=60) as r:
            acesso = json.loads(r.read())["access_token"]
    except urllib.error.HTTPError as e:      # nunca mostrar o corpo da resposta: o registro é público
        raise RuntimeError(f"o Google recusou a renovação do acesso ({e.code})") from None

    def ler(recurso, **filtros):
        if recurso not in RECURSOS:
            raise ValueError("recurso fora da lista de leitura")
        req = urllib.request.Request(API + recurso + "?" + urllib.parse.urlencode(filtros), headers={"Authorization": "Bearer " + acesso})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NaoAchou(recurso) from None
            raise RuntimeError(f"o YouTube respondeu {e.code} em {recurso}") from None
    return ler
