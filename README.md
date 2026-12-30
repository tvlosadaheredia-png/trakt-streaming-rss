# Trakt Streaming RSS

Genera siete feeds RSS 2.0 combinados (películas y series) para Netflix, Max, Disney+, Prime Video, Apple TV+, Paramount+ y Crunchyroll.

## Configuración

En **Settings → Secrets and variables → Actions** crea:
- `TRAKT_CLIENT_ID`: Client ID de tu aplicación Trakt.
- `TMDB_API_KEY`: API key v3 de TMDB.

Activa GitHub Pages desde **Settings → Pages → Deploy from a branch → main / root**.

## Feeds

Cuando se ejecute el workflow, los feeds se publicarán en `feeds/` y el índice en `index.html`.

## Alcance y disponibilidad

El proyecto usa Trakt para identificar títulos y TMDB para metadatos, imágenes horizontales y disponibilidad por proveedor. La cobertura global depende de los países y proveedores que TMDB tenga catalogados; no debe interpretarse como garantía de disponibilidad en cada país. Los IDs de proveedores se resuelven por región, no se asumen universales.

## Desarrollo local

```bash
python -m pip install -r requirements.txt
export TRAKT_CLIENT_ID="..."
export TMDB_API_KEY="..."
python -m src.main
```

Actualización automática cada 12 horas mediante GitHub Actions.
