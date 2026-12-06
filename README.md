# 🎂 Mongolia Time Machine

**How much have Ulaanbaatar's weather and Mongolia's economy changed since the day you were born?**

Enter your birthday and the app shows:

- **🎂 Your birthday:** Ulaanbaatar's weather on the day you were born, how it ranks against the same date in every year since 1940, and your life in numbers.
- **🇲🇳 Mongolia then vs now:** population, GDP per person, urbanisation, internet and mobile use, and life expectancy in your birth year vs today, plus an inflation calculator ("₮10,000 then = ₮? now").
- **🌡️ UB climate in your lifetime:** warming stripes, yearly trends (average temperature, −30 °C days, snowfall...) and a month × decade heatmap.
- **📖 About the data:** sources, cleaning steps, data dictionary and CSV downloads.

## Data

| Dataset | Source | Coverage |
|---|---|---|
| Ulaanbaatar daily weather | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis) | 1940 to recent days |
| Mongolia development indicators | [World Bank Open Data API](https://data.worldbank.org/country/mongolia) | 1960 to the latest year |

Both are free and need no API key. `fetch_data.py` downloads and cleans them into `data/`, so the app itself runs offline from the CSV files.

### Data processing
- Weather downloaded in 20-year chunks in Ulaanbaatar time, cleaned and de-duplicated
- 1961–1990 baseline per calendar day and a daily temperature **anomaly**
- Daily → yearly aggregation (mean, extremes, days ≤ −30 °C, snowfall), 10-year rolling average and least-squares trend
- World Bank data stored in long format, pivoted to wide, with nearest-year matching when a year is missing
- CPI-based inflation adjustment

## Run locally

```bash
pip install -r requirements.txt
python fetch_data.py     # only needed to refresh the data
streamlit run app.py
```

## Deploy
Push this folder to GitHub, then on [share.streamlit.io](https://share.streamlit.io) choose the repo, branch `main` and file `app.py`.
