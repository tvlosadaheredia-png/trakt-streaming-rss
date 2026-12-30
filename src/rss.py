"""Generación RSS 2.0."""
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from pathlib import Path
from html import escape

BASE_URL = "https://tvlosadaheredia-png.github.io/trakt-streaming-rss"

def build_feed(slug, platform, items, feed_type="releases"):
    rss = Element("rss", {"version": "2.0"})
    channel = SubElement(rss, "channel")
    suffix = "– Tendencias globales" if feed_type == "trending" else "– Lista personal" if feed_type == "personal" else "– Estrenos en streaming"
    SubElement(channel, "title").text = f"{platform} {suffix}"
    SubElement(channel, "link").text = f"{BASE_URL}/feeds/{slug}.xml"
    description = (
        "Películas y series en tendencia semanal a nivel global, sin filtrar por servicio de streaming."
        if feed_type == "trending" else
        f"Películas y series estrenadas disponibles en {platform}. "
        "Disponibilidad agregada de los territorios catalogados por TMDB."
    )
    SubElement(channel, "description").text = description
    SubElement(channel, "language").text = "es-CO"
    SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))
    for item in items:
        node = SubElement(channel, "item")
        SubElement(node, "title").text = item["title"]
        SubElement(node, "link").text = item["url"]
        SubElement(node, "guid", {"isPermaLink": "false"}).text = item["guid"]
        SubElement(node, "description").text = item["description"]
        if item.get("date"):
            try:
                dt = datetime.fromisoformat(item["date"])
                SubElement(node, "pubDate").text = format_datetime(
                    dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
                )
            except ValueError:
                pass
        if item.get("image"):
            SubElement(node, "enclosure", {
                "url": item["image"], "type": "image/jpeg", "length": "0"
            })
    raw = tostring(rss, encoding="utf-8")
    pretty = minidom.parseString(raw).toprettyxml(indent="  ", encoding="utf-8")
    Path("feeds").mkdir(exist_ok=True)
    Path("feeds", f"{slug}.xml").write_bytes(pretty)
