"""Construye feeds locales usando disponibilidad colombiana de TMDB y episodios de Trakt."""
import os
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from config import PLATFORMS, MAX_ITEMS, LANGUAGE
from src.api import trakt_get, tmdb_get, APIError
from src.rss import build_feed

COUNTRY = "CO"
CALENDAR_LOOKBACK_DAYS = 30
CALENDAR_DAYS = 33  # Trakt permite como máximo 33 días por consulta.
DISCOVER_MAX_PAGES = 5

def normalize(value):
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())

def find_provider(providers, aliases):
    wanted = {normalize(alias) for alias in aliases}
    for provider in providers:
        name = normalize(provider.get("provider_name"))
        if name in wanted:
            return provider.get("provider_id")
    for provider in providers:
        name = normalize(provider.get("provider_name"))
        if any(alias and (alias in name or name in alias) for alias in wanted):
            return provider.get("provider_id")
    return None

def local_now():
    return datetime.now(ZoneInfo("America/Bogota"))

def local_today():
    return local_now().date()

def release_date(item, media_type):
    return item.get("release_date" if media_type == "movie" else "first_air_date") or ""

def get_provider_catalog(media_type):
    data = tmdb_get(f"/watch/providers/{media_type}", {
        "watch_region": COUNTRY,
        "language": LANGUAGE,
    })
    return data.get("results", [])

def discover_movies(provider_id):
    """Recorre varias páginas del catálogo colombiano para no limitarse al top 20."""
    found = {}
    for page in range(1, DISCOVER_MAX_PAGES + 1):
        data = tmdb_get("/discover/movie", {
            "watch_region": COUNTRY,
            "with_watch_providers": str(provider_id),
            "with_watch_monetization_types": "flatrate",
            "sort_by": "release_date.desc",
            "include_adult": "false",
            "language": LANGUAGE,
            "page": page,
        })
        for item in data.get("results", []):
            released = release_date(item, "movie")
            if item.get("id") and released and released <= local_today().isoformat():
                found[int(item["id"])] = (item, released)
        if page >= data.get("total_pages", 1):
            break
    return found

def get_calendar_episodes():
    """Obtiene episodios emitidos recientemente; incluye estrenos y nuevas temporadas."""
    start = (local_today() - timedelta(days=CALENDAR_LOOKBACK_DAYS)).isoformat()
    rows = trakt_get(
        f"/calendars/all/shows/{start}/{CALENDAR_DAYS}",
        {"extended": "full"},
    )
    episodes = []
    now = datetime.now(timezone.utc)
    for row in rows:
        episode = row.get("episode") or {}
        show = row.get("show") or {}
        aired = row.get("first_aired") or episode.get("first_aired")
        tmdb_id = (show.get("ids") or {}).get("tmdb")
        episode_id = (episode.get("ids") or {}).get("trakt")
        if not aired or not tmdb_id or not episode_id:
            continue
        try:
            aired_dt = datetime.fromisoformat(aired.replace("Z", "+00:00"))
            if aired_dt.tzinfo is None:
                aired_dt = aired_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        # Solo contenido que ya se haya emitido en el momento de la ejecución.
        if aired_dt > now:
            continue
        episodes.append({
            "show_tmdb_id": int(tmdb_id),
            "episode_id": int(episode_id),
            "episode": episode,
            "show": show,
            "aired": aired_dt,
        })
    return episodes

def get_show_provider_ids(tmdb_id, cache):
    if tmdb_id not in cache:
        data = tmdb_get(f"/tv/{tmdb_id}/watch/providers")
        country_data = (data.get("results") or {}).get(COUNTRY) or {}
        cache[tmdb_id] = {
            int(provider["provider_id"])
            for provider in country_data.get("flatrate", [])
            if provider.get("provider_id") is not None
        }
    return cache[tmdb_id]

def get_show_details(tmdb_id, cache):
    if tmdb_id not in cache:
        cache[tmdb_id] = tmdb_get(f"/tv/{tmdb_id}", {"language": LANGUAGE})
    return cache[tmdb_id]

