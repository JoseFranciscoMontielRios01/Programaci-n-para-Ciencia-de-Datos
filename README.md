# Programacion-para-Ciencia-de-Datos

# Portafolio de Web Scraping y Análisis de Datos

> Repositorio de práctica del curso **Ciencias de Datos con Python** (GeeksforGeeks).
> Implementación híbrida: **intento estricto fiel al tutorial de GFG** + **fallback reproducible** para garantizar que el análisis siempre se ejecute.

---

## Descripción

Este repositorio reúne **8 proyectos de web scraping y análisis de datos** basados en los tutoriales de [GeeksforGeeks – Data Science Tutorial](https://www.geeksforgeeks.org/data-science-tutorial/). Cada proyecto:

1. **Intenta primero** el flujo, las librerías y los selectores del tutorial original de GFG (`scrape_*_strict`).
2. **Conmuta a un fallback reproducible** si la fuente falla por bloqueo HTTP (`403/429/503`), CAPTCHA, SPA/JavaScript, `ImportError` o cambio de HTML (`scrape_*_fallback`).
3. **Ejecuta el mismo pipeline de limpieza, EDA y visualización** independientemente de la fuente, de modo que el valor analítico no depende del sitio scrapeado.
4. **Registra el motivo de la conmutación** en `output/pXX_fallback.log` y en consola.

Además, el repositorio incluye un **documento Word (`registro_avance_ciencia_datos_python.docx`)** con teoría completa de ciencia de datos (secciones 1–34) y un **Anexo B** con la documentación técnica detallada de cada proyecto (tutorial de referencia, método estricto, fallback, herramientas usadas y por qué, selectores, manejo de errores, salidas y limitaciones honestas).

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
