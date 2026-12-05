import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests

OUTPUT_DIR = Path.home() / "Downloads" / "P07_youtube_scraping"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Accept-Language": "en-US,en;q=0.9"}
DEFAULT_CHANNEL_ID = "UC8butISFwT-Wl7EV0hUK0BQ"
FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
TUTORIAL_KEYWORDS = ("tutorial", "course", "learn", "full course", "masterclass", "crash course", "guide")


class ErrorEstricto(Exception):
    pass


class APIKeyError(ErrorEstricto):
    pass


class SeleniumNotAvailable(ErrorEstricto):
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


def parse_views_text(text: str) -> int | None:
    if not text:
        return None
    t = text.lower().replace(",", "").replace("views", "").replace("view", "").strip()
    m = re.search(r"([\d.]+)\s*([km])?", t)
    if not m:
        return None
    mult = {"k": 1_000, "m": 1_000_000}.get(m.group(2) or "", 1)
    return int(float(m.group(1)) * mult)


def _relative_to_iso(text: str) -> str:
    pm = re.match(r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago", (text or "").lower().strip())
    if not pm:
        return ""
    n, unit = int(pm.group(1)), pm.group(2)
    delta = {"second": timedelta(seconds=n), "minute": timedelta(minutes=n), "hour": timedelta(hours=n),
             "day": timedelta(days=n), "week": timedelta(weeks=n), "month": timedelta(days=30 * n),
             "year": timedelta(days=365 * n)}[unit]
    return (datetime.now(timezone.utc) - delta).isoformat()


def scrape_youtube_api_strict(channel_id: str) -> list[dict]:
    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        raise APIKeyError("YOUTUBE_API_KEY no definida en os.environ")
    try:
        from googleapiclient.discovery import build
    except ImportError as e:
        raise APIKeyError(f"google-api-python-client no instalado: {e}") from e

    youtube = build("youtube", "v3", developerKey=api_key)
    ch = youtube.channels().list(part="snippet,statistics,contentDetails", id=channel_id).execute()
    if not ch.get("items"):
        raise ErrorEstricto("Canal no encontrado via API")
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    rows, page_token = [], None
    channel_title = ch["items"][0]["snippet"].get("title", "")
    while page_token != "" and len(rows) < 50:
        req = youtube.playlistItems().list(part="snippet,contentDetails", playlistId=uploads,
                                           maxResults=50, pageToken=page_token)
        resp = req.execute()
        for item in resp.get("items", []):
            sn = item.get("snippet", {})
            vid = item.get("contentDetails", {}).get("videoId", "")
            rows.append({"channel": channel_title, "video_id": vid,
                         "title": sn.get("title", ""), "published": sn.get("publishedAt", ""),
                         "views": None, "duration": "",
                         "url": f"https://www.youtube.com/watch?v={vid}", "source": "youtube_api_v3"})
        page_token = resp.get("nextPageToken", "")
    ids = [r["video_id"] for r in rows if r["video_id"]]
    if ids:
        vids = youtube.videos().list(part="statistics,contentDetails", id=",".join(ids)).execute()
        by_id = {v["id"]: v for v in vids.get("items", [])}
        for r in rows:
            v = by_id.get(r["video_id"], {})
            if v.get("statistics", {}).get("viewCount"):
                r["views"] = int(v["statistics"]["viewCount"])
            r["duration"] = v.get("contentDetails", {}).get("duration", "")
    if not rows:
        raise ErrorEstricto("API devolvio 0 videos")
    return rows


def scrape_youtube_selenium_strict(channel_id: str) -> list[dict]:
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
    except ImportError as e:
        raise SeleniumNotAvailable(f"selenium no instalado: {e}") from e

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1280,900")
    driver = webdriver.Chrome(options=options)
    try:
        driver.get(f"https://www.youtube.com/channel/{channel_id}/videos")
        time.sleep(4)
        title_els = driver.find_elements(By.CSS_SELECTOR, "a#video-title")
        rows = []
        for el in title_els:
            href = el.get_attribute("href") or ""
            vid_m = re.search(r"v=([\w-]{11})", href)
            title = (el.get_attribute("title") or el.text or "").strip()
            if not title or not vid_m:
                continue
            views, duration, published = None, "", ""
            try:
                card = el.find_element(By.XPATH, "ancestor::ytd-rich-item-renderer[1]")
                card_text = card.text or ""
                vm = re.search(r"([\d.,]+[KMB]?\s+views)", card_text, re.I)
                if vm:
                    views = parse_views_text(vm.group(1))
                dm = re.search(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", card_text)
                duration = dm.group(0) if dm else ""
                pm = re.search(r"(\d+\s+(?:second|minute|hour|day|week|month|year)s?\s+ago)", card_text, re.I)
                published = _relative_to_iso(pm.group(1)) if pm else ""
            except Exception:
                pass
            rows.append({"channel": "", "video_id": vid_m.group(1), "title": title,
                         "published": published, "views": views, "duration": duration,
                         "url": href, "source": "selenium_strict"})
        if len(rows) < 5:
            raise ErrorEstricto(f"Selenium solo extrajo {len(rows)} videos (SPA/bloqueo?)")
        return rows
    finally:
        driver.quit()


def parse_feed(xml_text: str) -> list[dict]:
    ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    root = ET.fromstring(xml_text)
    channel = root.findtext("atom:title", default="", namespaces=ns)
    rows = []
    for entry in root.findall("atom:entry", ns):
        video_id = entry.findtext("yt:videoId", default="", namespaces=ns)
        views = None
        mg = entry.find("media:group", ns)
        if mg is not None:
            comm = mg.find("media:community", ns)
            if comm is not None:
                stats = comm.find("media:statistics", ns)
                if stats is not None and stats.get("views"):
                    try:
                        views = int(stats.get("views"))
                    except ValueError:
                        views = None
        rows.append({
            "channel": channel, "video_id": video_id,
            "title": entry.findtext("atom:title", default="", namespaces=ns),
            "published": entry.findtext("atom:published", default="", namespaces=ns),
            "views": views, "duration": "",
            "url": f"https://www.youtube.com/watch?v={video_id}", "source": "rss_fallback",
        })
    return rows


def scrape_youtube_rss_fallback(channel_id: str) -> list[dict]:
    resp = requests.get(FEED_URL.format(channel_id=channel_id), headers=HEADERS, timeout=25)
    resp.raise_for_status()
    rows = parse_feed(resp.text)
    if not rows:
        raise ErrorEstricto("RSS sin entradas")
    return rows


def obtener_datos(channel_id: str = DEFAULT_CHANNEL_ID) -> tuple[list[dict], str]:
    reasons: list[str] = []
    try:
        rows = scrape_youtube_api_strict(channel_id)
        registrar_modo("P07", "strict_gfg", f"YouTube Data API v3 OK ({len(rows)} videos)")
        return rows, "strict_gfg"
    except Exception as e:
        reasons.append(f"Nivel1 API: {type(e).__name__}: {e}")
    try:
        rows = scrape_youtube_selenium_strict(channel_id)
        registrar_modo("P07", "strict_gfg", f"Selenium headless OK ({len(rows)} videos)")
        return rows, "strict_gfg"
    except Exception as e:
        reasons.append(f"Nivel2 Selenium: {type(e).__name__}: {e}")
    registrar_modo("P07", "fallback", " | ".join(reasons))
    return scrape_youtube_rss_fallback(channel_id), "fallback"


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["published"] = pd.to_datetime(df.get("published", ""), errors="coerce", utc=True)
    df["day_of_week"] = df["published"].dt.day_name()
    df["title_length"] = df["title"].fillna("").str.len()
    df["has_tutorial_keyword"] = df["title"].fillna("").str.lower().apply(
        lambda t: int(any(k in t for k in TUTORIAL_KEYWORDS)))
    median_views = df["views"].median() if df["views"].notna().any() else np.nan
    df["views_ratio"] = df["views"] / median_views if pd.notna(median_views) and median_views else np.nan
    return df.sort_values("published", ascending=False).reset_index(drop=True)


def plot_dashboard(df: pd.DataFrame) -> Path:
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    by_dow = (df.dropna(subset=["day_of_week"]).groupby("day_of_week")["views"].mean()
              .reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]))
    axes[0].bar(by_dow.index, by_dow.values)
    axes[0].set_title("Vistas promedio por dia de publicacion")
    axes[0].tick_params(axis="x", rotation=35)
    s = df.dropna(subset=["views"])
    axes[1].scatter(s["title_length"], s["views"])
    axes[1].set_xlabel("Longitud del titulo (caracteres)"); axes[1].set_ylabel("Vistas")
    axes[1].set_title("Longitud de titulo vs vistas")
    top5 = s.nlargest(5, "views").sort_values("views")
    axes[2].barh([t[:38] for t in top5["title"]], top5["views"])
    axes[2].set_title("Top 5 videos por vistas"); axes[2].set_xlabel("Vistas")
    fig.suptitle("P07 - YouTube EDA (engagement y features temporales)")
    fig.tight_layout()
    out = OUTPUT_DIR / "p07_youtube_eda.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"Grafico guardado en: {out}")
    return out


def main() -> None:
    rows, modo = obtener_datos(DEFAULT_CHANNEL_ID)
    print(f"Modo de obtencion: {modo} | videos: {len(rows)}")
    df = add_features(pd.DataFrame(rows))
    if df.empty:
        print("Sin videos.")
        return
    print(f"Con vistas: {df['views'].notna().sum()}")
    if df["views"].notna().any():
        print(f"Mediana vistas: {df['views'].median():,.0f}")
    cols = [c for c in ["title", "published", "day_of_week", "views", "views_ratio", "has_tutorial_keyword"] if c in df]
    print(df.nlargest(5, "views_ratio")[cols].to_string(index=False))
    out = OUTPUT_DIR / "p07_youtube_videos.csv"
    df.to_csv(out, index=False, encoding="utf-8")
    print(f"\nCSV guardado en: {out}")
    plot_dashboard(df)


if __name__ == "__main__":
    main()