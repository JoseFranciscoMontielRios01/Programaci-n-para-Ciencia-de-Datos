import argparse
import csv
import random
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://quotes.toscrape.com"
OUTPUT_DIR = Path.home() / "Downloads" / "P01_quote_scraping"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (educational-scraping-project)"}


class ErrorEstricto(Exception):
    pass


def registrar_modo(proyecto: str, modo: str, motivo: str) -> None:
    msg = f"[{modo}] {proyecto}: {motivo}"
    print(f"[MODO] {msg}")
    if modo == "fallback":
        print(f"[FALLBACK] GFG estricto fallo: {motivo}. Usando fuente estable.")
    try:
        log_path = OUTPUT_DIR / f"{proyecto.lower()}_fallback.log"
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now(timezone.utc).isoformat()} | {modo} | {motivo}\n")
    except Exception:
        pass


@dataclass
class Quote:
    text: str
    author: str
    tags: str
    page: int
    author_url: str = ""
    born_date: str = ""
    born_location: str = ""


def fetch(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.text


def parse_quotes(html: str, page: int) -> list[Quote]:
    soup = BeautifulSoup(html, "html.parser")
    quotes: list[Quote] = []
    for q in soup.select("div.quote"):
        text = q.select_one("span.text").get_text(strip=True)
        author = q.select_one("small.author").get_text(strip=True)
        tags = ",".join(t.get_text(strip=True) for t in q.select("div.tags a.tag"))
        about = q.select_one("a[href^='/author/']")
        author_url = about.get("href", "") if about else ""
        quotes.append(Quote(text=text, author=author, tags=tags, page=page, author_url=author_url))
    return quotes


def scrape_quotes_toscrape_strict(max_pages: int = 10, delay: float = 0.5) -> list[Quote]:
    results: list[Quote] = []
    url, page = f"{BASE_URL}/", 1
    while url and page <= max_pages:
        print(f"Scrapeando pagina {page}: {url}")
        html = fetch(url)
        results.extend(parse_quotes(html, page))
        soup = BeautifulSoup(html, "html.parser")
        nxt = soup.select_one("li.next a")
        url = f"{BASE_URL}{nxt['href']}" if nxt else None
        page += 1
        time.sleep(delay)
    return results


def scrape_author_bio(author_url: str, cache: dict[str, tuple[str, str]] | None = None) -> tuple[str, str]:
    if not author_url:
        return "", ""
    if cache is not None and author_url in cache:
        return cache[author_url]
    full = author_url if author_url.startswith("http") else f"{BASE_URL}{author_url}"
    try:
        soup = BeautifulSoup(fetch(full), "html.parser")
        date_el = soup.select_one("span.author-born-date")
        loc_el = soup.select_one("span.author-born-location")
        loc_text = loc_el.get_text(strip=True) if loc_el else ""
        if loc_text.lower().startswith("in "):
            loc_text = loc_text[3:].strip()
        result = (date_el.get_text(strip=True) if date_el else "", loc_text)
    except Exception as e:
        print(f"  [AVISO] Bio no disponible para {full}: {e}")
        result = ("", "")
    if cache is not None:
        cache[author_url] = result
    return result


def enrich_with_bios(quotes: list[Quote], delay: float = 0.3) -> list[Quote]:
    cache: dict[str, tuple[str, str]] = {}
    for q in quotes:
        born_date, born_location = scrape_author_bio(q.author_url, cache)
        q.born_date, q.born_location = born_date, born_location
        time.sleep(delay)
    print(f"Biografias unicas consultadas: {len(cache)}")
    return quotes


def _hints_for(quote: Quote) -> list[str]:
    parts = quote.author.strip().split()
    first = parts[0] if parts else "?"
    last = parts[-1] if len(parts) > 1 else first
    born = f"{quote.born_date} en {quote.born_location}".strip(" en")
    return [
        f"Pista 1 (autor): nacio el {born or 'N/D'}.",
        f"Pista 2 (nombre): su primer nombre empieza con '{first[0].upper()}'.",
        f"Pista 3 (apellido): su apellido empieza con '{last[0].upper()}'.",
    ]


def play_guessing_game(quotes: list[Quote], max_attempts: int = 4, interactive: bool | None = None) -> None:
    if not quotes:
        print("No hay citas para jugar.")
        return
    if interactive is None:
        interactive = sys.stdin.isatty()
    target = random.choice(quotes)
    hints = _hints_for(target)
    answer = target.author.strip().lower()
    print("\n=== Quote Guessing Game ===")
    print(f"Cita: {target.text}")
    if not interactive:
        print("(modo demo automatico: se muestran pistas y la respuesta)")
        demo_guesses = ["", "", "", target.author]
        for i in range(max_attempts):
            guess = demo_guesses[i]
            if guess.strip().lower() == answer:
                print(f"Intento {i+1}: '{guess}' -> CORRECTO")
                break
            print(f"Intento {i+1}: (sin respuesta en demo)")
            if i < len(hints):
                print(f"  {hints[i]}")
        print(f"Respuesta: {target.author}")
        return
    for attempt in range(1, max_attempts + 1):
        guess = input(f"Intento {attempt}/{max_attempts}. Quien dijo esto? ").strip()
        if guess.lower() == answer:
            print(f"Correcto en el intento {attempt}. Era {target.author}.")
            return
        print("Incorrecto.")
        if attempt <= len(hints):
            print(hints[attempt - 1])
    print(f"Sin aciertos. La respuesta era: {target.author}")


def scrape_quotes_local_fallback() -> list[Quote]:
    data = [
        ("The world as we have created it is a process of our thinking.", "Albert Einstein", "March 14, 1879", "Ulm, Germany"),
        ("Life is what happens when you're busy making other plans.", "John Lennon", "October 09, 1940", "Liverpool, England"),
        ("To love at all is to be vulnerable.", "C.S. Lewis", "November 29, 1898", "Belfast, Ireland"),
        ("There is no friend as loyal as a book.", "Ernest Hemingway", "July 21, 1899", "Oak Park, Illinois"),
        ("Imagination is more important than knowledge.", "Albert Einstein", "March 14, 1879", "Ulm, Germany"),
        ("I declare after all there is no enjoyment like reading!", "Jane Austen", "December 16, 1775", "Steventon, England"),
        ("It is never too late to be what you might have been.", "George Eliot", "November 22, 1819", "Nuneaton, England"),
        ("You have to write the book that wants to be written.", "Madeleine LEngle", "November 29, 1918", "New York City, New York"),
        ("A reader lives a thousand lives before he dies.", "George R.R. Martin", "September 20, 1948", "Bayonne, New Jersey"),
        ("Until you know what you want to write about you can't know how you will write.", "Annie Dillard", "April 30, 1945", "Pittsburgh, Pennsylvania"),
        ("Words are the most powerful drug used by mankind.", "Rudyard Kipling", "December 30, 1865", "Bombay, India"),
        ("The question isn't who is going to let me; it's who is going to stop me.", "Ayn Rand", "February 02, 1905", "St. Petersburg, Russia"),
    ]
    return [Quote(text=t, author=a, tags="fallback", page=0, author_url="", born_date=d, born_location=loc)
            for t, a, d, loc in data]


def obtener_datos(max_pages: int = 10) -> tuple[list[Quote], str]:
    try:
        quotes = scrape_quotes_toscrape_strict(max_pages=max_pages)
        if not quotes:
            raise ErrorEstricto("Sin citas extraidas de quotes.toscrape.com")
        registrar_modo("P01", "strict_gfg", "quotes.toscrape.com + BS OK")
        return quotes, "strict_gfg"
    except (requests.RequestException, ErrorEstricto, ValueError, TimeoutError) as e:
        registrar_modo("P01", "fallback", f"{type(e).__name__}: {e}")
        return scrape_quotes_local_fallback(), "fallback"


def save_csv(quotes: Iterable[Quote], filename: str) -> Path:
    path = OUTPUT_DIR / filename
    fields = ["text", "author", "tags", "page", "author_url", "born_date", "born_location"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for q in quotes:
            w.writerow({k: getattr(q, k) for k in fields})
    return path


def analyze_and_plot(quotes: list[Quote]) -> Path:
    df = pd.DataFrame([asdict(q) for q in quotes])
    df["text_len"] = df["text"].str.len()
    print("\n=== Analisis ===")
    print(f"Total citas: {len(df)} | Longitud media: {df['text_len'].mean():.1f}")
    print(df["author"].value_counts().head(10).to_string())

    top10 = df["author"].value_counts().head(10).sort_values()
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(top10.index, top10.values)
    ax.set_xlabel("Numero de citas")
    ax.set_ylabel("Autor")
    ax.set_title("P01 - Top 10 autores mas citados (quotes.toscrape.com)")
    for i, v in enumerate(top10.values):
        ax.text(v + 0.1, i, str(v), va="center")
    fig.tight_layout()
    out = OUTPUT_DIR / "p01_top_authors.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="P01 Quote scraping + guessing game")
    ap.add_argument("--demo", action="store_true", help="juego en modo demo automatico")
    ap.add_argument("--play", action="store_true", help="forzar modo interactivo")
    ap.add_argument("--no-game", action="store_true", help="no ejecutar el juego")
    args = ap.parse_args()

    quotes, modo = obtener_datos(max_pages=10)
    print(f"Modo de obtencion: {modo}")
    if modo == "strict_gfg":
        quotes = enrich_with_bios(quotes)
    print(f"\nTotal citas: {len(quotes)}")
    csv_path = save_csv(quotes, "p01_quotes.csv")
    print(f"CSV guardado en: {csv_path}")
    analyze_and_plot(quotes)

    if not args.no_game:
        interactive = True if args.play else (False if args.demo else None)
        play_guessing_game(quotes, interactive=interactive)


if __name__ == "__main__":
    main()