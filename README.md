# Trakt Streaming RSS

Genera siete feeds RSS 2.0 por servicio, un feed global de tendencias y un feed de la lista pública personal «Seguir viendo» de Trakt.

## Configuración

En **Settings → Secrets and variables → Actions** crea:
- `TRAKT_CLIENT_ID`: Client ID de tu aplicación Trakt.
- `TMDB_API_KEY`: API key v3 de TMDB.

Activa GitHub Pages desde **Settings → Pages → Deploy from a branch → main / root**.

## Feeds

Cuando se ejecute el workflow, los feeds se publicarán en `feeds/` y el índice en `index.html`.\n\n- `feeds/trending.xml`: tendencias globales semanales de películas y series según TMDB, sin filtrar por servicio. Solo incluye títulos ya estrenados/emitidos y hasta 30 elementos.\n- Se prioriza el backdrop horizontal; el póster solo se usa si no existe backdrop.

## Región y contenido

- La disponibilidad se comprueba exclusivamente para Colombia (CO) mediante los proveedores de streaming de TMDB.
- Las películas se obtienen del catálogo colombiano de cada proveedor, recorriendo varias páginas de resultados.
- Las series se representan mediante episodios ya emitidos obtenidos del calendario global de Trakt; cada serie/episodio se incluye únicamente si TMDB confirma que la serie está disponible por suscripción (`flatrate`) en Colombia para esa plataforma.
- Se incluyen hasta 30 elementos por plataforma, ordenados por fecha de emisión/estreno y sin GUID duplicados.
- La actualización automática se ejecuta cada hora, al minuto 17.

La disponibilidad depende de la cobertura y actualización de datos de TMDB/JustWatch. La fecha de emisión del episodio procede de Trakt y puede estar expresada originalmente en UTC.

## Desarrollo local

```bash
python -m pip install -r requirements.txt
export TRAKT_CLIENT_ID="..."
export TMDB_API_KEY="..."
python -m src.main
```
