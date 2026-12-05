import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from bs4 import BeautifulSoup

OUTPUT_DIR = Path.home() / "Downloads" / "P05_news_scraping"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (educational-scraping-project)"}

FEEDS = {
    "BBC News": "https://feeds.bbci.co.uk/news/rss.xml",
    "BBC Technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "Yahoo World": "https://news.yahoo.com/rss/world",
}
POSITIVE = {"good", "great", "success", "win", "growth", "hope", "breakthrough", "progress", "happy", "surge"}
NEGATIVE = {"bad", "crisis", "war", "death", "die", "kill", "attack", "fall", "risk", "threat", "extinction", "accuse"}


class ErrorEstricto(Exception):
    pass


def registrar_modo(proyecto: str, modo: str, motivo: str) -> None:
    print(f"[MODO] [{modo}] {proyecto}: {motivo}")
    if modo == "fallback":
        print(f"[FALLBACK] GFG estricto fallo: {motivo}. Usando fuente estable.")
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with (OUTPUT_DIR / f"{proyecto.lower()}_fallback.log").open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now(timezone.utc).isoformat()} | {modo} | {motivo}\n")
    except Exception:
        pass


def scrape_feedparser_strict() -> list[dict]:
    import feedparser
    items: list[dict] = []
    for name, url in FEEDS.items():
        print(f"Feed (feedparser estricto): {name}")
        parsed = feedparser.parse(url)
        for e in parsed.entries:
            items.append({
                "source": name,
                "title": (e.get("title") or "").strip(),
                "link": (e.get("link") or "").strip(),
                "published": e.get("published", ""),
                "description": re.sub(r"<[^>]+>", " ", e.get("summary", "") or "").strip(),
                "authors": "", "keywords": "", "publish_date_article": "",
                "body_text": "", "body_source": "",
            })
        print(f"  Entradas: {len(parsed.entries)}")
    if not items:
        raise ErrorEstricto("feedparser no devolvio entradas")
    return items


def scrape_newspaper_article_strict(url: str) -> dict:
    import newspaper
    article = newspaper.Article(url, language="en")
    article.download()
    article.parse()
    article.nlp()
    text = (article.text or "").strip()
    if len(text) < 200:
        raise ErrorEstricto(f"newspaper devolvio texto corto ({len(text)} chars) para {url[:60]}")
    return {
        "body_text": text,
        "authors": ", ".join(article.authors or []),
        "keywords": ", ".join(article.keywords or []),
        "publish_date_article": str(article.publish_date or ""),
        "body_source": "newspaper3k_strict",
    }


def fallback_article_bs(url: str) -> dict:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for bad in soup.select("script, style, nav, footer, header, aside, form"):
            bad.decompose()
        container = soup.select_one("article") or soup.body or soup
        paras = [p.get_text(" ", strip=True) for p in container.find_all("p")]
        text = " ".join(p for p in paras if len(p) > 40)
        authors = ""
        m = soup.find("meta", attrs={"name": "author"})
        if m and m.get("content"):
            authors = m["content"].strip()
        keywords = ""
        kw = soup.find("meta", attrs={"name": "keywords"})
        if kw and kw.get("content"):
            keywords = kw["content"].strip()
        return {"body_text": text, "authors": authors, "keywords": keywords,
                "publish_date_article": "", "body_source": "beautifulsoup_fallback"}
    except Exception as e:
        print(f"    [AVISO] Fallback BS fallo en {url[:60]}: {e}")
        return {"body_text": "", "authors": "", "keywords": "",
                "publish_date_article": "", "body_source": "beautifulsoup_fallback"}


def scrape_rss_fallback_entries() -> list[dict]:
    items: list[dict] = []
    for name, url in FEEDS.items():
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.find_all("item"):
                def _t(tag):
                    el = item.find(tag)
                    return el.get_text(strip=True) if el else ""
                items.append({
                    "source": name, "title": _t("title"), "link": _t("link"),
                    "published": _t("pubdate"), "description": _t("description"),
                    "authors": "", "keywords": "", "publish_date_article": "",
                    "body_text": "", "body_source": "",
                })
        except Exception as e:
            print(f"  [AVISO] Fallback RSS {name}: {e}")
    return items


