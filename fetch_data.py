"""Download and clean the data used by the Mongolia Time Machine app.

Sources (both free, no API key):
  1. Open-Meteo Historical Weather API (ERA5 reanalysis) - Ulaanbaatar daily weather, 1940 to today
  2. World Bank API - Mongolia development indicators, 1960 to today

Outputs (in data/):
  ub_weather_daily.csv     one row per day
  mongolia_indicators.csv  one row per (year, indicator)  - "long" format

Run once:  python fetch_data.py
"""
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).parent / "data"
UB_LAT, UB_LON = 47.9077, 106.8832
HEADERS = {"User-Agent": "StudentDataProject/1.0 (educational use)"}

WEATHER_VARS = [
    "temperature_2m_mean", "temperature_2m_max", "temperature_2m_min",
    "precipitation_sum", "snowfall_sum", "wind_speed_10m_max", "weather_code",
]

INDICATORS = {
    "SP.POP.TOTL": ("population", "Population", "people"),
    "NY.GDP.PCAP.CD": ("gdp_per_capita", "GDP per person", "US$"),
    "SP.URB.TOTL.IN.ZS": ("urban_pct", "People living in cities", "%"),
    "IT.NET.USER.ZS": ("internet_pct", "People using the internet", "%"),
    "IT.CEL.SETS.P2": ("mobile_per100", "Mobile subscriptions per 100 people", "per 100"),
    "SP.DYN.LE00.IN": ("life_expectancy", "Life expectancy", "years"),
    "FP.CPI.TOTL": ("cpi", "Consumer price index (2010 = 100)", "index"),
    "FP.CPI.TOTL.ZG": ("inflation_pct", "Inflation, consumer prices", "% per year"),
}


def get_json(url, params):
    for attempt in range(5):
        r = requests.get(url, params=params, headers=HEADERS, timeout=120)
        if r.status_code == 429:
            time.sleep(65)  # Open-Meteo free tier: ~600 weighted calls per minute
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def fetch_weather():
    """Download in 20-year chunks to keep each request small."""
    end = date.today() - timedelta(days=7)          # ERA5 runs ~5 days behind
    frames = []
    for start_year in range(1940, end.year + 1, 20):
        s = date(start_year, 1, 1)
        e = min(date(start_year + 19, 12, 31), end)
        print(f"weather {s} -> {e}")
        js = get_json("https://archive-api.open-meteo.com/v1/archive", {
            "latitude": UB_LAT, "longitude": UB_LON,
            "start_date": s.isoformat(), "end_date": e.isoformat(),
            "daily": ",".join(WEATHER_VARS), "timezone": "Asia/Ulaanbaatar",
        })
        frames.append(pd.DataFrame(js["daily"]))
        time.sleep(65)  # one 20-year chunk per minute stays under the limit

    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={
        "time": "date", "temperature_2m_mean": "temp_mean_c",
        "temperature_2m_max": "temp_max_c", "temperature_2m_min": "temp_min_c",
        "precipitation_sum": "precip_mm", "snowfall_sum": "snow_cm",
        "wind_speed_10m_max": "wind_max_kmh",
    })
    df["date"] = pd.to_datetime(df["date"])
    df = df.drop_duplicates("date").sort_values("date")
    df = df.dropna(subset=["temp_mean_c"])            # drop days not yet published
    df.to_csv(DATA / "ub_weather_daily.csv", index=False)
    print(f"weather rows: {len(df)}  ({df.date.min().date()} to {df.date.max().date()})")


def fetch_indicators():
    rows = []
    for code, (key, label, unit) in INDICATORS.items():
        print(f"world bank {code}")
        js = get_json(f"https://api.worldbank.org/v2/country/MNG/indicator/{code}",
                      {"format": "json", "per_page": 200})
        for rec in js[1] or []:
            if rec["value"] is not None:
                rows.append({"year": int(rec["date"]), "indicator": key, "label": label,
                             "unit": unit, "value": float(rec["value"]), "wb_code": code})
    df = pd.DataFrame(rows).sort_values(["indicator", "year"])
    df.to_csv(DATA / "mongolia_indicators.csv", index=False)
    print(f"indicator rows: {len(df)}")
    print(df.groupby("indicator").year.agg(["min", "max", "count"]))


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    if "--weather-only" not in __import__("sys").argv:
        fetch_indicators()
    fetch_weather()