def episode_item(record, platform, show_details):
    episode = record["episode"]
    show = record["show"]
    season = episode.get("season", 0)
    number = episode.get("number", 0)
    show_title = show_details.get("name") or show.get("title") or show.get("name") or "Serie"
    episode_title = episode.get("title") or "Nuevo episodio"
    aired = record["aired"]
    backdrop = show_details.get("backdrop_path")
    image = f"https://image.tmdb.org/t/p/w1280{backdrop}" if backdrop else ""
    return {
        "title": f"{show_title} — T{int(season):02d}E{int(number):02d}: {episode_title}",
        "url": f"https://trakt.tv/shows/{show.get('ids', {}).get('slug') or record['show_tmdb_id']}/seasons/{season}/episodes/{number}",
        "guid": f"trakt-episode-{record['episode_id']}",
        "date": aired.isoformat(),
        "image": image,
        "description": (
            f"<p><b>Nuevo episodio</b> · {platform['name']}</p>"
            f"<p>{show_details.get('overview') or 'Sin sinopsis disponible.'}</p>"
        ),
    }

def collect_platform(platform, movie_provider_id, tv_provider_id, movies, episodes,
                     provider_cache, show_cache):
    items = []
    movie_map = movies.get(movie_provider_id, {})
    for tmdb_id, (movie, released) in movie_map.items():
        title = movie.get("title") or "Sin título"
        backdrop = movie.get("backdrop_path")
        image = f"https://image.tmdb.org/t/p/w1280{backdrop}" if backdrop else ""
        items.append({
            "title": f"{title} ({released[:4]})",
            "url": f"https://www.themoviedb.org/movie/{tmdb_id}",
            "guid": f"tmdb-movie-{tmdb_id}",
            "date": released,
            "image": image,
            "description": (
                f"<p><b>Película</b> · {platform['name']}</p>"
                f"<p>{movie.get('overview') or 'Sin sinopsis disponible.'}</p>"
            ),
        })

    if tv_provider_id:
        for record in episodes:
            show_id = record["show_tmdb_id"]
            if tv_provider_id not in get_show_provider_ids(show_id, provider_cache):
                continue
            details = get_show_details(show_id, show_cache)
            items.append(episode_item(record, platform, details))

    # Un mismo episodio/estreno puede aparecer en más de una entrada del calendario.
    unique = {}
    for item in items:
        unique[item["guid"]] = item
    ordered = sorted(
        unique.values(),
        key=lambda item: (item.get("date") or "", item["guid"]),
        reverse=True,
    )
    return ordered[:MAX_ITEMS]

def make_index():
    links = "\\n".join(
        f'<li><a href="feeds/{slug}.xml">{platform["name"]} RSS</a></li>'
        for slug, platform in PLATFORMS.items()
    )
    return (
        "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Trakt Streaming RSS</title></head><body>"
        "<h1>Trakt Streaming RSS</h1>"
        "<p>Estrenos de películas y episodios ya emitidos, disponibles en Colombia.</p>"
        f"<ul>{links}</ul></body></html>"
    )

def main():
    if not os.environ.get("TRAKT_CLIENT_ID") or not os.environ.get("TMDB_API_KEY"):
        raise APIError("Faltan TRAKT_CLIENT_ID o TMDB_API_KEY en el entorno.")

    catalogs = {
        "movie": get_provider_catalog("movie"),
        "tv": get_provider_catalog("tv"),
    }
    provider_ids = {}
    for slug, platform in PLATFORMS.items():
        provider_ids[slug] = {
            "movie": find_provider(catalogs["movie"], platform["aliases"]),
            "tv": find_provider(catalogs["tv"], platform["aliases"]),
        }
        if not provider_ids[slug]["movie"] and not provider_ids[slug]["tv"]:
            print(f"AVISO: {platform['name']} no aparece en el catálogo colombiano de TMDB.")

    # Las películas se consultan directamente en el catálogo colombiano de cada proveedor.
    movie_cache = {}
    for ids in provider_ids.values():
        provider_id = ids["movie"]
        if provider_id and provider_id not in movie_cache:
            movie_cache[provider_id] = discover_movies(provider_id)

    # Trakt aporta fechas de emisión por episodio; TMDB confirma disponibilidad en Colombia.
    episodes = get_calendar_episodes()
    provider_cache = {}
    show_cache = {}
    print(f"Episodios recientes de Trakt (ya emitidos): {len(episodes)}")

    Path("feeds").mkdir(exist_ok=True)
    for slug, platform in PLATFORMS.items():
        ids = provider_ids[slug]
        items = collect_platform(
            platform,
            ids["movie"],
            ids["tv"],
            movie_cache,
            episodes,
            provider_cache,
            show_cache,
        )
        build_feed(slug, platform["name"], items)
        print(f"OK {slug}: {len(items)} títulos/episodios colombianos únicos")

    Path("index.html").write_text(make_index(), encoding="utf-8")

if __name__ == "__main__":
    main()
