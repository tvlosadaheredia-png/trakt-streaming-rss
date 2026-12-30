"""Clientes HTTP mínimos para Trakt y TMDB."""
import os
import requests

TRAKT_BASE = "https://api.trakt.tv"
TMDB_BASE = "https://api.themoviedb.org/3"
TIMEOUT = 30

class APIError(RuntimeError):
    pass

def trakt_get(path, params=None):
    client_id = os.environ["TRAKT_CLIENT_ID"]
    headers = {
        "Content-Type": "application/json",
        "trakt-api-version": "2",
        "trakt-api-key": client_id,
        "User-Agent": "Trakt-Streaming-RSS/1.0",
    }
    response = requests.get(f"{TRAKT_BASE}{path}", headers=headers,
                            params=params or {}, timeout=TIMEOUT)
    if response.status_code >= 400:
        raise APIError(f"Trakt {response.status_code}: {response.text[:300]}")
    return response.json()

def tmdb_get(path, params=None):
    key = os.environ["TMDB_API_KEY"]
    query = dict(params or {})
    query["api_key"] = key
    response = requests.get(f"{TMDB_BASE}{path}", params=query, timeout=TIMEOUT)
    if response.status_code >= 400:
        raise APIError(f"TMDB {response.status_code}: {response.text[:300]}")
    return response.json()
