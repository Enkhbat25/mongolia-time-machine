"""🎂 Mongolia Time Machine
How unusual was the weather on your birthday, and how have Ulaanbaatar's climate and
Mongolia's development indicators changed over the years for which data exists?
"""
import re
from calendar import isleap
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data"
WEATHER_CSV = DATA / "ub_weather_daily.csv"
INDICATOR_CSV = DATA / "mongolia_indicators.csv"
SNAPSHOT_DATE = "6 December 2026"
ORANGE, BLUE, GREY = "#E4572E", "#4C8BB0", "#9DB4C0"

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


# ================================================================ data loading + validation
@st.cache_data
def load_weather(_mtime):
    """`_mtime` is the file's modification time, so a replaced CSV invalidates the cache."""
    df = pd.read_csv(WEATHER_CSV, parse_dates=["date"])
    required = {"date", "temp_mean_c", "temp_max_c", "temp_min_c", "precip_mm",
                "snow_cm", "wind_max_kmh", "weather_code"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"weather file is missing columns: {sorted(missing)}")
    if df.date.duplicated().any():
        raise ValueError("weather file has duplicate dates")
    df = df.sort_values("date").reset_index(drop=True)
    df["year"], df["month"], df["day"] = df.date.dt.year, df.date.dt.month, df.date.dt.day
    df["weather"] = df.weather_code.map(WEATHER_CODES).fillna("—")
    # Daily anomaly: difference from the 1961-1990 average for the same calendar day
    base = df[(df.year >= 1961) & (df.year <= 1990)]
    clim = base.groupby(["month", "day"]).temp_mean_c.mean().rename("clim_1961_1990")
    df = df.join(clim, on=["month", "day"])
    df["anomaly_c"] = df.temp_mean_c - df.clim_1961_1990
    return df


@st.cache_data
def load_indicators(_mtime):
    long = pd.read_csv(INDICATOR_CSV)
    if long.duplicated(["year", "indicator"]).any():
        raise ValueError("indicator file has more than one value for the same indicator and year")
    wide = long.pivot(index="year", columns="indicator", values="value")
    meta = long.drop_duplicates("indicator").set_index("indicator")[["label", "unit", "wb_code"]]
    return long, wide, meta


@st.cache_data
def yearly_climate(df):
    """Yearly summaries, using only COMPLETE calendar years (365 or 366 days)."""
    counts = df.groupby("year").date.nunique()
    expected = pd.Series([366 if isleap(int(y)) else 365 for y in counts.index], index=counts.index)
    complete = counts.index[counts.eq(expected)]
    d = df[df.year.isin(complete)]
    return d.groupby("year").agg(
        temp_mean_c=("temp_mean_c", "mean"),
        coldest_c=("temp_min_c", "min"),
        hottest_c=("temp_max_c", "max"),
        snow_cm=("snow_cm", "sum"),
        precip_mm=("precip_mm", "sum"),
        days_below_minus30=("temp_min_c", lambda s: int((s <= -30).sum())),
        days_above_30=("temp_max_c", lambda s: int((s >= 30).sum())),
    ).reset_index()


try:
    weather = load_weather(WEATHER_CSV.stat().st_mtime)
    ind_long, ind, ind_meta = load_indicators(INDICATOR_CSV.stat().st_mtime)
except (FileNotFoundError, ValueError, pd.errors.ParserError) as err:
    st.error(f"The data files could not be loaded: {err}. Run `python fetch_data.py` to rebuild them.")
    st.stop()

climate = yearly_climate(weather)
first_day, last_day = weather.date.min().date(), weather.date.max().date()


# ================================================================ analysis helpers
def series_of(key):
    return ind[key].dropna().sort_index() if key in ind else pd.Series(dtype=float)


def start_point(key, year):
    """First observation in or after `year` (so 'since you were born' never uses an earlier year)."""
    s = series_of(key)
    after = s[s.index >= year]
    if after.empty:
        return None, None
    return int(after.index[0]), float(after.iloc[0])


