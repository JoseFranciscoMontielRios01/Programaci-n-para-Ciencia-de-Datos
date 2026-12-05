import re
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup

OUTPUT_DIR = Path.home() / "Downloads" / "P03_imdb_scraping"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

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


FALLBACK_MOVIES = [
    ("The Shawshank Redemption", 1994, 9.3, 2900000, 142, "Drama"),
    ("The Godfather", 1972, 9.2, 2000000, 175, "Crime"),
    ("The Dark Knight", 2008, 9.0, 2800000, 152, "Action"),
    ("The Godfather Part II", 1974, 9.0, 1300000, 202, "Crime"),
    ("12 Angry Men", 1957, 9.0, 900000, 96, "Drama"),
    ("Schindler's List", 1993, 8.9, 1500000, 195, "Drama"),
    ("The Lord of the Rings: The Return of the King", 2003, 8.9, 1900000, 201, "Adventure"),
    ("Pulp Fiction", 1994, 8.9, 2200000, 154, "Crime"),
    ("The Lord of the Rings: The Fellowship of the Ring", 2001, 8.8, 2000000, 178, "Adventure"),
    ("Fight Club", 1999, 8.8, 2300000, 139, "Drama"),
    ("Forrest Gump", 1994, 8.8, 2200000, 147, "Drama"),
    ("Inception", 2010, 8.8, 2500000, 148, "Sci-Fi"),
    ("The Lord of the Rings: The Two Towers", 2002, 8.7, 1800000, 179, "Adventure"),
    ("GoodFellas", 1990, 8.7, 1300000, 145, "Crime"),
    ("The Matrix", 1999, 8.7, 2100000, 136, "Sci-Fi"),
    ("Se7en", 1995, 8.6, 1800000, 127, "Thriller"),
    ("Interstellar", 2014, 8.7, 2100000, 169, "Sci-Fi"),
    ("Parasite", 2019, 8.5, 1100000, 132, "Thriller"),
    ("The Silence of the Lambs", 1991, 8.6, 1500000, 118, "Thriller"),
    ("Saving Private Ryan", 1998, 8.6, 1500000, 169, "War"),
    ("The Green Mile", 1999, 8.6, 1400000, 189, "Drama"),
    ("Spirited Away", 2001, 8.6, 900000, 125, "Animation"),
    ("Joker", 2019, 8.4, 1500000, 122, "Crime"),
    ("Whiplash", 2014, 8.5, 1000000, 106, "Drama"),
    ("The Pianist", 2002, 8.5, 900000, 150, "Drama"),
    ("Gladiator", 2000, 8.5, 1600000, 155, "Action"),
    ("The Departed", 2006, 8.5, 1400000, 151, "Crime"),
    ("Get Out", 2017, 7.8, 700000, 104, "Horror"),
    ("Dune: Part Two", 2024, 8.5, 600000, 166, "Sci-Fi"),
    ("Oppenheimer", 2023, 8.3, 1000000, 180, "Drama"),
    ("Everything Everywhere All at Once", 2022, 7.8, 600000, 139, "Sci-Fi"),
    ("Poor Things", 2023, 7.8, 400000, 141, "Comedy"),
    ("Barbie", 2023, 6.9, 700000, 114, "Comedy"),
    ("The Marvels", 2023, 5.5, 200000, 105, "Action"),
    ("Madame Web", 2024, 4.0, 120000, 116, "Action"),
]


def scrape_imdb_top250_strict(limit: int = 250) -> list[dict]:
    url = "https://www.imdb.com/chart/top/"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    if resp.status_code in (202, 403, 429):
        raise RuntimeError(f"IMDb bloqueo la peticion (HTTP {resp.status_code})")
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    movies = []
    for li in soup.select("li.ipc-metadata-list-summary-item")[:limit]:
        title_el = li.select_one("h3.ipc-title__text")
        if not title_el:
            continue
        raw = title_el.get_text(strip=True)
        m = re.match(r"\d+\.\s*(.+)", raw)
        title = m.group(1).strip() if m else raw
        meta_items = [s.get_text(strip=True) for s in li.select("span.cli-title-metadata-item")]
        meta_text = " ".join(meta_items)
        year_m = re.search(r"\b(19\d{2}|20\d{2})\b", meta_text)
        dur_m = re.search(r"(\d+)h\s*(\d+)m?", meta_text)
        duration_min = int(dur_m.group(1)) * 60 + int(dur_m.group(2)) if dur_m else None
        votes = None
        vm = re.search(r"\(([\d.]+)\s*([MK])\)", li.get_text(" ", strip=True))
        if vm:
            votes = int(float(vm.group(1)) * (1_000_000 if vm.group(2) == "M" else 1_000))
        rating_el = li.select_one(".ipc-rating-star--rating")
        rating = None
        if rating_el:
            try:
                rating = float(rating_el.get_text(strip=True).split()[0])
            except Exception:
                rating = None
        movies.append({
            "title": title,
            "year": int(year_m.group(1)) if year_m else None,
            "rating": rating,
            "votes": votes,
            "duration_min": duration_min,
            "genre": meta_items[-1] if len(meta_items) > 2 else "",
        })
    if len(movies) < 10:
        raise ValueError(f"Solo se extrajeron {len(movies)} peliculas (markup cambio)")
    return movies


