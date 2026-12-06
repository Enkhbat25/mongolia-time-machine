# 🎂 Mongolia Time Machine

**Live app:** https://mongolia-time-machine-2rqcycuqrkzfrekbsxcvve.streamlit.app/

An interactive Streamlit app for **Mongolian students and teachers**. Enter a birthday and it answers three questions:

1. **How unusual was the weather on my birthday?** Ulaanbaatar's temperature that day, compared with the same calendar day in every other year since 1940 and with the 1961–1990 normal.
2. **How has Mongolia changed since I was born?** Population, GDP per person, urbanisation, internet and mobile use and life expectancy, from the first year with data in or after your birth year to the latest published year. Includes an inflation calculator ("₮10,000 then = ₮? now").
3. **Is Ulaanbaatar's climate changing?** Warming stripes, yearly trends (temperature, −30 °C days, snowfall...) and a month × decade heatmap, using complete years only.

**Example (born 15 March 2005):** that day averaged −7.1 °C, which is +3.2 °C above the 1961–1990 normal for 15 March; 50 of the 86 other 15 Marches were colder. The average year since 2005 is 2.3 °C warmer than 1961–1990. ₮10,000 in 2005 buys the same as about ₮55,780 in 2025.

## Data

| Dataset | Source | Coverage |
|---|---|---|
| Ulaanbaatar daily weather | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), default "best match" model (ECMWF reanalysis: ERA5 / ERA5-Land, plus ECMWF IFS for recent years); one grid point at 47.91°N, 106.88°E | 1940-01-02 to 2026-11-29, 31,744 days |
| Mongolia development indicators | [World Bank Open Data API](https://data.worldbank.org/country/mongolia): SP.POP.TOTL, NY.GDP.PCAP.CD, SP.URB.TOTL.IN.ZS, IT.NET.USER.ZS, IT.CEL.SETS.P2, SP.DYN.LE00.IN, FP.CPI.TOTL, FP.CPI.TOTL.ZG | Different for each indicator (1960–2025 at most); the app shows each indicator's years and missing years |

Snapshot downloaded on 6 December 2026. Both APIs are free and need no key. The app reads only the CSV files in `data/`, so it does not depend on the APIs while running.

**Limits:** the weather is a modelled estimate for one point in the city, not a station reading. Country indicators are national averages. GDP per person is in current US dollars, so it also moves with prices and exchange rates.

## Data processing
- Validation when the app starts: no duplicate dates or indicator-years, every day present, daily min ≤ mean ≤ max
- 1961–1990 normal for every calendar day, joined back to each day to get the daily **anomaly**
- Birthday compared with the same date in every *other* year (colder / equal / warmer counts)
- Yearly summaries from **complete calendar years only** (365 or 366 days); least-squares trend per decade and 10-year rolling average
- World Bank data stored long, pivoted wide; changes shown in each indicator's own unit (percentage points, years, per 100 people) so a rise from 0 is never shown as "+0%"
- CPI-based inflation: `amount × CPI(end year) ÷ CPI(start year)`, only for years that have CPI data

## Run locally

Tested with Python 3.12–3.14, Streamlit 1.66–1.68, pandas 3.0, NumPy 2.5, Plotly 7.1.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Optional: refresh the data (takes about 5 minutes because of the weather API's rate limit):

```bash
python fetch_data.py                 # everything
python fetch_data.py --weather-only  # weather only
```

## Deploy
Streamlit Community Cloud: repository `Enkhbat25/mongolia-time-machine`, branch `main`, main file `app.py`.
