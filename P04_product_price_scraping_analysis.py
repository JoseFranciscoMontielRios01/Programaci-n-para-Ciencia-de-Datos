import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE = "https://books.toscrape.com"
LIST_URL = BASE + "/catalogue/page-{}.html"
OUTPUT_DIR = Path.home() / "Downloads" / "P04_product_prices"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (educational-scraping-project)"}
RATING_MAP = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


class ErrorEstricto(Exception):
    pass


class BloqueoCAPTCHA(ErrorEstricto):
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


def fetch(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.text


def parse_rating(card) -> tuple[int | None, str]:
    el = card.select_one("p.star-rating")
    if not el:
        return None, ""
    for cls in el.get("class", []):
        if cls in RATING_MAP:
            return RATING_MAP[cls], cls
    return None, ""


def parse_listing(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for card in soup.select("article.product_pod"):
        a = card.h3.a
        price = float(re.sub(r"[^0-9.]", "", card.select_one(".price_color").get_text(strip=True)))
        rating, label = parse_rating(card)
        items.append({
            "title": a["title"].strip(),
            "detail_url": urljoin(BASE + "/catalogue/", a["href"]),
            "price_gbp": price,
            "rating": rating,
            "rating_label": label,
            "availability_text": card.select_one(".availability").get_text(" ", strip=True),
        })
    return items


def parse_detail(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    crumbs = soup.select("ul.breadcrumb li")
    category = crumbs[-2].get_text(strip=True) if len(crumbs) >= 2 else ""
    table = {}
    for tr in soup.select("table tr"):
        th = tr.find("th")
        td = tr.find("td")
        if th and td:
            table[th.get_text(strip=True)] = td.get_text(" ", strip=True)

    avail_text = table.get("Availability", "")
    m = re.search(r"\((\d+)\s+available\)", avail_text)
    stock = int(m.group(1)) if m else 0
    reviews_raw = table.get("Number of reviews", "0")
    reviews = int(re.sub(r"[^0-9]", "", reviews_raw) or 0)
    return {
        "upc": table.get("UPC", ""),
        "category": category,
        "product_type": table.get("Product Type", ""),
        "stock": stock,
        "num_reviews": reviews,
        "availability_detail": avail_text,
    }


AMAZON_SAMPLE_URLS = [
    "https://www.amazon.com/dp/B09V3KXJPB",
    "https://www.amazon.com/dp/B08N5WRWNW",
    "https://www.amazon.com/dp/B07FZ8S74R",
]


def scrape_amazon_strict(max_products: int = 3) -> pd.DataFrame:
    headers = {**HEADERS, "Accept-Language": "en-US,en;q=0.9"}
    rows = []
    for url in AMAZON_SAMPLE_URLS[:max_products]:
        resp = requests.get(url, headers=headers, timeout=20)
        html = resp.text or ""
        low = html.lower()
        if resp.status_code in (403, 503) or "captcha" in low or "enter the characters you see below" in low:
            raise BloqueoCAPTCHA(f"CAPTCHA/bloqueo HTTP {resp.status_code} en Amazon")
        resp.raise_for_status()
        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.select_one("#productTitle")
        price_el = (soup.select_one("#corePriceDisplay_desktop_feature_div span.a-offscreen")
                    or soup.select_one("span.a-price .a-offscreen")
                    or soup.select_one("span.a-price-whole"))
        rating_el = soup.select_one("#acrPopover")
        avail_el = soup.select_one("div#availability span")
        if not title_el or not price_el:
            raise ErrorEstricto("Selectores Amazon no encontrados (posible SPA/bloqueo)")
        price_num = float(re.sub(r"[^0-9.]", "", price_el.get_text(strip=True)) or "nan")
        rating = None
        if rating_el and rating_el.get("title"):
            rm = re.search(r"([\d.]+)", rating_el["title"])
            rating = float(rm.group(1)) if rm else None
        rows.append({
            "title": title_el.get_text(strip=True), "detail_url": url,
            "price_gbp": price_num, "rating": rating, "rating_label": "",
            "availability_text": avail_el.get_text(strip=True) if avail_el else "",
            "upc": "", "category": "Amazon", "product_type": "",
            "stock": None, "num_reviews": None,
            "availability_detail": avail_el.get_text(strip=True) if avail_el else "",
        })
    if not rows:
        raise ErrorEstricto("Sin productos Amazon extraidos")
    return pd.DataFrame(rows)


def scrape_books_fallback(max_pages: int = 5, detail_first: int = 20, delay: float = 0.35) -> pd.DataFrame:
    rows: list[dict] = []
    for page in range(1, max_pages + 1):
        url = LIST_URL.format(page)
        print(f"Listado pagina {page}: {url}")
        rows.extend(parse_listing(fetch(url)))
        time.sleep(delay)

    print(f"\nEntrando al detalle de los primeros {detail_first} productos...")
    for i, row in enumerate(rows[:detail_first]):
        try:
            detail = parse_detail(fetch(row["detail_url"]))
        except Exception as e:
            print(f"  [AVISO] Detalle fallido ({row['title'][:40]}): {e}")
            detail = {"upc": "", "category": "", "product_type": "", "stock": None,
                      "num_reviews": None, "availability_detail": ""}
        row.update(detail)
        print(f"  {i+1:02d}. {row['title'][:50]} | cat={detail.get('category')} stock={detail.get('stock')} resenias={detail.get('num_reviews')}")
        time.sleep(delay)
    return pd.DataFrame(rows)


def obtener_datos() -> tuple[pd.DataFrame, str]:
    try:
        df = scrape_amazon_strict()
        registrar_modo("P04", "strict_gfg", f"Amazon OK ({len(df)} fichas)")
        return df, "strict_gfg"
    except (requests.RequestException, ErrorEstricto, BloqueoCAPTCHA, ValueError, TimeoutError) as e:
        registrar_modo("P04", "fallback", f"{type(e).__name__}: {e}")
        return scrape_books_fallback(), "fallback"


def analyze(df: pd.DataFrame, enriched: pd.DataFrame) -> None:
    print("\n=== Analisis por categoria (detalle enriquecido) ===")
    if not enriched.empty and "category" in enriched:
        grp = enriched.groupby("category").agg(
            n=("title", "count"), precio_medio=("price_gbp", "mean"),
            precio_std=("price_gbp", "std"), stock_total=("stock", "sum"),
        ).round(2)
        print(grp.to_string())
    print("\n=== Resumen general de precios ===")
    print(df["price_gbp"].describe().round(2).to_string())
    print(f"Correlacion precio-rating: {df[['price_gbp','rating']].dropna().corr().iloc[0,1]:.3f}")


def plot_chart(df: pd.DataFrame, enriched: pd.DataFrame) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    box_data = [g["price_gbp"].dropna().values for _, g in df.groupby("rating")]
    axes[0].boxplot(box_data, tick_labels=[str(int(x)) for x in sorted(df["rating"].dropna().unique())])
    axes[0].set_xlabel("Rating (estrellas)"); axes[0].set_ylabel("Precio GBP")
    axes[0].set_title("Boxplot de precios por rating")

    if not enriched.empty and enriched["category"].notna().any():
        means = enriched.groupby("category")["price_gbp"].mean().sort_values()
        axes[1].barh(means.index, means.values)
        axes[1].set_xlabel("Precio medio GBP"); axes[1].set_title("Precio promedio por categoria")
    else:
        axes[1].text(0.5, 0.5, "Sin categorias en detalle", ha="center", va="center")
    fig.suptitle("P04 - Analisis de precios de productos")
    fig.tight_layout()
    out = OUTPUT_DIR / "p04_price_analysis.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    df, modo = obtener_datos()
    print(f"Modo de obtencion: {modo}")
    if df.empty:
        print("No se obtuvieron productos.")
        return
    enriched = df.dropna(subset=["upc"]).copy() if "upc" in df else df.head(0)
    analyze(df, enriched)

    listing_path = OUTPUT_DIR / "p04_product_prices.csv"
    detail_path = OUTPUT_DIR / "p04_products_detail.csv"
    df.to_csv(listing_path, index=False, encoding="utf-8")
    enriched.to_csv(detail_path, index=False, encoding="utf-8")
    print(f"\nCSV listado: {listing_path}\nCSV detalle (20): {detail_path}")
    plot_chart(df, enriched)


if __name__ == "__main__":
    main()