def fallback_dataframe() -> pd.DataFrame:
    cols = ["title", "year", "rating", "votes", "duration_min", "genre"]
    return pd.DataFrame(FALLBACK_MOVIES, columns=cols)


def scrape_imdb_fallback() -> pd.DataFrame:
    return fallback_dataframe()


def obtener_datos() -> tuple[pd.DataFrame, str]:
    try:
        movies = scrape_imdb_top250_strict()
        df = pd.DataFrame(movies)
        if len(df) < 10:
            raise ErrorEstricto(f"Solo {len(df)} peliculas extraidas (<10)")
        registrar_modo("P03", "strict_gfg", f"IMDb Top250 OK ({len(df)} peliculas)")
        return df, "strict_gfg"
    except (requests.RequestException, RuntimeError, ValueError, ErrorEstricto, TimeoutError) as e:
        registrar_modo("P03", "fallback", f"{type(e).__name__}: {e} (HTTP 403/202/429 o markup)")
        return scrape_imdb_fallback(), "fallback"


def analyze(df: pd.DataFrame) -> dict:
    df = df.copy()
    df["decade"] = (df["year"] // 10 * 10).astype("Int64")
    by_decade = df.groupby("decade", observed=True)["rating"].mean().round(3)
    corr_year = df[["year", "rating"]].dropna().corr().iloc[0, 1] if df["rating"].notna().sum() > 2 else np.nan
    corr_votes = df[["votes", "rating"]].dropna().corr().iloc[0, 1] if df["votes"].notna().sum() > 2 else np.nan

    q1, q3 = df["rating"].quantile([0.25, 0.75])
    iqr = q3 - q1
    outliers = df[(df["rating"] < q1 - 1.5 * iqr) | (df["rating"] > q3 + 1.5 * iqr)]
    return {"by_decade": by_decade, "corr_year": corr_year, "corr_votes": corr_votes,
            "outliers": outliers, "df": df}


def plot_panel(df: pd.DataFrame) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].hist(df["rating"].dropna(), bins=12, edgecolor="black")
    axes[0].axvline(df["rating"].mean(), linestyle="--", label=f"media={df['rating'].mean():.2f}")
    axes[0].set_xlabel("Rating IMDb"); axes[0].set_ylabel("N peliculas")
    axes[0].set_title("Distribucion de ratings"); axes[0].legend()

    sc = axes[1].scatter(df["year"], df["rating"], c=np.log10(df["votes"].fillna(1)),
                         cmap="viridis", s=90, edgecolors="black")
    axes[1].set_xlabel("Anio de estreno"); axes[1].set_ylabel("Rating IMDb")
    axes[1].set_title("Rating vs anio (color=log10 votos)")
    fig.colorbar(sc, ax=axes[1], label="log10(votos)")
    fig.suptitle("P03 - Analisis IMDb (rating por decada / correlaciones en consola)")
    fig.tight_layout()
    out = OUTPUT_DIR / "p03_imdb_analysis.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    print("Intentando scrapear Top 250 de IMDb (estricto)...")
    df, source = obtener_datos()

    result = analyze(df)
    out_df = result["df"]
    csv_path = OUTPUT_DIR / "p03_imdb_movies.csv"
    out_df.to_csv(csv_path, index=False, encoding="utf-8")

    print(f"\nFuente: {source}")
    print(f"Peliculas analizadas: {len(out_df)}")
    print(f"Rating medio: {out_df['rating'].mean():.3f} | mediana: {out_df['rating'].median():.3f}")
    print("\nRating promedio por decada:")
    print(result["by_decade"].to_string())
    print(f"\nCorrelacion anio-rating: {result['corr_year']:.3f}")
    print(f"Correlacion votos-rating: {result['corr_votes']:.3f}")
    print(f"Outliers por IQR (rating): {len(result['outliers'])}")
    if len(result["outliers"]):
        print(result["outliers"][["title", "year", "rating"]].to_string(index=False))
    print(f"\nCSV guardado en: {csv_path}")
    plot_panel(out_df)


if __name__ == "__main__":
    main()