def obtener_datos(limit_articles: int = 12) -> tuple[pd.DataFrame, str]:
    try:
        items = scrape_feedparser_strict()
        feed_modo = "feedparser"
    except Exception as e:
        registrar_modo("P05", "fallback", f"feedparser estricto: {type(e).__name__}: {e}")
        items = scrape_rss_fallback_entries()
        feed_modo = "rss_bs_fallback"
        if not items:
            raise ErrorEstricto("Sin entradas ni con feedparser ni con fallback RSS")

    print(f"\nDescargando cuerpo completo de los primeros {limit_articles} articulos...")
    fallback_reasons: list[str] = []
    for row in items[:limit_articles]:
        print(f"  - {row['title'][:70]}")
        try:
            art = scrape_newspaper_article_strict(row["link"])
        except ImportError as e:
            fallback_reasons.append(f"ImportError newspaper3k: {e}")
            art = fallback_article_bs(row["link"])
        except Exception as e:
            fallback_reasons.append(f"newspaper: {type(e).__name__}: {str(e)[:100]}")
            art = fallback_article_bs(row["link"])
        row.update({k: art.get(k, row.get(k, "")) for k in
                    ("body_text", "authors", "keywords", "publish_date_article", "body_source")})

    df = pd.DataFrame(items)
    if fallback_reasons or feed_modo != "feedparser":
        motivo = "; ".join(dict.fromkeys(fallback_reasons)) or feed_modo
        registrar_modo("P05", "fallback", motivo[:300])
        return df, "fallback"
    registrar_modo("P05", "strict_gfg", "feedparser + newspaper3k OK en los articulos intentados")
    return df, "strict_gfg"


def basic_sentiment(text: str) -> str:
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    score = len(words & POSITIVE) - len(words & NEGATIVE)
    return "positive" if score > 0 else ("negative" if score < 0 else "neutral")


def main(limit_articles: int = 12) -> None:
    df, modo = obtener_datos(limit_articles=limit_articles)
    print(f"Modo de obtencion: {modo}")

    df["body_len_words"] = df["body_text"].fillna("").apply(lambda x: len(x.split()))
    df["sentiment"] = (df["description"].fillna("") + " " + df["body_text"].fillna("")).apply(basic_sentiment)
    df["published"] = pd.to_datetime(df["published"], errors="coerce", utc=True)

    out = OUTPUT_DIR / "p05_news.csv"
    df.to_csv(out, index=False, encoding="utf-8")

    print("\n=== Resumen ===")
    print(f"Total titulares: {len(df)} | Con cuerpo: {(df['body_len_words'] > 0).sum()}")
    print(df["source"].value_counts().to_string())
    if (df["body_len_words"] > 0).any():
        print(f"Longitud media articulo (palabras, con cuerpo): {df.loc[df['body_len_words'] > 0, 'body_len_words'].mean():.1f}")
    print(f"Sentimiento: {df['sentiment'].value_counts().to_dict()}")
    print(f"Fuentes de cuerpo: {df['body_source'].value_counts().to_dict()}")

    kw_counter: Counter = Counter()
    for kws in df["keywords"].fillna(""):
        for k in [x.strip().lower() for x in str(kws).split(",") if x.strip()]:
            kw_counter[k] += 1
    top_kw = kw_counter.most_common(10)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    src = df["source"].value_counts()
    axes[0].bar(src.index, src.values)
    axes[0].set_title("Noticias por fuente"); axes[0].tick_params(axis="x", rotation=20)
    if top_kw:
        axes[1].barh([k for k, _ in top_kw][::-1], [c for _, c in top_kw][::-1])
        axes[1].set_title("Top 10 palabras clave")
    else:
        axes[1].text(0.5, 0.5, "Sin keywords extraidas en esta corrida", ha="center")
    fig.suptitle("P05 - EDA de noticias (feedparser + newspaper/fallback)")
    fig.tight_layout()
    plot_out = OUTPUT_DIR / "p05_news_eda.png"
    fig.savefig(plot_out, dpi=150)
    plt.close(fig)
    print(f"\nCSV: {out}\nGrafico: {plot_out}")


if __name__ == "__main__":
    main()