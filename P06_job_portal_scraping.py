import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urljoin

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup

OUTPUT_DIR = Path.home() / "Downloads" / "P06_job_portal"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (educational-scraping-project)"}
API_URL = "https://remoteok.com/api"


class ErrorEstricto(Exception):
    pass


class BloqueoHTTP(ErrorEstricto):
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

TRACKED_SKILLS = ["python", "sql", "machine learning", "ml", "ai", "aws", "data",
                 "javascript", "devops", "kubernetes", "spark", "pandas"]


def scrape_indeed_strict(query: str = "data", location: str = "worldwide") -> list[dict]:
    url = f"https://www.indeed.com/jobs?q={quote_plus(query or 'data')}&l={quote_plus(location or '')}"
    headers = {**HEADERS, "Accept-Language": "en-US,en;q=0.9"}
    resp = requests.get(url, headers=headers, timeout=25)
    if resp.status_code in (403, 429, 503):
        raise BloqueoHTTP(f"Indeed bloqueo HTTP {resp.status_code} (Cloudflare)")
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    cards = soup.select("div.job_seen_been_result, div.cardOutline")
    rows = []
    for card in cards:
        title_el = card.select_one("h2.jobTitle a, a.jobtitle, h2 a")
        if not title_el:
            continue
        title = (title_el.get("title") or title_el.get_text(" ", strip=True)).strip()
        company_el = card.select_one("span.companyName, div.companyName")
        location_el = card.select_one("div.companyLocation, span.companyLocation")
        href = title_el.get("href", "")
        rows.append({
            "id": "", "date": "",
            "company": company_el.get_text(" ", strip=True) if company_el else "",
            "position": title,
            "location": location_el.get_text(" ", strip=True) if location_el else "",
            "tags": [], "salary_min": None, "salary_max": None,
            "url": urljoin("https://www.indeed.com", href) if href else url,
        })
    if not rows:
        raise ErrorEstricto("Sin tarjetas de empleo en Indeed (posible Cloudflare/SPA)")
    return rows


def scrape_remoteok_fallback_raw() -> list[dict]:
    return fetch_jobs()


