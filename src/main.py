"""Punto de entrada. La selección de títulos se mantiene conservadora."""
import os
from datetime import date, timedelta
from pathlib import Path
from config import PLATFORMS, MAX_ITEMS
from src.api import trakt_get, tmdb_get, APIError
from src.rss import build_feed

def trakt_candidates():
    # Trakt entrega IDs TMDB junto con los metadatos extendidos.
    # Se consultan películas y series en tendencia; la disponibilidad real
    # se valida después en TMDB por proveedor y territorio.
    movies = trakt_get("/movies/trending", {"limit": 100, "extended": "full"})
    shows = trakt_get("/shows/trending", {"limit": 100, "extended": "full"})
    out = []
    for row in movies:
        obj = row.get("movie", {})
        if obj.get("ids", {}).get("tmdb"):
            out.append(("movie", obj))
    for row in shows:
        obj = row.get("show", {})
        if obj.get("ids", {}).get("tmdb"):
            out.append(("tv", obj))
    return out

def tmdb_regions():
    data = tmdb_get("/watch/providers/regions", {"language": "es-CO"})
    return [x["iso_3166_1"] for x in data.get("results", []) if x.get("iso_3166_1")]

def provider_map(region):
    data = tmdb_get("/watch/providers/movie", {"watch_region": region, "language": "es-CO"})
    # Proveedor IDs se resuelven por región. No codificamos IDs fijos.
    return data.get("results", [])

def find_provider(providers, aliases):
    aliases = {x.casefold() for x in aliases}
    for p in providers:
        name = (p.get("provider_name") or "").casefold()
        if name in aliases:
            return p.get("provider_id")
    return None

def discover_for_region(media_type, region, provider_id):
    data = tmdb_get(f"/discover/{media_type}", {
        "watch_region": region,
        "with_watch_providers": provider_id,
        "with_watch_monetization_types": "flatrate",
        "sort_by": "primary_release_date.desc" if media_type == "movie" else "first_air_date.desc",
        "include_adult": "false",
        "language": "es-CO",
        "page": 1,
    })
    return data.get("results", [])

def release_date(obj, media_type):
    return obj.get("release_date" if media_type == "movie" else "first_air_date") or ""

def make_items(candidates, platform):
    # Join Trakt's catalog IDs with TMDB discover results. The first implementation
    # scans TMDB regions and only emits entries that also exist in Trakt candidates.
    candidate_by_tmdb = {}
    for kind, obj in candidates:
        candidate_by_tmdb[(kind, int(obj["ids"]["tmdb"]))] = obj

    found = {}
    regions = tmdb_regions()
    for region in regions:
        providers = provider_map(region)
        pid = find_provider(providers, platform["aliases"])
        if not pid:
            continue
        for kind in ("movie", "tv"):
            for item in discover_for_region(kind, region, pid):
                tmdb_id = item.get("id")
                original = candidate_by_tmdb.get((kind, int(tmdb_id or 0)))
                if not original:
                    continue
                released = release_date(item, kind)
                if not released or released > date.today().isoformat():
                    continue
                key = (kind, tmdb_id)
                entry = found.setdefault(key, {
                    "kind": kind, "data": item, "date": released, "regions": set()
                })
                entry["regions"].add(region)

    ordered = sorted(found.values(), key=lambda x: x["date"], reverse=True)
    result = []
    for entry in ordered[:MAX_ITEMS]:
        data = entry["data"]
        title = data.get("title") or data.get("name") or "Sin título"
        year = (entry["date"] or "")[:4]
        image_path = data.get("backdrop_path")
        image = f"https://image.tmdb.org/t/p/w1280{image_path}" if image_path else ""
        media_label = "Película" if entry["kind"] == "movie" else "Serie"
        overview = data.get("overview") or "Sin sinopsis disponible."
        regions_text = ", ".join(sorted(entry["regions"]))
        result.append({
            "title": f"{title} ({year})",
            "url": f"https://www.themoviedb.org/{entry['kind']}/{data['id']}",
            "guid": f"tmdb-{entry['kind']}-{data['id']}",
            "date": entry["date"],
            "image": image,
            "description": f"<p><b>{media_label}</b> · {platform['name']}</p>"
                           f"<p>{overview}</p><p>Territorios detectados: {regions_text}</p>",
        })
    return result

def main():
    os.makedirs("feeds", exist_ok=True)
    candidates = trakt_candidates()
    for slug, platform in PLATFORMS.items():
        try:
            items = make_items(candidates, platform)
            build_feed(slug, platform["name"], items)
            print(f"{slug}: {len(items)} elementos")
        except APIError as exc:
            print(f"ERROR {slug}: {exc}")
            # No se genera un feed engañoso si falla la verificación.
            raise
    Path("index.html").write_text(make_index(), encoding="utf-8")

def make_index():
    links = "\n".join(
        f'<li><a href="feeds/{slug}.xml">{p["name"]} RSS</a></li>'
        for slug, p in PLATFORMS.items()
    )
    return ("<!doctype html><html lang='es'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Trakt Streaming RSS</title><h1>Trakt Streaming RSS</h1>"
            "<p>Feeds de películas y series disponibles en servicios de streaming.</p>"
            f"<ul>{links}</ul></html>")

if __name__ == "__main__":
    main()
