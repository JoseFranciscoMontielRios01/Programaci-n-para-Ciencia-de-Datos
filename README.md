# Programación-para-Ciencia-de-Datos
Portafolio de Web Scraping y Análisis de Datos

> Repositorio de práctica del curso **Ciencias de Datos con Python** (GeeksforGeeks).
> Implementación híbrida: **intento estricto fiel al tutorial de GFG** + **fallback reproducible** para garantizar que el análisis siempre se ejecute.

---

## Descripción

Este repositorio reúne **8 proyectos de web scraping y análisis de datos** basados en los tutoriales de [GeeksforGeeks – Data Science Tutorial](https://www.geeksforgeeks.org/data-science-tutorial/). Cada proyecto:

1. **Intenta primero** el flujo, las librerías y los selectores del tutorial original de GFG (`scrape_*_strict`).
2. **Conmuta a un fallback reproducible** si la fuente falla por bloqueo HTTP (`403/429/503`), CAPTCHA, SPA/JavaScript, `ImportError` o cambio de HTML (`scrape_*_fallback`).
3. **Ejecuta el mismo pipeline de limpieza, EDA y visualización** independientemente de la fuente, de modo que el valor analítico no depende del sitio scrapeado.
4. **Registra el motivo de la conmutación** en `output/pXX_fallback.log` y en consola.

---

## Fundamento teórico

La base matemática y estadística del portafolio sigue el bloque de **Maths for Data Science** de GeeksforGeeks:

🔗 **[https://www.geeksforgeeks.org/data-science/maths-for-data-science/](https://www.geeksforgeeks.org/data-science/maths-for-data-science/)**

Cubre álgebra lineal, cálculo, probabilidad, estadística descriptiva e inferencial, distribuciones, pruebas de hipótesis, Bayes y más. Esa teoría se aplica en el análisis (EDA) de cada uno de los 8 proyectos.

---

## Proyectos incluidos

| # | Proyecto | Fuente estricta (GFG) | Fallback | Tutorial de GeeksforGeeks |
|---|----------|----------------------|----------|---------------------------|
| **P01** | Quote Guessing Game | `quotes.toscrape.com` | Dataset local de 12 citas | [Ver tutorial](https://www.geeksforgeeks.org/python/quote-guessing-game-using-web-scraping-in-python/) |
| **P02** | Wikipedia — texto y tablas | `en.wikipedia.org/wiki/Data_science` (HTML) | API oficial `action=parse` | [Ver tutorial](https://www.geeksforgeeks.org/python/web-scraping-from-wikipedia-using-python-a-complete-guide/) |
| **P03** | IMDb — Top 250 | `imdb.com/chart/top/` | Dataset de 35 películas | [Ver tutorial](https://www.geeksforgeeks.org/python/scrape-imdb-movie-rating-using-python/) |
| **P04** | Amazon — ficha de producto | Fichas `amazon.com/dp/...` | `books.toscrape.com` | [Ver tutorial](https://www.geeksforgeeks.org/scraping-amazon-product-information-using-beautiful-soup/) |
| **P05** | Noticias RSS | `feedparser` + `newspaper3k` | `requests` + `BeautifulSoup` | [Ver tutorial](https://www.geeksforgeeks.org/python/automatic-news-scraping-with-python-newspaper-and-feedparser/) |
| **P06** | Portal de empleo | `indeed.com/jobs` | API de RemoteOK | [Ver tutorial](https://www.geeksforgeeks.org/python/scraping-indeed-job-data-using-python/) |
| **P07** | Canal de YouTube | API v3 → Selenium headless | Feed RSS del canal | [Ver tutorial](https://www.geeksforgeeks.org/data-analysis/youtube-data-scraping-preprocessing-and-analysis-using-python/) |
| **P08** | Precios de acciones | `groww.in/us-stocks/{slug}` | Yahoo Finance chart API | [Ver tutorial](https://www.geeksforgeeks.org/python/web-scraping-for-stock-prices-in-python/) |

---

## Arquitectura híbrida

Cada script sigue este patrón de tres capas:

```python
def scrape_<fuente>_strict(...):
    """Intento fiel al tutorial de GFG. Lanza excepción si falla."""
    ...

def scrape_<fuente>_fallback(...):
    """Fuente reproducible y estable. Documentada."""
    ...

def obtener_datos(...):
    try:
        return scrape_<fuente>_strict(...), "strict_gfg"
    except (Bloqueo, Timeout, SelectorError, APIKeyError, ImportError) as e:
        print(f"[FALLBACK] GFG estricto falló: {e}. Usando fuente estable.")
        return scrape_<fuente>_fallback(...), "fallback"
```

Notas de diseño:

- Las dependencias opcionales (`newspaper3k`, `selenium`, `google-api-python-client`) se **importan dentro de las funciones** (import diferido): si no están instaladas, el script no falla al arrancar y conmuta al fallback.
- **P01** respeta los flags `--demo`, `--play` y `--no-game`, y detecta la terminal con `sys.stdin.isatty()`: en ejecución por lote (sin terminal interactiva) cae automáticamente a modo demo y nunca se congela esperando entrada.
- **P07** con Selenium usa modo headless aislado (`--headless=new`, `--no-sandbox`, `--disable-dev-shm-usage`) y cierra el driver con `driver.quit()` en un bloque `finally`.
- Todos los gráficos usan el backend `Agg` de Matplotlib (`matplotlib.use("Agg")` antes de importar `pyplot`), por lo que se guardan en `output/` sin bloquear la ejecución por consola.

---

## Instalación

Requiere **Python 3.12**.

```powershell
py -m pip install -r requirements.txt
```

Las dependencias opcionales de P07 (`selenium`, `google-api-python-client`) están comentadas en `requirements.txt` porque se importan dinámicamente; descoméntalas solo si quieres probar esas rutas estrictas.

---

## Ejecución

Ejecuta cada script desde la raíz del repositorio. Cada proyecto crea su carpeta `output/` con los CSV/TXT/PNG y el log de modo (`pXX_fallback.log`).

```powershell
# P01 — juego de citas (demo automática en lote; --play para jugar en terminal)
py P01_quote_scraping.py --demo

# P02 — Wikipedia: texto, tabla y NLP
py P02_wikipedia_scraping_cleaning.py

# P03 — IMDb Top 250 (con fallback reproducible ante bloqueo)
py P03_movie_reviews_scraping_analysis.py

# P04 — producto: estricto Amazon → fallback books.toscrape.com
py P04_product_price_scraping_analysis.py

# P05 — noticias: feedparser + newspaper3k → fallback BeautifulSoup
py P05_news_scraping_analysis.py

# P06 — empleo: estricto Indeed → fallback RemoteOK (filtros CLI)
py P06_job_portal_scraping.py --role data --location worldwide

# P07 — YouTube: API v3 (si defines YOUTUBE_API_KEY) → Selenium → RSS
# $env:YOUTUBE_API_KEY = "tu_clave"
py P07_youtube_channel_scraping.py

# P08 — acciones: estricto Groww → Yahoo Finance (1 mes, diario)
py P08_realtime_stock_price.py
```

> El motivo exacto por el que un proyecto corrió en modo `strict_gfg` o en `fallback` queda registrado en `output/p01_fallback.log` … `output/p08_fallback.log`.

---

## Salidas por proyecto

| Proyecto | Archivos principales en `output/` |
|---|---|
| P01 | `p01_quotes.csv`, `p01_top_authors.png` |
| P02 | `p02_wikipedia_table.csv`, `p02_wikipedia_raw.txt`, `p02_wikipedia_clean.txt`, `p02_word_freq.png` |
| P03 | `p03_imdb_movies.csv`, `p03_imdb_analysis.png` |
| P04 | `p04_product_prices.csv`, `p04_products_detail.csv`, `p04_price_analysis.png` |
| P05 | `p05_news.csv`, `p05_news_eda.png` |
| P06 | `p06_jobs.csv`, `p06_jobs_skills.png` |
| P07 | `p07_youtube_videos.csv`, `p07_youtube_eda.png` |
| P08 | `p08_stock_latest.csv`, `p08_stock_month_series.csv`, `p08_stock_history.csv`, `p08_stock_performance.png` |

---

## Estructura del repositorio

```text
.
├── P01_quote_scraping.py
├── P02_wikipedia_scraping_cleaning.py
├── P03_movie_reviews_scraping_analysis.py
├── P04_product_price_scraping_analysis.py
├── P05_news_scraping_analysis.py
├── P06_job_portal_scraping.py
├── P07_youtube_channel_scraping.py
├── P08_realtime_stock_price.py
├── requirements.txt
├── README.md
└── .gitignore
```

La carpeta `output/` (resultados, gráficos y logs) está ignorada por Git mediante `.gitignore`, junto con cachés (`__pycache__/`), entornos virtuales, archivos `.env`/`.log` y documentos `.docx`.

---

## Limitaciones honestas

- **IMDb (P03)** suele responder `202/403` a bots: el fallback de 35 películas permite auditar todo el EDA, pero no es un scrape en vivo.
- **Amazon (P04)** bloquea con CAPTCHA: el fallback con `books.toscrape.com` reproduce la ficha (UPC, categoría, stock, reseñas) en un entorno estable.
- **newspaper3k (P05)** puede fallar por recursos NLTK o por el sitio: en ese caso se extrae el artículo con BeautifulSoup (párrafos y metadatos).
- **Indeed (P06)** protege con Cloudflare (`403`): el fallback usa la API pública de RemoteOK, con sesgo tech/remoto y salarios escasos.
- **YouTube (P07)** sin `YOUTUBE_API_KEY` ni Selenium instalado usa el RSS oficial (~15 vídeos recientes, sin likes/comentarios).
- **Groww (P08)** es una SPA React: si no renderiza precios, el fallback Yahoo Finance alimenta los indicadores (retorno mensual, volatilidad, SMA-7, base 100); market cap y PE no los expone ese endpoint (N/A).