def change_label(key, y0, v0, y1, v1):
    """Describe a change in the indicator's own unit; never divide by a zero baseline."""
    if y0 == y1:
        return "Only one year of data so far"
    diff = v1 - v0
    if key in {"urban_pct", "internet_pct"}:
        return f"{diff:+.1f} pp since {y0}"            # pp = percentage points
    if key == "mobile_per100":
        return f"{diff:+.0f} per 100 since {y0}"
    if key == "life_expectancy":
        return f"{diff:+.1f} years since {y0}"
    if v0 == 0:
        return f"Up from zero in {y0}"
    return f"{100 * diff / v0:+.0f}% since {y0}"


def axis_title(key):
    label, unit = ind_meta.loc[key, "label"], ind_meta.loc[key, "unit"]
    return label if unit in label or unit == "index" else f"{label} ({unit})"


# ================================================================ sidebar
st.sidebar.title("🎂 Mongolia Time Machine")
birthday = st.sidebar.date_input(
    "When were you born?", value=date(2005, 3, 15),
    min_value=first_day, max_value=last_day, format="YYYY-MM-DD",
)
raw_name = st.sidebar.text_input("Your name (optional)", "", max_chars=30)
name = re.sub(r"[^\w\s\-'’.]", "", raw_name).strip()     # plain text only, no markdown
st.sidebar.caption(
    f"**Weather:** Ulaanbaatar (47.91°N, 106.88°E), {first_day:%Y-%m-%d} to {last_day:%Y-%m-%d}.  \n"
    "**Country indicators:** World Bank; each indicator starts and ends in a different year "
    "(see 📖 About the data)."
)
by = birthday.year
who = name or "you"

st.title("🎂 Mongolia Time Machine")
st.markdown(
    f"How unusual was the weather on **{birthday:%d %B %Y}**, the day {who} "
    f"{'were' if who == 'you' else 'was'} born, and how much have **Ulaanbaatar's climate** and "
    f"**Mongolia** changed since then?"
)

tab_bday, tab_then, tab_climate, tab_data = st.tabs(
    ["🎂 Your birthday", "🇲🇳 Mongolia then vs latest", "🌡️ UB climate", "📖 About the data"]
)

# ================================================================ TAB 1: birthday
with tab_bday:
    row = weather[weather.date == pd.Timestamp(birthday)]
    if row.empty:
        st.warning("No weather record for this date.")
    else:
        r = row.iloc[0]
        st.subheader(f"Ulaanbaatar on {birthday:%d %B %Y}: {r.weather}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Average temperature", f"{r.temp_mean_c:.1f} °C",
                  f"{r.anomaly_c:+.1f} °C vs 1961–1990 normal", delta_color="off",
                  help="The normal is the 1961–1990 average for this calendar day.")
        c2.metric("Low / High", f"{r.temp_min_c:.0f}°/{r.temp_max_c:.0f}°")
        c3.metric("Snow", f"{r.snow_cm:.1f} cm")
        c4.metric("Max wind", f"{r.wind_max_kmh:.0f} km/h")

        # Compare with the same calendar day in every OTHER year (ties counted separately)
        same = weather[(weather.month == birthday.month) & (weather.day == birthday.day)].copy()
        others = same.loc[same.year.ne(by), "temp_mean_c"].dropna()
        if others.empty:
            st.info("No other years are available for this calendar date.")
        else:
            colder = int(others.lt(r.temp_mean_c).sum())
            equal = int(others.eq(r.temp_mean_c).sum())
            warmer = int(others.gt(r.temp_mean_c).sum())
            tie_text = f", **{equal}** had the same temperature" if equal else ""
            st.info(
                f"Compared with {birthday.day} {birthday:%B} in **{len(others)} other years** "
                f"({same.year.min()}–{same.year.max()}): **{colder}** were colder{tie_text} "
                f"and **{warmer}** were warmer than your birthday."
                + (" (29 February only exists in leap years, so the sample is small.)"
                   if (birthday.month, birthday.day) == (2, 29) else "")
            )

        same["who"] = np.where(same.year == by, "Your birthday", "Other years")
        same["size"] = np.where(same.year == by, 16, 7)
        fig = px.scatter(same, x="year", y="temp_mean_c", color="who", symbol="who", size="size",
                         size_max=16,
                         color_discrete_map={"Your birthday": ORANGE, "Other years": GREY},
                         symbol_map={"Your birthday": "star", "Other years": "circle"},
                         hover_data={"anomaly_c": ":+.1f", "size": False, "who": False},
                         labels={"temp_mean_c": "Average temperature (°C)", "year": "Year",
                                 "who": "", "anomaly_c": "vs normal (°C)"},
                         title=f"Average temperature in Ulaanbaatar on every {birthday:%d %B}, "
                               f"{same.year.min()}–{same.year.max()}")
        fig.add_hline(y=r.clim_1961_1990, line_dash="dash", line_color=BLUE,
                      annotation_text=f"1961–1990 normal: {r.clim_1961_1990:.1f} °C",
                      annotation_position="bottom right")
        fig.update_layout(height=400, legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, width="stretch")

    # Lifetime weather numbers (all from the dataset)
    st.subheader(f"Ulaanbaatar weather in {'your' if who == 'you' else who + '’s'} lifetime so far")
    life_days = weather[weather.date >= pd.Timestamp(birthday)]
    coldest_day = life_days.loc[life_days.temp_min_c.idxmin()]
    hottest_day = life_days.loc[life_days.temp_max_c.idxmax()]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Days lived", f"{(date.today() - birthday).days:,}")
    k2.metric("Days at −30 °C or colder", f"{int((life_days.temp_min_c <= -30).sum()):,}")
    k3.metric("Coldest night you lived through", f"{coldest_day.temp_min_c:.1f} °C")
    k3.caption(f"on {coldest_day.date:%d %b %Y}")
    k4.metric("Hottest day you lived through", f"{hottest_day.temp_max_c:.1f} °C")
    k4.caption(f"on {hottest_day.date:%d %b %Y}")
    st.caption(f"Counted from your birthday to {last_day:%d %B %Y}, the last day in the weather data.")

