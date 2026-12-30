"""Construye feeds locales usando disponibilidad colombiana de TMDB y episodios de Trakt."""
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from config import PLATFORMS, MAX_ITEMS, LANGUAGE
from src.api import trakt_get, tmdb_get, APIError
from src.rss import build_feed

COUNTRY = "CO"
CALENDAR_LOOKBACK_DAYS = 30
CALENDAR_DAYS = 33  # Trakt permite como máximo 33 días por consulta.
DISCOVER_MAX_PAGES = 10

def normalize(value):
    value = unicodedata.normalize("NFKD", (value or "").casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", value)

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

def tmdb_image(item):
    """Prioriza el backdrop horizontal; usa el póster vertical solo si no existe."""
    image_path = item.get("backdrop_path") or item.get("poster_path")
    return f"https://image.tmdb.org/t/p/w1280{image_path}" if image_path else ""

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

def discover_catalog(media_type, provider_id):
    """Recorre varias páginas del catálogo colombiano para no limitarse al top 20."""
    found = {}
    sort = "primary_release_date.desc" if media_type == "movie" else "popularity.desc"
    for page in range(1, DISCOVER_MAX_PAGES + 1):
        data = tmdb_get(f"/discover/{media_type}", {
            "watch_region": COUNTRY,
            "with_watch_providers": str(provider_id),
            "with_watch_monetization_types": "flatrate",
            "sort_by": sort,
            "include_adult": "false",
            "language": LANGUAGE,
            "page": page,
        })
        for item in data.get("results", []):
            released = release_date(item, media_type)
            if item.get("id") and released and released <= local_today().isoformat():
                found[int(item["id"])] = (item, released) if media_type == "movie" else item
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

def latest_episode_per_show(episodes, show_catalog=None):
    """Conserva un único episodio por serie, incluso si Trakt devuelve IDs distintos."""
    latest = {}
    for record in episodes:
        show_id = record["show_tmdb_id"]
        details = (show_catalog or {}).get(show_id, {})
        title = details.get("name") or (record.get("show") or {}).get("title") or (record.get("show") or {}).get("name")
        # El título normalizado permite fusionar duplicados que llegan con IDs distintos.
        key = normalize(title) or f"tmdb{show_id}"
        previous = latest.get(key)
        if previous is None or record["aired"] > previous["aired"]:
            latest[key] = record
    # Mantiene como clave el TMDB ID del registro ganador para recuperar sus detalles.
    return {record["show_tmdb_id"]: record for record in latest.values()}

def episode_item(record, platform, show_details):
    episode = record["episode"]
    show = record["show"]
    season = int(episode.get("season") or 0)
    number = int(episode.get("number") or 0)
    show_title = show_details.get("name") or show.get("title") or show.get("name") or "Serie"
    episode_title = episode.get("title") or "Nuevo episodio"
    aired = record["aired"]
    image = tmdb_image(show_details)
    slug = (show.get("ids") or {}).get("slug")
    return {
        # Un solo elemento por serie; la fecha corresponde al último episodio emitido.
        "title": show_title,
        "url": f"https://trakt.tv/shows/{slug or record['show_tmdb_id']}",
        "guid": f"trakt-show-{record['show_tmdb_id']}",
        "date": aired.isoformat(),
        "image": image,
        "description": (
            f"<p><b>Serie</b> · {platform['name']}</p>"
            f"<p>Último episodio: T{season:02d}E{number:02d} — {episode_title}</p>"
            f"<p>Emitido: {aired.astimezone(ZoneInfo('America/Bogota')).strftime('%d/%m/%Y')}</p>"
            f"<p>{show_details.get('overview') or 'Sin sinopsis disponible.'}</p>"
        ),
    }

def collect_platform(platform, movie_provider_id, tv_provider_id, movies, tv_catalogs, episodes):
    items = []
    movie_map = movies.get(movie_provider_id, {})
    for tmdb_id, (movie, released) in movie_map.items():
        title = movie.get("title") or "Sin título"
        image = tmdb_image(movie)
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
        available_shows = tv_catalogs.get(tv_provider_id, {})
        # Primero filtra por disponibilidad en Colombia y luego conserva un solo
        # registro por serie: el episodio con la fecha de emisión más reciente.
        eligible = [
            record for record in episodes
            if record["show_tmdb_id"] in available_shows
        ]
        for show_id, record in latest_episode_per_show(eligible, available_shows).items():
            items.append(episode_item(record, platform, available_shows[show_id]))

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

def collect_trending():
    """Obtiene tendencias globales de películas y series, sin filtrar por plataforma."""
    entries = []
    for page in (1, 2):
        data = tmdb_get("/trending/all/week", {"language": LANGUAGE, "page": page})
        entries.extend(data.get("results", []))
    items = []
    seen = set()
    today = local_today().isoformat()
    for entry in entries:
        media_type = entry.get("media_type")
        if media_type not in ("movie", "tv"):
            continue
        tmdb_id = entry.get("id")
        released = release_date(entry, media_type)
        if not tmdb_id or not released or released > today:
            continue
        guid = f"tmdb-{media_type}-{tmdb_id}"
        if guid in seen:
            continue
        seen.add(guid)
        is_movie = media_type == "movie"
        title = (entry.get("title") if is_movie else entry.get("name")) or "Sin título"
        items.append({
            "title": f"{title} ({released[:4]})",
            "url": f"https://www.themoviedb.org/{'movie' if is_movie else 'tv'}/{tmdb_id}",
            "guid": guid,
            "date": released,
            "image": tmdb_image(entry),
            "description": (
                f"<p><b>{'Película' if is_movie else 'Serie'}</b> · Tendencia global</p>"
                f"<p>{entry.get('overview') or 'Sin sinopsis disponible.'}</p>"
            ),
        })
        if len(items) >= MAX_ITEMS:
            break
    return items

def collect_personal_list():
    """Obtiene la lista pública 'Continua viendo' del perfil del usuario."""
    username = "losada-heredia-5969bd"
    lists = trakt_get(f"/users/{username}/lists")
    target = next(
        (entry for entry in lists if normalize(entry.get("name")) == normalize("Continua viendo")),
        None,
    )
    if not target:
        available = ", ".join(entry.get("name", "(sin nombre)") for entry in lists)
        raise APIError(
            "No se encontró la lista pública 'Continua viendo'. "
            f"Listas visibles: {available or 'ninguna'}"
        )

    ids = target.get("ids") or {}
    list_id = ids.get("slug") or ids.get("trakt") or target.get("slug") or target.get("id")
    if not list_id:
        raise APIError("Trakt encontró la lista, pero no devolvió un identificador utilizable.")

    rows = trakt_get(
        f"/users/{username}/lists/{list_id}/items",
        {"extended": "full"},
    )
    items = []
    seen = set()
    for row in rows:
        media_type = "movie" if row.get("movie") else "show" if row.get("show") else None
        media = row.get(media_type) if media_type else None
        if not media:
            continue
        media_ids = media.get("ids") or {}
        trakt_id = media_ids.get("trakt")
        tmdb_id = media_ids.get("tmdb")
        if not trakt_id and not tmdb_id:
            continue
        unique_id = f"{media_type}-{trakt_id or tmdb_id}"
        if unique_id in seen:
            continue
        seen.add(unique_id)

        title = media.get("title") or media.get("name") or "Sin título"
        year = media.get("year")
        if tmdb_id:
            try:
                details = tmdb_get(f"/{media_type if media_type == 'movie' else 'tv'}/{tmdb_id}", {
                    "language": LANGUAGE,
                })
                image = tmdb_image(details)
                overview = details.get("overview") or media.get("overview") or ""
            except APIError as exc:
                print(f"AVISO: no se pudo obtener imagen TMDB de {title}: {exc}")
                image = ""
                overview = media.get("overview") or ""
        else:
            image = ""
            overview = media.get("overview") or ""

        slug = media_ids.get("slug")
        url = (
            f"https://trakt.tv/{'movies' if media_type == 'movie' else 'shows'}/{slug or trakt_id or tmdb_id}"
        )
        items.append({
            "title": f"{title} ({year})" if year else title,
            "url": url,
            "guid": f"trakt-personal-{unique_id}",
            "date": row.get("listed_at") or target.get("updated_at") or "",
            "image": image,
            "description": (
                f"<p><b>{'Película' if media_type == 'movie' else 'Serie'}</b> · Lista Continua viendo</p>"
                f"<p>{overview or 'Sin sinopsis disponible.'}</p>"
            ),
        })
        if len(items) >= MAX_ITEMS:
            break
    return items

def make_index():
    links = "\\n".join(
        f'<li><a href="feeds/{slug}.xml">{platform["name"]} RSS</a></li>'
        for slug, platform in PLATFORMS.items()
    )
    links += "<li><a href=\"feeds/trending.xml\">Tendencias globales (series y películas) RSS</a></li>"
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

    # Catálogos de películas y series disponibles por suscripción en Colombia.
    movie_cache = {}
    tv_cache = {}
    for ids in provider_ids.values():
        movie_provider = ids["movie"]
        tv_provider = ids["tv"]
        if movie_provider and movie_provider not in movie_cache:
            movie_cache[movie_provider] = discover_catalog("movie", movie_provider)
        if tv_provider and tv_provider not in tv_cache:
            tv_cache[tv_provider] = discover_catalog("tv", tv_provider)

    # Trakt aporta fechas de emisión por episodio; TMDB confirma disponibilidad en Colombia.
    episodes = get_calendar_episodes()
    print(f"Episodios recientes de Trakt (ya emitidos): {len(episodes)}")

    Path("feeds").mkdir(exist_ok=True)
    for slug, platform in PLATFORMS.items():
        ids = provider_ids[slug]
        items = collect_platform(
            platform,
            ids["movie"],
            ids["tv"],
            movie_cache,
            tv_cache,
            episodes,
        )
        build_feed(slug, platform["name"], items)
        print(f"OK {slug}: {len(items)} títulos/episodios colombianos únicos")

    trending_items = collect_trending()
    build_feed("trending", "Tendencias globales", trending_items, feed_type="trending")
    print(f"OK trending: {len(trending_items)} películas y series en tendencia")

    personal_items = collect_personal_list()
    build_feed("continua-viendo", "Continua viendo", personal_items, feed_type="personal")
    print(f"OK continua-viendo: {len(personal_items)} elementos de la lista personal")

    Path("index.html").write_text(make_index(), encoding="utf-8")

if __name__ == "__main__":
    main()
