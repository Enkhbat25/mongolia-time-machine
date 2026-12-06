"""🎂 Mongolia Time Machine
How much have Ulaanbaatar's weather and Mongolia's economy changed since the day you were born?
"""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data"

st.set_page_config(page_title="Mongolia Time Machine", page_icon="🎂", layout="wide")

# WMO weather codes -> plain words
WEATHER_CODES = {
    0: "☀️ Clear sky", 1: "🌤️ Mostly clear", 2: "⛅ Partly cloudy", 3: "☁️ Overcast",
    45: "🌫️ Fog", 48: "🌫️ Freezing fog", 51: "🌦️ Light drizzle", 53: "🌦️ Drizzle",
    55: "🌧️ Heavy drizzle", 61: "🌧️ Light rain", 63: "🌧️ Rain", 65: "🌧️ Heavy rain",
    71: "🌨️ Light snow", 73: "❄️ Snow", 75: "❄️ Heavy snow", 77: "🌨️ Snow grains",
    80: "🌦️ Rain showers", 81: "🌧️ Rain showers", 82: "⛈️ Violent showers",
    85: "🌨️ Snow showers", 86: "❄️ Heavy snow showers", 95: "⛈️ Thunderstorm",
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------- data loading
@st.cache_data
def load_weather():
    df = pd.read_csv(DATA / "ub_weather_daily.csv", parse_dates=["date"])
    df["year"] = df.date.dt.year
    df["month"] = df.date.dt.month
    df["day"] = df.date.dt.day
    df["doy"] = df.date.dt.dayofyear
    df["weather"] = df.weather_code.map(WEATHER_CODES).fillna("—")
    # Daily anomaly: difference from the 1961-1990 average for the same calendar day
    base = df[(df.year >= 1961) & (df.year <= 1990)]
    clim = base.groupby(["month", "day"]).temp_mean_c.mean().rename("clim_1961_1990")
    df = df.join(clim, on=["month", "day"])
    df["anomaly_c"] = df.temp_mean_c - df.clim_1961_1990
    return df


@st.cache_data
def load_indicators():
    long = pd.read_csv(DATA / "mongolia_indicators.csv")
    wide = long.pivot_table(index="year", columns="indicator", values="value")
    meta = long.drop_duplicates("indicator").set_index("indicator")[["label", "unit", "wb_code"]]
    return long, wide, meta


@st.cache_data
def yearly_climate(df):
    full_years = df.groupby("year").date.count()
    full_years = full_years[full_years >= 360].index          # skip the unfinished year
    d = df[df.year.isin(full_years)]
    out = d.groupby("year").agg(
        temp_mean_c=("temp_mean_c", "mean"),
        coldest_c=("temp_min_c", "min"),
        hottest_c=("temp_max_c", "max"),
        snow_cm=("snow_cm", "sum"),
        precip_mm=("precip_mm", "sum"),
        days_below_minus30=("temp_min_c", lambda s: int((s <= -30).sum())),
        days_above_30=("temp_max_c", lambda s: int((s >= 30).sum())),
    ).reset_index()
    out["temp_10yr_avg"] = out.temp_mean_c.rolling(10, center=True, min_periods=5).mean()
    return out


weather = load_weather()
ind_long, ind, ind_meta = load_indicators()
climate = yearly_climate(weather)
first_day, last_day = weather.date.min().date(), weather.date.max().date()


def latest(indicator):
    s = ind[indicator].dropna()
    return int(s.index[-1]), float(s.iloc[-1])


def value_in(indicator, year):
    """Value in `year`, or the nearest earlier/later year that has data."""
    s = ind[indicator].dropna()
    if s.empty:
        return None, None
    nearest = s.index[np.argmin(np.abs(s.index - year))]
    return int(nearest), float(s.loc[nearest])


# ---------------------------------------------------------------- sidebar
st.sidebar.title("🎂 Mongolia Time Machine")
birthday = st.sidebar.date_input(
    "When were you born?", value=date(2005, 3, 15),
    min_value=first_day, max_value=last_day, format="YYYY-MM-DD",
)
name = st.sidebar.text_input("Your name (optional)", "")
st.sidebar.caption(
    f"Weather data covers {first_day:%Y-%m-%d} to {last_day:%Y-%m-%d} "
    "for Ulaanbaatar (47.91°N, 106.88°E)."
)
by = birthday.year
who = name.strip() or "you"

st.title("🎂 Mongolia Time Machine")
st.markdown(
    f"How much have **Ulaanbaatar's weather** and **Mongolia** changed since "
    f"**{birthday:%d %B %Y}**, the day {who} {'were' if who == 'you' else 'was'} born?"
)

tab_bday, tab_then, tab_climate, tab_data = st.tabs(
    ["🎂 Your birthday", "🇲🇳 Mongolia then vs now", "🌡️ UB climate in your lifetime", "📖 About the data"]
)

# ================================================================ TAB 1: birthday
with tab_bday:
    row = weather[weather.date == pd.Timestamp(birthday)]
    if row.empty:
        st.warning("No weather record for this date.")
    else:
        r = row.iloc[0]
        st.subheader(f"Ulaanbaatar on {birthday:%d %B %Y}: {r.weather}")
        c2, c3, c4, c5 = st.columns(4)
        c2.metric("Average temp", f"{r.temp_mean_c:.1f} °C",
                  f"{r.anomaly_c:+.1f} °C vs normal", delta_color="off")
        c3.metric("Low / High", f"{r.temp_min_c:.0f}°/{r.temp_max_c:.0f}°")
        c4.metric("Snow", f"{r.snow_cm:.1f} cm")
        c5.metric("Max wind", f"{r.wind_max_kmh:.0f} km/h")

        # Same calendar day in every year
        same = weather[(weather.month == birthday.month) & (weather.day == birthday.day)].copy()
        pct = (same.temp_mean_c < r.temp_mean_c).mean() * 100
        warmest = same.loc[same.temp_mean_c.idxmax()]
        coldest = same.loc[same.temp_mean_c.idxmin()]
        verdict = "warmer" if pct >= 50 else "colder"
        share = pct if pct >= 50 else 100 - pct
        st.info(
            f"Your birthday was **{verdict} than {share:.0f}%** of every {birthday:%d %B} since "
            f"{same.year.min()}.  Warmest: **{warmest.temp_mean_c:.1f} °C** in {warmest.year}.  "
            f"Coldest: **{coldest.temp_mean_c:.1f} °C** in {coldest.year}."
        )

        same["is_you"] = np.where(same.year == by, "Your birthday", "Other years")
        fig = px.bar(same, x="year", y="temp_mean_c", color="is_you",
                     color_discrete_map={"Your birthday": "#E4572E", "Other years": "#9DB4C0"},
                     labels={"temp_mean_c": "Average temperature (°C)", "year": "Year", "is_you": ""},
                     title=f"Average temperature in Ulaanbaatar on every {birthday:%d %B}, "
                           f"{same.year.min()}–{same.year.max()}")
        fig.update_layout(height=380, legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, use_container_width=True)

    # Lifetime numbers
    st.subheader(f"{who.capitalize()} in numbers")
    days = (date.today() - birthday).days
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Days lived", f"{days:,}")
    k2.metric("Heartbeats (≈100,000/day)", f"{days * 100_000 / 1e6:,.0f} million")
    k3.metric("Litres of air breathed (≈11,000/day)", f"{days * 11_000 / 1e6:,.1f} million")
    life_since = weather[weather.date >= pd.Timestamp(birthday)]
    k4.metric("UB days at −30 °C or colder", f"{int((life_since.temp_min_c <= -30).sum()):,}")
    st.caption("Heartbeat and breathing figures are rough averages for an adult, for fun only.")

# ================================================================ TAB 2: then vs now
with tab_then:
    st.subheader(f"Mongolia in {by} vs today")
    show = ["population", "gdp_per_capita", "urban_pct", "internet_pct",
            "mobile_per100", "life_expectancy"]
    fmt = {
        "population": lambda v: f"{v / 1e6:.2f} M",
        "gdp_per_capita": lambda v: f"${v:,.0f}",
        "urban_pct": lambda v: f"{v:.1f}%",
        "internet_pct": lambda v: f"{v:.1f}%",
        "mobile_per100": lambda v: f"{v:.0f}",
        "life_expectancy": lambda v: f"{v:.1f} yrs",
    }
    cols = st.columns(3)
    for i, key in enumerate(show):
        if key not in ind:
            continue
        y0, v0 = value_in(key, by)
        y1, v1 = latest(key)
        change = (v1 - v0) / v0 * 100 if v0 else 0
        cols[i % 3].metric(
            ind_meta.loc[key, "label"], fmt[key](v1), f"{change:+.0f}% since {y0}",
        )
        # escape "$" so Streamlit markdown doesn't treat it as LaTeX
        cols[i % 3].caption(f"{y0}: {fmt[key](v0)}  →  {y1}: {fmt[key](v1)}".replace("$", "\\$"))

    # Inflation calculator
    st.divider()
    st.subheader("💸 What happened to your tögrög?")
    if "cpi" in ind:
        cpi = ind["cpi"].dropna()
        amount = st.number_input("Amount in your birth year (₮)", 1_000, 10_000_000, 10_000, step=1_000)
        y0, c0 = value_in("cpi", by)
        y1, c1 = latest("cpi")
        today_value = amount * c1 / c0
        a, b = st.columns([1, 2])
        a.markdown(f"**₮{amount:,.0f}** in {y0} buys the same as")
        a.metric(f"in {y1}", f"₮{today_value:,.0f}", f"prices × {c1 / c0:.1f}", delta_color="inverse")
        a.caption("Based on Mongolia's consumer price index (World Bank, FP.CPI.TOTL).")
        infl = ind["inflation_pct"].dropna().reset_index()
        infl = infl[infl.year >= max(by - 5, infl.year.min())]
        figi = px.bar(infl, x="year", y="inflation_pct",
                      labels={"inflation_pct": "Inflation (% per year)", "year": "Year"},
                      title="Yearly inflation in Mongolia")
        figi.add_vline(x=by, line_dash="dash", line_color="#E4572E",
                       annotation_text="You were born", annotation_position="top")
        figi.update_traces(marker_color=np.where(infl.inflation_pct > 10, "#E4572E", "#4C8BB0"))
        figi.update_layout(height=340)
        b.plotly_chart(figi, use_container_width=True)

    # Explore any indicator
    st.divider()
    st.subheader("📈 Explore an indicator over time")
    options = {ind_meta.loc[k, "label"]: k for k in ind.columns}
    pick = st.selectbox("Indicator", list(options), index=list(options.values()).index("gdp_per_capita"))
    key = options[pick]
    series = ind[key].dropna().reset_index()
    figt = px.area(series, x="year", y=key, labels={key: f"{pick} ({ind_meta.loc[key, 'unit']})", "year": "Year"},
                   title=f"Mongolia: {pick}")
    figt.add_vline(x=by, line_dash="dash", line_color="#E4572E",
                   annotation_text="You were born", annotation_position="top left")
    figt.add_vrect(x0=by, x1=series.year.max(), fillcolor="#E4572E", opacity=0.06, line_width=0)
    figt.update_layout(height=380)
    st.plotly_chart(figt, use_container_width=True)

# ================================================================ TAB 3: climate
with tab_climate:
    st.subheader("Is Ulaanbaatar getting warmer?")
    life = climate[climate.year >= by]
    before = climate[(climate.year >= 1961) & (climate.year <= 1990)]
    c1, c2, c3 = st.columns(3)
    c1.metric("Average year, 1961–1990", f"{before.temp_mean_c.mean():.1f} °C")
    c2.metric(f"Average year since {by}", f"{life.temp_mean_c.mean():.1f} °C",
              f"{life.temp_mean_c.mean() - before.temp_mean_c.mean():+.1f} °C", delta_color="inverse")
    c3.metric(f"−30 °C days per year since {by}", f"{life.days_below_minus30.mean():.0f} days",
              f"{life.days_below_minus30.mean() - before.days_below_minus30.mean():+.0f} vs 1961–1990",
              delta_color="off")

    # Warming stripes
    stripes = go.Figure(go.Heatmap(
        z=[climate.temp_mean_c - before.temp_mean_c.mean()], x=climate.year, y=[""],
        colorscale="RdBu_r", zmid=0, showscale=True,
        colorbar=dict(title="°C vs<br>1961–90"),
        hovertemplate="%{x}: %{z:+.1f} °C<extra></extra>",
    ))
    stripes.add_vline(x=by, line_color="black", line_dash="dot")
    stripes.update_layout(title="Warming stripes: each stripe is one year in Ulaanbaatar",
                          height=220, margin=dict(t=50, b=20))
    st.plotly_chart(stripes, use_container_width=True)

    metric_opts = {
        "Average temperature (°C)": "temp_mean_c",
        "Coldest night of the year (°C)": "coldest_c",
        "Hottest day of the year (°C)": "hottest_c",
        "Days at −30 °C or colder": "days_below_minus30",
        "Days at +30 °C or hotter": "days_above_30",
        "Total snowfall (cm)": "snow_cm",
        "Total precipitation (mm)": "precip_mm",
    }
    m = st.selectbox("Show per year", list(metric_opts))
    col = metric_opts[m]
    figc = px.scatter(climate, x="year", y=col,
                      labels={col: m, "year": "Year"}, title=f"Ulaanbaatar: {m}, {climate.year.min()}–{climate.year.max()}")
    figc.update_traces(marker=dict(size=6, color="#4C8BB0"))
    slope, intercept = np.polyfit(climate.year, climate[col], 1)       # least-squares trend
    figc.add_scatter(x=climate.year, y=slope * climate.year + intercept, mode="lines",
                     line=dict(color="#E4572E", width=3), name="Trend")
    roll = climate[col].rolling(10, center=True, min_periods=5).mean()
    figc.add_scatter(x=climate.year, y=roll, mode="lines",
                     line=dict(color="#F2C14E", width=2, dash="dot"), name="10-year average")
    figc.add_vline(x=by, line_dash="dash", line_color="black", annotation_text="You were born")
    figc.update_layout(height=400, legend=dict(orientation="h", y=1.12))
    st.plotly_chart(figc, use_container_width=True)
    st.caption(f"Red line: least-squares trend, {slope * 10:+.2f} per decade. "
               "Yellow dotted line: 10-year rolling average.")

    # Month x decade heatmap
    weather_full = weather[weather.year <= climate.year.max()].copy()
    weather_full["decade"] = (weather_full.year // 10 * 10).astype(str) + "s"
    heat = weather_full.pivot_table(index="decade", columns="month", values="temp_mean_c", aggfunc="mean")
    heat.columns = MONTHS
    figh = px.imshow(heat.round(1), text_auto=True, aspect="auto", color_continuous_scale="RdBu_r",
                     labels=dict(color="°C", x="Month", y="Decade"),
                     title="Average temperature by month and decade")
    figh.update_layout(height=420)
    st.plotly_chart(figh, use_container_width=True)
    jan = heat["Jan"]
    st.caption(f"January averaged {jan.iloc[0]:.1f} °C in the {jan.index[0]} "
               f"and {jan.iloc[-1]:.1f} °C in the {jan.index[-1]}.")

# ================================================================ TAB 4: about the data
with tab_data:
    st.subheader("Where the data comes from")
    st.markdown(
        """
| Dataset | Source | Coverage |
|---|---|---|
| Ulaanbaatar daily weather | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis, ECMWF) | 1940 to about a week ago, one row per day |
| Mongolia indicators | [World Bank Open Data API](https://data.worldbank.org/country/mongolia) | 1960 to the latest published year |

**How the data was prepared** (`fetch_data.py` and this app):
1. Weather downloaded in 20-year chunks in Ulaanbaatar time, renamed to clear column names, duplicates and unpublished days removed.
2. A **1961–1990 baseline** was computed for each calendar day; each day's **anomaly** is its difference from that baseline.
3. Daily data aggregated to **yearly** values (average, coldest night, hottest day, −30 °C days, total snow). Years with fewer than 360 days are left out.
4. A 10-year rolling average and linear trend lines (least squares) show long-term change.
5. World Bank indicators stored in **long format** (year, indicator, value) and pivoted to wide for analysis.
   When your birth year has no value, the nearest year with data is used and shown in the label.
6. Inflation calculator: `today's value = amount × CPI(latest) ÷ CPI(birth year)`.
        """
    )
    st.subheader("Data dictionary")
    st.dataframe(pd.DataFrame([
        ("date", "Day (Ulaanbaatar time)", "date"),
        ("temp_mean_c / temp_max_c / temp_min_c", "Daily average / highest / lowest air temperature at 2 m", "°C"),
        ("precip_mm", "Total precipitation", "mm"),
        ("snow_cm", "Total snowfall", "cm"),
        ("wind_max_kmh", "Strongest wind at 10 m", "km/h"),
        ("weather_code", "WMO weather code, translated to words in the app", "code"),
        ("anomaly_c", "Difference from the 1961–1990 average for that calendar day", "°C"),
    ], columns=["Column", "Meaning", "Unit"]), hide_index=True, use_container_width=True)
    st.dataframe(ind_meta.reset_index().rename(columns={"indicator": "Column", "label": "Meaning",
                                                        "unit": "Unit", "wb_code": "World Bank code"}),
                 hide_index=True, use_container_width=True)

    st.subheader("Download the cleaned data")
    d1, d2 = st.columns(2)
    d1.download_button("⬇️ UB daily weather (CSV)", (DATA / "ub_weather_daily.csv").read_bytes(),
                       "ub_weather_daily.csv", "text/csv")
    d2.download_button("⬇️ Mongolia indicators (CSV)", (DATA / "mongolia_indicators.csv").read_bytes(),
                       "mongolia_indicators.csv", "text/csv")
    with st.expander("Preview the weather data"):
        st.dataframe(weather.drop(columns=["clim_1961_1990"]).tail(200), use_container_width=True)
