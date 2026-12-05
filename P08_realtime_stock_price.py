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

OUTPUT_DIR = Path.home() / "Downloads" / "P08_stock_prices"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=1mo&interval=1d"
GROWW_URL = "https://groww.in/us-stocks/{slug}"
TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA"]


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


def scrape_groww_strict(tickers: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    tickers = tickers or TICKERS
    summaries, series_rows = [], []
    for t in tickers:
        url = GROWW_URL.format(slug=t.lower())
        resp = requests.get(url, headers=HEADERS, timeout=20)
        html = resp.text or ""
        if resp.status_code in (403, 429, 503) or "captcha" in html.lower():
            raise BloqueoHTTP(f"Groww bloqueo HTTP {resp.status_code} en {t}")
        resp.raise_for_status()
        soup = BeautifulSoup(html, "html.parser")
        price = None
        for sel in ("span.price", "[data-testid*='price']", "h1 + div span", "meta[property='og:price:amount']"):
            el = soup.select_one(sel)
            if el:
                raw = el.get("content") or el.get_text(strip=True)
                m = re.search(r"[\d,]+\.?\d*", raw or "")
                if m:
                    try:
                        price = float(m.group(0).replace(",", "")); break
                    except ValueError:
                        pass
        body_text_len = len(soup.get_text(" ", strip=True))
        if price is None or body_text_len < 500:
            raise ErrorEstricto(
                f"Groww SPA sin datos renderizados para {t} (precio=None, texto={body_text_len} chars)")
        name_el = soup.select_one("h1")
        summaries.append({
            "symbol": t, "name": name_el.get_text(strip=True) if name_el else t,
            "price": price, "previous_close": None, "change_vs_prev_close": None,
            "change_pct_vs_prev_close": None, "day_high": None, "day_low": None,
            "day_range_pct": None, "volume": None, "market_cap": None, "trailing_pe": None,
            "week52_high": None, "week52_low": None, "monthly_return_pct": None,
            "daily_volatility_pct": None, "sma7": None, "n_days": 1,
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(), "source": "groww_strict",
        })
        series_rows.append({"date": pd.Timestamp.utcnow().tz_localize(None), "ticker": t,
                            "open": price, "high": price, "low": price, "close": price,
                            "volume": None, "daily_return_pct": np.nan, "sma7": price})
    if not summaries:
        raise ErrorEstricto("Groww no entrego cotizaciones")
    return pd.DataFrame(summaries), pd.DataFrame(series_rows)


def fetch_series(ticker: str) -> tuple[dict, pd.DataFrame]:
    url = CHART_URL.format(ticker=ticker.upper())
    resp = requests.get(url, headers={**HEADERS}, timeout=25)
    resp.raise_for_status()
    payload = resp.json()
    result = (payload.get("chart") or {}).get("result")
    if not result:
        raise ValueError(f"Sin datos Yahoo para {ticker}: {(payload.get('chart') or {}).get('error')}")
    r0 = result[0]; meta = r0["meta"]
    q = (r0.get("indicators", {}).get("quote") or [{}])[0]
    rows = []
    for t, c, o, h, l, v in zip(r0.get("timestamp") or [], q.get("close") or [], q.get("open", []),
                               q.get("high", []), q.get("low", []), q.get("volume", [])):
        if c is None:
            continue
        rows.append({"date": pd.to_datetime(t, unit="s", utc=True).tz_convert(None),
                     "ticker": meta.get("symbol", ticker.upper()),
                     "open": o, "high": h, "low": l, "close": float(c), "volume": v})
    series = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    if series.empty:
        raise ValueError(f"Serie Yahoo vacia para {ticker}")
    series["daily_return_pct"] = series["close"].pct_change() * 100
    series["sma7"] = series["close"].rolling(7).mean()

    price = meta.get("regularMarketPrice") or float(series["close"].iloc[-1])
    prev_close_meta = meta.get("chartPreviousClose")
    cum_ret = (series["close"].iloc[-1] / series["close"].iloc[0] - 1) * 100
    vol = float(series["daily_return_pct"].std(ddof=1)) if series["daily_return_pct"].notna().sum() > 1 else np.nan
    change_prev = (price - prev_close_meta) if (price is not None and prev_close_meta) else None
    summary = {
        "symbol": meta.get("symbol", ticker.upper()),
        "name": meta.get("longName") or meta.get("shortName") or "",
        "currency": meta.get("currency", ""), "exchange": meta.get("fullExchangeName", ""),
        "price": price, "previous_close": prev_close_meta,
        "change_vs_prev_close": round(change_prev, 4) if change_prev is not None else None,
        "change_pct_vs_prev_close": round(change_prev / prev_close_meta * 100, 4)
        if change_prev is not None and prev_close_meta else None,
        "day_high": meta.get("regularMarketDayHigh"), "day_low": meta.get("regularMarketDayLow"),
        "day_range_pct": round((meta["regularMarketDayHigh"] - meta["regularMarketDayLow"]) / price * 100, 4)
        if price and meta.get("regularMarketDayHigh") is not None and meta.get("regularMarketDayLow") is not None else None,
        "volume": meta.get("regularMarketVolume"),
        "market_cap": meta.get("marketCap"), "trailing_pe": meta.get("trailingPE"),
        "week52_high": meta.get("fiftyTwoWeekHigh"), "week52_low": meta.get("fiftyTwoWeekLow"),
        "monthly_return_pct": round(float(cum_ret), 4),
        "daily_volatility_pct": round(vol, 4) if pd.notna(vol) else None,
        "sma7": round(float(series["sma7"].iloc[-1]), 4) if pd.notna(series["sma7"].iloc[-1]) else None,
        "n_days": len(series), "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "yahoo_chart_api_1mo_1d",
    }
    return summary, series


def scrape_yahoo_fallback(tickers: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    summaries, all_series = [], []
    for t in tickers or TICKERS:
        print(f"Consultando serie 1 mes (Yahoo): {t}")
        try:
            s, series = fetch_series(t)
            summaries.append(s); all_series.append(series)
            print(f"  {s['symbol']}: ${s['price']:.2f} | mes {s['monthly_return_pct']:+.2f}% | vol {s['daily_volatility_pct']}% | SMA7 ${s['sma7']}")
        except Exception as e:
            print(f"  [AVISO] Error Yahoo con {t}: {e}")
    if not summaries:
        raise ErrorEstricto("Yahoo fallback sin cotizaciones")
    return pd.DataFrame(summaries), pd.concat(all_series, ignore_index=True)


def obtener_datos() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    try:
        summary_df, series_df = scrape_groww_strict(TICKERS)
        if series_df.empty or summary_df["monthly_return_pct"].isna().all():
            raise ErrorEstricto("Groww sin serie historica para indicadores (solo precio puntual)")
        registrar_modo("P08", "strict_gfg", "Groww OK con serie historica")
        return summary_df, series_df, "strict_gfg"
    except (requests.RequestException, ErrorEstricto, BloqueoHTTP, ValueError, TimeoutError) as e:
        registrar_modo("P08", "fallback", f"{type(e).__name__}: {e}")
        summary_df, series_df = scrape_yahoo_fallback(TICKERS)
        return summary_df, series_df, "fallback"


def show_summary(df: pd.DataFrame) -> None:
    print("\n=== Resumen e indicadores (ultimo mes) ===")
    cols = ["symbol", "price", "change_pct_vs_prev_close", "monthly_return_pct",
            "daily_volatility_pct", "sma7", "volume", "day_high", "day_low"]
    print(df[[c for c in cols if c in df.columns]].to_string(index=False))
    print("Nota: market_cap/trailing_pe no los expone el endpoint chart (N/A si vacio).")


def main() -> None:
    summary_df, series_df, modo = obtener_datos()
    print(f"Modo de obtencion: {modo}")
    show_summary(summary_df)

    latest = OUTPUT_DIR / "p08_stock_latest.csv"
    series_path = OUTPUT_DIR / "p08_stock_month_series.csv"
    summary_df.to_csv(latest, index=False, encoding="utf-8")
    series_df.to_csv(series_path, index=False, encoding="utf-8")

    hist_path = OUTPUT_DIR / "p08_stock_history.csv"
    if hist_path.exists():
        old_cols = pd.read_csv(hist_path, nrows=0).columns.tolist()
        if set(old_cols) != set(summary_df.columns):
            hist_path.unlink()
    hist = pd.read_csv(hist_path) if hist_path.exists() else pd.DataFrame()
    pd.concat([hist, summary_df], ignore_index=True).to_csv(hist_path, index=False, encoding="utf-8")

    fig, ax = plt.subplots(figsize=(11, 6))
    for ticker, g in series_df.groupby("ticker"):
        g = g.sort_values("date")
        ax.plot(g["date"], g["close"] / g["close"].iloc[0] * 100, marker="o", markersize=3, label=ticker)
    ax.axhline(100, linestyle="--", linewidth=1)
    ax.set_ylabel("Precio normalizado (inicio del mes = 100)")
    ax.set_title("P08 - Rendimiento normalizado (ultimo mes, base 100)")
    ax.legend(title="Ticker"); ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    plot_out = OUTPUT_DIR / "p08_stock_performance.png"
    fig.savefig(plot_out, dpi=150)
    plt.close(fig)
    print(f"\nCSV resumen: {latest}\nCSV serie: {series_path}\nHistorial: {hist_path}\nGrafico: {plot_out}")


if __name__ == "__main__":
    main()