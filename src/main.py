"""Construye feeds globales usando TMDB como fuente de disponibilidad.

Trakt aporta señales de tendencia, pero no se usa como filtro excluyente:
un título no debe desaparecer solo porque no esté entre los 100 más populares.
"""
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from config import PLATFORMS, MAX_ITEMS, LANGUAGE
from src.api import trakt_get, tmdb_get, APIError
from src.rss import build_feed

def normalize(value):
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())

def find_provider(providers, aliases):
    """Resuelve IDs desde el catálogo de TMDB; nunca codifica IDs de proveedor."""
    wanted = {normalize(alias) for alias in aliases}
    for provider in providers:
        name = normalize(provider.get("provider_name"))
        if name in wanted:
            return provider.get("provider_id")
    # Nombres comerciales pueden variar ligeramente entre países/catálogos.
    for provider in providers:
        name = normalize(provider.get("provider_name"))
        if any(alias and (alias in name or name in alias) for alias in wanted):
            return provider.get("provider_id")
    return None

def get_trakt_trends():
    """Devuelve puntuaciones de tendencia; falla de forma visible si Trakt no responde."""
    scores = {}
    for endpoint, kind, key in (
        ("/movies/trending", "movie", "movie"),
        ("/shows/trending", "tv", "show"),
    ):
        rows = trakt_get(endpoint, {"limit": 100, "extended": "full"})
        for position, row in enumerate(rows, start=1):
            media = row.get(key) or {}
            tmdb_id = (media.get("ids") or {}).get("tmdb")
            if tmdb_id:
                scores[(kind, int(tmdb_id))] = 101 - position
    return scores

def get_regions():
    data = tmdb_get("/watch/providers/regions", {"language": LANGUAGE})
    regions = sorted({
        row["iso_3166_1"] for row in data.get("results", [])
        if row.get("iso_3166_1")
    })
    if not regions:
        raise APIError("TMDB no devolvió regiones con disponibilidad de streaming.")
    return regions

def get_provider_catalog(media_type):
    data = tmdb_get(f"/watch/providers/{media_type}", {"language": LANGUAGE})
    return data.get("results", [])

def discover_region(media_type, region, provider_id):
    sort = "primary_release_date.desc" if media_type == "movie" else "first_air_date.desc"
    data = tmdb_get(f"/discover/{media_type}", {
        "watch_region": region,
        "with_watch_providers": str(provider_id),
        "with_watch_monetization_types": "flatrate",
        "sort_by": sort,
        "include_adult": "false",
        "language": LANGUAGE,
        "page": 1,
    })
    return data.get("results", [])

def local_today():
    """Fecha civil de Colombia; evita usar la fecha UTC del runner de GitHub."""
    return datetime.now(ZoneInfo("America/Bogota")).date()

def release_date(item, media_type):
    return item.get("release_date" if media_type == "movie" else "first_air_date") or ""

def collect_platform(platform, regions, catalogs, trends):
    found = {}
    for media_type in ("movie", "tv"):
        provider_id = find_provider(catalogs[media_type], platform["aliases"])
        if not provider_id:
            print(f"AVISO: proveedor {platform['name']} no aparece en catálogo TMDB para {media_type}.")
            continue
        for region in regions:
            for item in discover_region(media_type, region, provider_id):
                tmdb_id = item.get("id")
                released = release_date(item, media_type)
                # Evita próximos estrenos y registros sin fecha verificable.
                if not tmdb_id or not released or released > local_today().isoformat():
                    continue
                key = (media_type, int(tmdb_id))
                if key not in found:
                    found[key] = {
                        "kind": media_type,
                        "data": item,
                        "date": released,
                        "regions": set(),
                        "trend": trends.get(key, 0),
                    }
                found[key]["regions"].add(region)

    ordered = sorted(
        found.values(),
        key=lambda entry: (entry["date"], entry["trend"], entry["data"].get("popularity", 0)),
        reverse=True,
    )
    result = []
    for entry in ordered[:MAX_ITEMS]:
        item = entry["data"]
        kind = entry["kind"]
        title = item.get("title") or item.get("name") or "Sin título"
        year = entry["date"][:4]
        backdrop = item.get("backdrop_path")
        image = f"https://image.tmdb.org/t/p/w1280{backdrop}" if backdrop else ""
        label = "Película" if kind == "movie" else "Serie"
        overview = item.get("overview") or "Sin sinopsis disponible."
        regions_text = ", ".join(sorted(entry["regions"]))
        result.append({
            "title": f"{title} ({year})",
            "url": f"https://www.themoviedb.org/{kind}/{item['id']}",
            "guid": f"tmdb-{kind}-{item['id']}",
            "date": entry["date"],
            "image": image,
            "description": (
                f"<p><b>{label}</b> · {platform['name']}</p>"
                f"<p>{overview}</p>"
                f"<p>Disponible según TMDB en: {regions_text}</p>"
                "<p>Datos de disponibilidad: TMDB / JustWatch.</p>"
            ),
        })
    return result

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
        "<p>Películas y series estrenadas. Disponibilidad agregada de los territorios "
        "catalogados por TMDB; no implica disponibilidad en todos los países.</p>"
        f"<ul>{links}</ul>"
        "<small>Disponibilidad: TMDB / JustWatch.</small></body></html>"
    )

def main():
    if not os.environ.get("TRAKT_CLIENT_ID") or not os.environ.get("TMDB_API_KEY"):
        raise APIError("Faltan TRAKT_CLIENT_ID o TMDB_API_KEY en el entorno.")
    # Consultas de Trakt y catálogos TMDB se hacen una sola vez por ejecución.
    trends = get_trakt_trends()
    regions = get_regions()
    catalogs = {
        "movie": get_provider_catalog("movie"),
        "tv": get_provider_catalog("tv"),
    }
    print(f"Regiones TMDB consultadas: {len(regions)}")
    Path("feeds").mkdir(exist_ok=True)
    for slug, platform in PLATFORMS.items():
        items = collect_platform(platform, regions, catalogs, trends)
        build_feed(slug, platform["name"], items)
        print(f"OK {slug}: {len(items)} títulos únicos")
    Path("index.html").write_text(make_index(), encoding="utf-8")

if __name__ == "__main__":
    main()
