import io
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

OUTPUT_DIR = Path.home() / "Downloads" / "P02_wikipedia_scraping"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (educational-scraping-project)"}
API_URL = "https://{lang}.wikipedia.org/w/api.php"


class ErrorEstricto(Exception):
    pass


class BloqueoHTTP(ErrorEstricto):
    pass


class SelectorError(ErrorEstricto):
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

STOPWORDS = {
    "the","and","of","to","in","a","is","for","that","with","as","on","are","by","it",
    "be","or","an","from","this","which","can","was","has","have","also","its","their",
    "at","they","these","such","used","using","data","one","other","more","may","were",
    "de","la","el","en","y","que","los","las","un","una","por","con","para","se","es",
}


def fetch_wikipedia_html_fallback_api(title: str, lang: str = "en") -> str:
    params = {"action": "parse", "page": title, "prop": "text", "format": "json",
              "formatversion": 2, "redirects": 1}
    resp = requests.get(API_URL.format(lang=lang), params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise ValueError(f"Error API Wikipedia: {data['error'].get('info')}")
    return data["parse"]["text"]


def scrape_wikipedia_strict(title: str = "Data science") -> str:
    url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
    resp = requests.get(url, headers={**HEADERS, "Accept-Language": "en"}, timeout=25)
    if resp.status_code in (403, 429, 503):
        raise BloqueoHTTP(f"HTTP {resp.status_code} en {url}")
    resp.raise_for_status()
    html = resp.text
    if "mw-content-text" not in html and len(html) < 5000:
        raise SelectorError("HTML sin estructura mw-content-text (posible SPA/bloqueo)")
    soup = BeautifulSoup(html, "html.parser")
    if not soup.find_all("p"):
        raise SelectorError("Sin parrafos <p> en la pagina estricta")
    return html


def scrape_wikipedia_fallback(title: str = "Data science") -> str:
    return fetch_wikipedia_html_fallback_api(title, lang="en")


def obtener_datos(title: str = "Data science") -> tuple[str, str]:
    try:
        html = scrape_wikipedia_strict(title)
        registrar_modo("P02", "strict_gfg", "GET /wiki/Data_science + html.parser OK")
        return html, "strict_gfg"
    except (requests.RequestException, ErrorEstricto, ValueError, SelectorError, BloqueoHTTP) as e:
        registrar_modo("P02", "fallback", f"{type(e).__name__}: {e}")
        return scrape_wikipedia_fallback(title), "fallback"


def extract_tables(html: str) -> list[pd.DataFrame]:
    soup = BeautifulSoup(html, "html.parser")
    tables: list[pd.DataFrame] = []
    for tbl in soup.find_all("table", class_="wikitable"):
        try:
            dfs = pd.read_html(io.StringIO(str(tbl)))
            for df in dfs:
                if not df.empty and df.shape[1] >= 2:
                    tables.append(df)
        except Exception as e:
            print(f"  [AVISO] No se pudo parsear una wikitable: {e}")
    if not tables:
        for tbl in soup.find_all("table"):
            try:
                for df in pd.read_html(io.StringIO(str(tbl))):
                    if not df.empty and df.shape[1] >= 2:
                        tables.append(df)
            except Exception:
                continue
    return tables


def extract_article_text(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    for selector in ["style", "script", "noscript", ".reflist", ".reference",
                     ".navbox", ".toc", ".mw-editsection", ".mw-heading", ".hatnote",
                     "sup.reference", "span.mw-cite-backlink"]:
        for tag in soup.select(selector):
            tag.decompose()
    paragraphs = []
    for p in soup.find_all(["p", "h2", "h3", "li"]):
        text = p.get_text(" ", strip=True)
        if text and len(text) > 20:
            paragraphs.append(text)
    return {"paragraphs": paragraphs}


def clean_text(text: str) -> str:
    text = re.sub(r"\[[^\]]+\]", "", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return text.strip()


def stem(word: str) -> str:
    for suf in ("ingly", "edly", "ing", "edly", "ed", "ies", "es", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[: -len(suf)] + ("y" if suf == "ies" else "")
    return word


def tokenize(text: str) -> list[str]:
    words = re.findall(r"\b[a-záéíóúñü][a-záéíóúñü']*\b", text.lower())
    return [stem(w) for w in words if len(w) > 3 and w not in STOPWORDS]


def ngrams(tokens: list[str], n: int = 2) -> Counter:
    return Counter(tuple(tokens[i:i+n]) for i in range(len(tokens) - n + 1) if n > 1)


def summarize(cleaned: str) -> dict:
    tokens = tokenize(cleaned)
    word_freq = Counter(tokens)
    bigrams = Counter()
    for i in range(len(tokens) - 1):
        bigrams[(tokens[i], tokens[i+1])] += 1
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    return {
        "tokens": tokens,
        "word_freq": word_freq,
        "bigrams": bigrams,
        "sentences": len(sentences),
        "top_words": word_freq.most_common(15),
        "top_bigrams": [(" ".join(bg), c) for bg, c in bigrams.most_common(15)],
    }


def plot_word_freq(summary: dict) -> Path:
    labels = [w for w, _ in summary["top_words"]][::-1]
    counts = [c for _, c in summary["top_words"]][::-1]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(labels, counts)
    ax.set_xlabel("Frecuencia")
    ax.set_title("P02 - Top 15 palabras (Wikipedia: Data science)")
    fig.tight_layout()
    out = OUTPUT_DIR / "p02_word_freq.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    title = "Data science"
    print(f"Descargando articulo de Wikipedia: {title}")
    html, modo = obtener_datos(title)
    print(f"Modo de obtencion: {modo}")

    tables = extract_tables(html)
    print(f"Wikitables parseadas como DataFrame: {len(tables)}")
    if tables:
        main_table = max(tables, key=lambda d: d.size)
        table_path = OUTPUT_DIR / "p02_wikipedia_table.csv"
        main_table.to_csv(table_path, index=False, encoding="utf-8")
        print(f"Tabla principal ({main_table.shape}) guardada en: {table_path}")
        print(main_table.head(3).to_string(max_cols=4))

    article = extract_article_text(html)
    raw_text = "\n\n".join(article["paragraphs"])
    cleaned = clean_text(raw_text)
    summary = summarize(cleaned)

    (OUTPUT_DIR / "p02_wikipedia_raw.txt").write_text(raw_text, encoding="utf-8")
    (OUTPUT_DIR / "p02_wikipedia_clean.txt").write_text(cleaned, encoding="utf-8")

    print(f"\nParrafos: {len(article['paragraphs'])} | Tokens NLP: {len(summary['tokens'])}")
    print(f"Oraciones: {summary['sentences']}")
    print("Top 15 palabras:")
    for w, c in summary["top_words"]:
        print(f"  - {w}: {c}")
    print("Top 10 bigramas:")
    for bg, c in summary["top_bigrams"][:10]:
        print(f"  - {bg}: {c}")
    plot_word_freq(summary)


if __name__ == "__main__":
    main()