# ================================================================ TAB 2: then vs latest
with tab_then:
    st.subheader(f"Mongolia in {by} vs the latest published year")
    st.caption("Each indicator is compared from the first year with data **in or after** your birth year "
               "to the latest year the World Bank has published. **pp** = percentage points: "
               "going from 9% to 85% is +76 pp, not a percent change.")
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
    for i, key in enumerate([k for k in show if k in ind]):
        s = series_of(key)
        y1, v1 = int(s.index[-1]), float(s.iloc[-1])
        y0, v0 = start_point(key, by)
        box = cols[i % 3]
        label = ind_meta.loc[key, "label"]
        if key == "gdp_per_capita":
            label += " (current US$)"
        if y0 is None:
            box.metric(label, fmt[key](v1))
            box.caption(f"Latest data is from {y1}, before your birth year, so there is no change to show yet.")
            continue
        box.metric(label, fmt[key](v1), change_label(key, y0, v0, y1, v1), delta_color="off")
        note = "" if y0 == by else f" (no data for {by}; first year after it)"
        # escape "$" so Streamlit markdown doesn't treat it as LaTeX
        box.caption(f"{y0}: {fmt[key](v0)}  →  {y1}: {fmt[key](v1)}{note}".replace("$", "\\$"))

    # ---------------- Inflation calculator
    st.divider()
    st.subheader("💸 What happened to your tögrög?")
    cpi = series_of("cpi")
    if cpi.empty or (cpi <= 0).any():
        st.warning("A valid consumer price index series is needed for this calculator.")
    else:
        a, b = st.columns([1, 2])
        years = [int(y) for y in cpi.index]
        end_year = years[-1]
        with a:
            if by in years:
                start_year = by
            else:
                reason = (f"Mongolia's price index starts in {years[0]}"
                          if by < years[0] else f"the price index ends in {end_year}")
                st.info(f"There is no price data for {by} ({reason}). Pick a year that has data.")
                start_year = st.selectbox("Starting year", years, index=0 if by < years[0] else len(years) - 1)
            amount = st.number_input(f"Amount in {start_year} (₮)", 1_000, 10_000_000, 10_000, step=1_000)
            ratio = cpi.loc[end_year] / cpi.loc[start_year]
            st.markdown(f"**₮{amount:,.0f}** in {start_year} buys the same as")
            st.metric(f"in {end_year}", f"₮{amount * ratio:,.0f}", f"prices × {ratio:.1f}",
                      delta_color="inverse")
            st.caption("today's value = amount × CPI(end year) ÷ CPI(start year). "
                       "Source: World Bank FP.CPI.TOTL. This is the national average; "
                       "your own prices may have changed differently.")

        infl = series_of("inflation_pct")
        if not infl.empty:
            infl = infl.reset_index()
            infl.columns = ["year", "inflation_pct"]
            shown = infl[infl.year >= max(min(by, infl.year.max()) - 5, infl.year.min())]
            shown = shown.assign(level=np.where(shown.inflation_pct > 10, "Above 10% a year", "10% or less"))
            figi = px.bar(shown, x="year", y="inflation_pct", color="level",
                          color_discrete_map={"Above 10% a year": ORANGE, "10% or less": BLUE},
                          labels={"inflation_pct": "Inflation (% per year)", "year": "Year", "level": ""},
                          title=f"Yearly inflation in Mongolia, {shown.year.min()}–{shown.year.max()}")
            if shown.year.min() <= by <= shown.year.max():
                figi.add_vline(x=by, line_dash="dash", line_color="white",
                               annotation_text="You were born", annotation_position="top")
            top = shown.loc[shown.inflation_pct.idxmax()]
            figi.add_annotation(x=top.year, y=top.inflation_pct, text=f"{top.inflation_pct:.0f}% in {int(top.year)}",
                                showarrow=True, arrowhead=2, ay=-30)
            figi.update_layout(height=360, legend=dict(orientation="h", y=1.12))
            b.plotly_chart(figi, width="stretch")

    # ---------------- Explore any indicator (gaps shown, not hidden)
    st.divider()
    st.subheader("📈 Explore an indicator over time")
    options = {ind_meta.loc[k, "label"]: k for k in ind.columns}
    keys = list(options.values())
    pick = st.selectbox("Indicator", list(options),
                        index=keys.index("gdp_per_capita") if "gdp_per_capita" in keys else 0)
    key = options[pick]
    s = series_of(key)
    full = s.reindex(range(int(s.index.min()), int(s.index.max()) + 1))   # missing years -> NaN
    gaps = [int(y) for y in full[full.isna()].index]
    figt = go.Figure(go.Scatter(x=full.index, y=full.values, mode="lines+markers", connectgaps=False,
                                line=dict(color=BLUE, width=2), marker=dict(size=5),
                                hovertemplate="%{x}: %{y:,.2f}<extra></extra>"))
    first_y, last_y = int(s.index[0]), int(s.index[-1])
    if by <= last_y:
        figt.add_vrect(x0=max(by, first_y), x1=last_y, fillcolor=ORANGE, opacity=0.07, line_width=0)
    if first_y <= by <= last_y:
        figt.add_vline(x=by, line_dash="dash", line_color=ORANGE,
                       annotation_text="You were born", annotation_position="top left")
    figt.update_layout(title=f"Mongolia: {pick}, {first_y}–{last_y}", height=380,
                       xaxis_title="Year", yaxis_title=axis_title(key))
    st.plotly_chart(figt, width="stretch")
    gap_text = (f" No data for {len(gaps)} year(s): {', '.join(map(str, gaps))} (shown as breaks in the line)."
                if gaps else " No missing years in this range.")
    note = "" if by <= last_y else f" Your birth year ({by}) is after the latest data."
    st.caption(f"Data from {first_y} to {last_y}.{gap_text}{note} "
               f"Source: World Bank {ind_meta.loc[key, 'wb_code']}.")

