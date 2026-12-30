"""Configuración de plataformas y límites del proyecto."""
PLATFORMS = {
    "netflix": {"name": "Netflix", "aliases": ["Netflix"]},
    "hbo-max": {"name": "Max", "aliases": ["Max", "HBO Max", "HBO"]},
    "disney-plus": {"name": "Disney+", "aliases": ["Disney Plus", "Disney+"]},
    "prime-video": {"name": "Prime Video", "aliases": ["Amazon Prime Video", "Prime Video"]},
    "apple-tv": {"name": "Apple TV+", "aliases": ["Apple TV Plus", "Apple TV+"]},
    "paramount-plus": {"name": "Paramount+", "aliases": ["Paramount Plus", "Paramount+"]},
    "crunchyroll": {"name": "Crunchyroll", "aliases": ["Crunchyroll"]},
}
MAX_ITEMS = 30
LANGUAGE = "es-CO"
# TMDB usa regiones ISO-3166-1. "all" significa consultar todas las regiones
# devueltas por TMDB, no una única región mundial.
REGION = "all"