def fetch_jobs() -> list[dict]:
    resp = requests.get(API_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return [i for i in data if isinstance(i, dict) and i.get("position")]


def normalize_jobs(jobs: list[dict]) -> pd.DataFrame:
    rows = []
    for j in jobs:
        tags = j.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        epoch = j.get("epoch")
        date_str = datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat() if isinstance(epoch, (int, float)) else str(j.get("date", ""))
        rows.append({
            "id": j.get("id"), "date": date_str, "company": j.get("company", ""),
            "position": j.get("position", ""), "location": j.get("location", "") or "Remote",
            "tags": ", ".join(tags), "salary_min": j.get("salary_min"),
            "salary_max": j.get("salary_max"), "url": j.get("url") or j.get("apply_url", ""),
        })
    df = pd.DataFrame(rows)
    for col in ["company", "position", "location", "tags"]:
        df[col] = df[col].fillna("").astype(str).str.strip()
    for col in ["salary_min", "salary_max"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").replace(0, np.nan)
    df["salary_mid"] = (df["salary_min"] + df["salary_max"]) / 2
    valid = df["salary_mid"].dropna()
    if len(valid) > 4:
        q1, q3 = valid.quantile([0.25, 0.75]); iqr = q3 - q1
        hi = q3 + 1.5 * iqr
        n_out = int((df["salary_mid"] > hi).sum())
        df.loc[df["salary_mid"] > hi, "salary_mid"] = np.nan
        print(f"Outliers salariales (>{hi:,.0f}) marcados NaN: {n_out}")
    return df


def apply_filters(df: pd.DataFrame, role_query: str = "data", location_filter: str = "worldwide") -> pd.DataFrame:
    out = df
    if role_query:
        terms = [role_query.lower()]
        if role_query.lower() == "data":
            terms += ["python", "machine learning", "ml", "ai", "analytics", "scientist"]
        haystack = (out["position"] + " " + out["tags"]).str.lower()
        mask = pd.Series(False, index=out.index)
        for t in terms:
            mask |= haystack.str.contains(t, regex=False)
        out = out[mask]
    loc = (location_filter or "worldwide").lower()
    if loc not in ("worldwide", "all", "any", "remote", ""):
        out = out[out["location"].str.lower().str.contains(loc, regex=False)]
    return out.reset_index(drop=True)


def tag_stats(df: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    exploded = df.assign(tag=df["tags"].str.lower().str.split(",")).explode("tag")
    exploded = exploded[exploded["tag"].notna() & (exploded["tag"].str.strip() != "")]
    exploded["tag"] = exploded["tag"].str.strip()
    demand = exploded["tag"].value_counts()
    salary_by_tag = (exploded.groupby("tag")["salary_mid"].agg(["mean", "count"])
                     .query("count >= 3").sort_values("mean", ascending=False))
    return demand, salary_by_tag


def obtener_datos(role_query: str = "data", location_filter: str = "worldwide") -> tuple[pd.DataFrame, pd.DataFrame, str]:
    try:
        raw = scrape_indeed_strict(role_query, location_filter)
        df = normalize_jobs(raw)
        registrar_modo("P06", "strict_gfg", f"Indeed OK ({len(df)} ofertas q={role_query} l={location_filter})")
        return df, df, "strict_gfg"
    except (requests.RequestException, ErrorEstricto, BloqueoHTTP, ValueError, TimeoutError) as e:
        registrar_modo("P06", "fallback", f"{type(e).__name__}: {e}")
        df_all = normalize_jobs(scrape_remoteok_fallback_raw())
        df = apply_filters(df_all, role_query=role_query, location_filter=location_filter)
        return df_all, df, "fallback"


def analyze(df_all: pd.DataFrame, df: pd.DataFrame, role_query: str, location_filter: str) -> None:
    print("\n=== Resumen ===")
    print(f"Ofertas totales RemoteOK: {len(df_all)}")
    print(f"Tras filtro role='{role_query}' location='{location_filter}': {len(df)}")
    demand, sal = tag_stats(df)
    print("\nTop 15 habilidades demandadas:")
    print(demand.head(15).to_string())
    print("\nSalario medio por skill rastreada (count>=3):")
    if not sal.empty:
        tracked = sal[sal.index.isin(TRACKED_SKILLS)]
        print((tracked if not tracked.empty else sal.head(10)).round(0).to_string())
    if df["salary_mid"].notna().any():
        print("\nDescripcion salary_mid (USD/ano):")
        print(df["salary_mid"].describe().round(0).to_string())


def plot_chart(df: pd.DataFrame) -> Path:
    demand, _ = tag_stats(df)
    top10 = demand.head(10).sort_values()
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].barh(top10.index, top10.values)
    axes[0].set_title("Top 10 habilidades demandadas"); axes[0].set_xlabel("N ofertas")
    sal = df["salary_mid"].dropna()
    if len(sal):
        axes[1].hist(sal / 1000, bins=20, edgecolor="black")
        axes[1].axvline(sal.median() / 1000, linestyle="--", label=f"mediana ${sal.median()/1000:.0f}k")
        axes[1].legend()
    axes[1].set_title("Distribucion salarial (salary_mid)"); axes[1].set_xlabel("Miles USD / ano")
    fig.suptitle("P06 - Mercado laboral: skills y salarios")
    fig.tight_layout()
    out = OUTPUT_DIR / "p06_jobs_skills.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="P06 Jobs RemoteOK filtrado")
    ap.add_argument("--role", default="data", help="termino de rol a buscar en titulo/tags (default: data; vacio=todas)")
    ap.add_argument("--location", default="worldwide", help="filtro de ubicacion (default: worldwide = sin filtro)")
    args = ap.parse_args()

    print("Intentando Indeed estricto; si falla, RemoteOK parametrizable...")
    try:
        df_all, df, modo = obtener_datos(role_query=args.role, location_filter=args.location)
    except Exception as e:
        print(f"[ERROR] No se pudo obtener datos ni con estricto ni con fallback: {e}")
        return
    print(f"Modo de obtencion: {modo}")
    analyze(df_all, df, args.role, args.location)

    out = OUTPUT_DIR / "p06_jobs.csv"
    df.to_csv(out, index=False, encoding="utf-8")
    print(f"\nCSV (filtrado): {out}")
    plot_chart(df)


if __name__ == "__main__":
    main()