# ================================================================ TAB 3: climate
UNITS = {"temp_mean_c": "°C", "coldest_c": "°C", "hottest_c": "°C", "days_below_minus30": "days",
         "days_above_30": "days", "snow_cm": "cm", "precip_mm": "mm"}

with tab_climate:
    st.subheader("Is Ulaanbaatar getting warmer?")
    st.caption(f"All yearly figures use complete calendar years only "
               f"({climate.year.min()}–{climate.year.max()}). Reference period: 1961–1990.")
    before = climate[(climate.year >= 1961) & (climate.year <= 1990)]
    life = climate[climate.year >= by]
    c1, c2, c3 = st.columns(3)
    c1.metric("Average year, 1961–1990", f"{before.temp_mean_c.mean():.1f} °C",
              help=f"Mean of {len(before)} complete years.")
    if life.empty:
        c2.info(f"No complete calendar year from {by} onward yet, so there is no 'since you were born' "
                f"average. The full history is shown below.")
    else:
        span = f"{life.year.min()}–{life.year.max()}" if len(life) > 1 else f"{life.year.min()}"
        c2.metric(f"Average year, {span}", f"{life.temp_mean_c.mean():.1f} °C",
                  f"{life.temp_mean_c.mean() - before.temp_mean_c.mean():+.1f} °C vs 1961–1990",
                  delta_color="inverse", help=f"Mean of {len(life)} complete year(s) from your birth year.")
        c3.metric(f"Days at −30 °C or colder per year, {span}", f"{life.days_below_minus30.mean():.0f} days",
                  f"{life.days_below_minus30.mean() - before.days_below_minus30.mean():+.0f} vs 1961–1990",
                  delta_color="off")

    # Warming stripes
    ref = before.temp_mean_c.mean()
    stripes = go.Figure(go.Heatmap(
        z=[climate.temp_mean_c - ref], x=climate.year, y=[""],
        colorscale="RdBu_r", zmid=0, showscale=True, colorbar=dict(title="°C vs<br>1961–90"),
        hovertemplate="%{x}: %{z:+.1f} °C vs 1961–1990<extra></extra>",
    ))
    if climate.year.min() <= by <= climate.year.max():
        stripes.add_vline(x=by, line_color="black", line_dash="dot")
    stripes.update_layout(title=f"Warming stripes: each stripe is one year, {climate.year.min()}–{climate.year.max()}",
                          height=220, margin=dict(t=50, b=20))
    st.plotly_chart(stripes, width="stretch")
    warm = climate.nlargest(5, "temp_mean_c").year.astype(int).tolist()
    recent = sum(y >= climate.year.max() - 19 for y in warm)
    st.caption(f"Blue = colder than the 1961–1990 average, red = warmer. "
               f"{recent} of the 5 warmest years were in the last 20 years: {', '.join(map(str, sorted(warm)))}.")

    # Yearly trend with an explicit period
    metric_opts = {
        "Average temperature (°C)": "temp_mean_c",
        "Coldest night of the year (°C)": "coldest_c",
        "Hottest day of the year (°C)": "hottest_c",
        "Days at −30 °C or colder": "days_below_minus30",
        "Days at +30 °C or hotter": "days_above_30",
        "Total snowfall (cm)": "snow_cm",
        "Total precipitation (mm)": "precip_mm",
    }
    m1, m2 = st.columns([2, 1])
    m = m1.selectbox("Show per year", list(metric_opts))
    scope = m2.radio("Trend period", ["All years", "Since my birth year"], horizontal=True)
    col, unit = metric_opts[m], UNITS[metric_opts[m]]
    data = climate if scope == "All years" else life
    if len(data) < 5:
        st.info(f"Only {len(data)} complete year(s) since {by}: too few for a trend. Switch to 'All years'.")
    else:
        period = f"{data.year.min()}–{data.year.max()}"
        figc = go.Figure()
        figc.add_scatter(x=data.year, y=data[col], mode="markers", name="Each year",
                         marker=dict(size=7, color=BLUE, symbol="circle"))
        slope, intercept = np.polyfit(data.year, data[col], 1)        # least-squares trend
        figc.add_scatter(x=data.year, y=slope * data.year + intercept, mode="lines",
                         line=dict(color=ORANGE, width=3), name=f"Trend: {slope * 10:+.2f} {unit}/decade")
        roll = data[col].rolling(10, center=True, min_periods=10).mean()   # full 10-year windows only
        if roll.notna().any():
            figc.add_scatter(x=data.year, y=roll, mode="lines", name="10-year average",
                             line=dict(color="#F2C14E", width=2, dash="dot"))
        if data.year.min() < by <= data.year.max():
            figc.add_vline(x=by, line_dash="dash", line_color="grey", annotation_text="You were born")
        figc.update_layout(title=f"Ulaanbaatar: {m}, {period}", height=420, xaxis_title="Year",
                           yaxis_title=m, legend=dict(orientation="h", y=1.12))
        st.plotly_chart(figc, width="stretch")
        st.caption(f"Trend fitted to {len(data)} complete years ({period}) by least squares: "
                   f"**{slope * 10:+.2f} {unit} per decade**. It describes the change; it does not explain the cause.")

    # Month x decade heatmap (complete years only; partial decades labelled with their real years)
    wf = weather[weather.year.isin(climate.year)].copy()
    wf["decade"] = wf.year // 10 * 10
    spans = wf.groupby("decade").year.agg(["min", "max", "nunique"])
    names = {d: (f"{d}s" if row["nunique"] == 10 else f"{row['min']}–{row['max']}") for d, row in spans.iterrows()}
    heat = wf.pivot_table(index="decade", columns="month", values="temp_mean_c", aggfunc="mean")
    heat.index = [names[d] for d in heat.index]
    heat.columns = MONTHS
    figh = px.imshow(heat.round(1), text_auto=True, aspect="auto", color_continuous_scale="RdBu_r",
                     labels=dict(color="°C", x="Month", y="Decade"),
                     title="Average temperature by month and decade")
    figh.update_layout(height=440)
    st.plotly_chart(figh, width="stretch")
    change = (heat.iloc[-1] - heat.iloc[0]).sort_values()
    st.caption(f"Comparing {heat.index[0]} with {heat.index[-1]}: {change.index[-1]} warmed the most "
               f"({change.iloc[-1]:+.1f} °C) and {change.index[0]} the least ({change.iloc[0]:+.1f} °C).")

# ================================================================ TAB 4: about the data
with tab_data:
    st.subheader("Purpose")
    st.markdown(
        "This app is for **Mongolian students and teachers**. It answers three questions:\n"
        "1. **How unusual was the weather on my birthday?** Compared with the same calendar day in every other year.\n"
        "2. **How has Mongolia changed since I was born?** Using World Bank indicators, in their own units.\n"
        "3. **Is Ulaanbaatar's climate changing?** Using complete years compared with 1961–1990."
    )

    st.subheader("Where the data comes from")
    st.markdown(
        f"""
| Dataset | Source | Details |
|---|---|---|
| Ulaanbaatar daily weather | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) | Default "best match" model: ECMWF reanalysis (ERA5 / ERA5-Land, with ECMWF IFS for recent years). One grid point at 47.91°N, 106.88°E, Asia/Ulaanbaatar time. Downloaded {SNAPSHOT_DATE}. |
| Mongolia indicators | [World Bank Open Data API](https://data.worldbank.org/country/mongolia) | 8 indicators for Mongolia (codes below). Downloaded {SNAPSHOT_DATE}. |

**Limits:** the weather is a modelled estimate for one point in the city, not a reading from a specific station or district.
Country indicators are national averages and cannot describe any single person's income, prices or internet access.
"""
    )

    st.subheader("Coverage and quality checks")
    w_days = (weather.date.max() - weather.date.min()).days + 1
    order_ok = bool((weather.temp_min_c <= weather.temp_mean_c).all() and (weather.temp_mean_c <= weather.temp_max_c).all())
    checks = pd.DataFrame([
        ("Weather rows", f"{len(weather):,} days, {first_day} to {last_day}"),
        ("Every day present between first and last date", "✅ yes" if w_days == len(weather) else f"❌ {w_days - len(weather)} missing"),
        ("Duplicate dates", "✅ none" if not weather.date.duplicated().any() else "❌ found"),
        ("Empty values in weather measurements",
         f"✅ {int(weather[['temp_mean_c', 'temp_min_c', 'temp_max_c', 'precip_mm', 'snow_cm', 'wind_max_kmh']].isna().sum().sum())}"),
        ("Daily minimum ≤ mean ≤ maximum", "✅ every day" if order_ok else "❌ violations found"),
        ("Complete calendar years used for yearly charts", f"{len(climate)} ({climate.year.min()}–{climate.year.max()}); incomplete years left out"),
        ("Duplicate indicator-year rows", "✅ none" if not ind_long.duplicated(["year", "indicator"]).any() else "❌ found"),
    ], columns=["Check", "Result"])
    st.dataframe(checks, hide_index=True, width="stretch")

    cov = []
    for k in ind.columns:
        s = series_of(k)
        rng = range(int(s.index.min()), int(s.index.max()) + 1)
        missing = [y for y in rng if y not in s.index]
        cov.append((ind_meta.loc[k, "label"], ind_meta.loc[k, "wb_code"], ind_meta.loc[k, "unit"],
                    f"{int(s.index.min())}–{int(s.index.max())}", len(s),
                    ", ".join(map(str, missing)) if missing else "none"))
    st.dataframe(pd.DataFrame(cov, columns=["Indicator", "World Bank code", "Unit", "Years", "Rows",
                                            "Missing years inside the range"]),
                 hide_index=True, width="stretch")
    st.caption("GDP per person is in current US dollars, so it also moves with prices and exchange rates. "
               "Inflation for 1993 is about 268%: this is real (the price shock after the end of the planned economy), not an error.")

    st.subheader("How the data was prepared")
    st.markdown(
        """
1. **Download** (`fetch_data.py`): weather in 20-year chunks (the free API allows about one chunk per minute), World Bank indicators per code.
2. **Clean:** clear column names, Ulaanbaatar time, duplicates and not-yet-published days removed; World Bank years with no value are left out.
3. **Validate** (this page, every time the app starts): no duplicate dates or indicator-years, every day present, min ≤ mean ≤ max.
4. **Daily baseline and anomaly:** the 1961–1990 average for each calendar day, joined back to every day; anomaly = that day − its normal.
5. **Yearly summaries:** only complete calendar years (365 or 366 days): average, coldest night, hottest day, days ≤ −30 °C and ≥ +30 °C, total snow and precipitation.
6. **Trends:** least-squares straight line (`numpy.polyfit`) shown per decade, plus a 10-year rolling average (full windows only).
7. **Indicators:** stored long (year, indicator, value), pivoted wide. "Since you were born" uses the first year with data in or after your birth year.
   Percent indicators change in **percentage points**, so a rise from 0% is never shown as "+0%".
8. **Inflation calculator:** `amount × CPI(end year) ÷ CPI(start year)`.
"""
    )
    if not row.empty:
        st.markdown(
            f"**Worked example for your birthday:** the 1961–1990 average for {birthday:%d %B} is "
            f"**{r.clim_1961_1990:.1f} °C**. On {birthday:%d %B %Y} the average was **{r.temp_mean_c:.1f} °C**, "
            f"so the anomaly is {r.temp_mean_c:.1f} − ({r.clim_1961_1990:.1f}) = **{r.anomaly_c:+.1f} °C**."
        )

    st.subheader("Data dictionary")
    st.dataframe(pd.DataFrame([
        ("date", "Day (Ulaanbaatar time)", "date"),
        ("temp_mean_c / temp_max_c / temp_min_c", "Daily average / highest / lowest air temperature at 2 m", "°C"),
        ("precip_mm", "Total precipitation", "mm"),
        ("snow_cm", "Total snowfall", "cm"),
        ("wind_max_kmh", "Strongest wind at 10 m", "km/h"),
        ("weather_code", "WMO weather code, translated to words in the app", "code"),
        ("anomaly_c (computed)", "Difference from the 1961–1990 average for that calendar day", "°C"),
    ], columns=["Column", "Meaning", "Unit"]), hide_index=True, width="stretch")

    st.subheader("Download the cleaned data")
    d1, d2 = st.columns(2)
    d1.download_button("⬇️ UB daily weather (CSV)", WEATHER_CSV.read_bytes(), "ub_weather_daily.csv", "text/csv")
    d2.download_button("⬇️ Mongolia indicators (CSV)", INDICATOR_CSV.read_bytes(), "mongolia_indicators.csv", "text/csv")
    with st.expander("Preview the weather data"):
        st.dataframe(weather.drop(columns=["clim_1961_1990"]).tail(200), width="stretch")
