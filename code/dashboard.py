"""Global Hits dashboard - reads the pipeline's output and visualizes it.

Run:  streamlit run code/dashboard.py
(Run `python code/project.py` first, or press "Refresh data" in the sidebar.)
"""
import subprocess
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

from pipeline import config

# Colors: one blue for single-series bars, a light->dark blue ramp for ordered
# categories (song age) and the rank heatmap.
BLUE = "#257de0"
AGE_COLORS = {
    "< 3 months": "#84b9f3",
    "3-12 months": "#338ced",
    "1-5 years": "#1b64be",
    "5+ years": "#0e3d7e",
}
AGE_ORDER = list(AGE_COLORS)
HEAT_SCALE = ["#0e3d7e", "#257de0", "#84b9f3", "#cce3fd"]   # rank 1 = darkest

st.set_page_config(page_title="Global Hits", page_icon="🎵", layout="wide")


# --- data ------------------------------------------------------------------------
@st.cache_data
def load_data(path):
    """Read the pipeline output once; Streamlit reuses it on every rerun."""
    df = pd.read_csv(path, dtype={"track_id": str}, parse_dates=["release_date"])
    df["age_group"] = pd.Categorical(df["age_group"], categories=AGE_ORDER, ordered=True)
    return df


@st.cache_data
def load_history(path):
    return pd.read_csv(path, dtype={"track_id": str})


def style(fig, height=420):
    """Shared Plotly styling: quiet axes, no legend title, tight margins."""
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10),
                      legend_title_text="", bargap=0.25)
    fig.update_xaxes(showgrid=False)
    return fig


# --- sidebar: refresh -----------------------------------------------------------
with st.sidebar:
    st.header("Pipeline")
    st.caption("Downloads today's charts, looks up track details, and rebuilds the data.")
    if st.button("Refresh data", type="primary"):
        with st.spinner("Running python code/project.py ..."):
            result = subprocess.run([sys.executable, str(config.ROOT / "code" / "project.py")],
                                    capture_output=True, text=True, cwd=config.ROOT)
        if result.returncode == 0:
            st.cache_data.clear()
            st.success("Data refreshed.")
        else:
            st.error("Pipeline failed - see log below.")
        st.code(result.stderr[-3000:] or result.stdout[-3000:], language="text")

if not config.LATEST_CSV.exists():
    st.warning("No data yet. Run `python code/project.py` or press **Refresh data**.")
    st.stop()

data = load_data(config.LATEST_CSV)

# --- header + filters -----------------------------------------------------------
st.title("🎵 Global Hits")
st.write(
    "Which songs are big **everywhere**, and which are local? Top iTunes songs in "
    f"{data['country'].nunique()} countries, enriched with track details from the "
    "iTunes Lookup API."
)

all_countries = sorted(data["country"].unique())
f1, f2 = st.columns([3, 1])
countries = f1.multiselect("Countries", all_countries, default=all_countries)
hide_holiday = f2.toggle("Hide holiday songs", value=False)

df = data[data["country"].isin(countries)]
if hide_holiday:
    df = df[df["genre"] != "Holiday"]
if df.empty:
    st.info("Pick at least one country.")
    st.stop()

# --- headline numbers -------------------------------------------------------------
top_song = (df.groupby(["title", "artist"])["country"].nunique()
            .sort_values(ascending=False))
k1, k2, k3, k4 = st.columns(4)
k1.metric("Countries", df["country"].nunique())
k2.metric("Unique songs", df["track_id"].nunique())
k3.metric("Holiday songs", f"{(data[data['country'].isin(countries)]['genre'] == 'Holiday').mean():.0%}",
          help="Share of all chart spots held by Christmas/holiday songs")
k4.metric("Most widespread hit", f"{top_song.iloc[0]} of {df['country'].nunique()}",
          help=f"{top_song.index[0][0]} - {top_song.index[0][1]}")
st.caption(f"Most widespread hit: **{top_song.index[0][0]}** by {top_song.index[0][1]}")

tab_global, tab_country, tab_table, tab_history = st.tabs(
    ["Global hits", "By country", "Data table", "History"])

# --- tab 1: songs that chart in many countries -----------------------------------
with tab_global:
    st.subheader("Songs charting in the most countries")
    spread = (df.groupby(["track_id", "title", "artist"], as_index=False)
              .agg(countries=("country", "nunique"), best_rank=("rank", "min"),
                   avg_rank=("rank", "mean"))
              .sort_values(["countries", "avg_rank"], ascending=[False, True])
              .head(15))
    spread["song"] = spread["title"] + " - " + spread["artist"].str.slice(0, 30)
    fig = px.bar(spread, x="countries", y="song", orientation="h",
                 hover_data={"best_rank": True, "avg_rank": ":.1f", "song": False},
                 labels={"countries": "Number of countries", "song": ""},
                 color_discrete_sequence=[BLUE])
    fig.update_yaxes(categoryorder="array", categoryarray=spread["song"][::-1])
    st.plotly_chart(style(fig, 480), use_container_width=True)

    st.subheader("Where each of those songs ranks")
    st.caption("Darker = higher on that country's chart. Blank = not in the top "
               f"{int(data['rank'].max())}.")
    heat = (df[df["track_id"].isin(spread["track_id"])]
            .merge(spread[["track_id", "song"]], on="track_id")
            .pivot_table(index="song", columns="country", values="rank", aggfunc="min")
            .reindex(spread["song"]))
    fig = px.imshow(heat, color_continuous_scale=HEAT_SCALE, aspect="auto",
                    labels={"color": "Rank", "x": "", "y": ""}, text_auto=True)
    fig.update_xaxes(side="top")
    st.plotly_chart(style(fig, 520), use_container_width=True)

# --- tab 2: country comparisons --------------------------------------------------
with tab_country:
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Holiday share of each chart")
        base = data[data["country"].isin(countries)]
        holiday = (base.assign(holiday=base["genre"] == "Holiday")
                   .groupby("country", as_index=False)["holiday"].mean()
                   .sort_values("holiday"))
        fig = px.bar(holiday, x="holiday", y="country", orientation="h",
                     labels={"holiday": "Share of top songs", "country": ""},
                     color_discrete_sequence=[BLUE])
        fig.update_xaxes(tickformat=".0%")
        st.plotly_chart(style(fig), use_container_width=True)

    with c2:
        st.subheader("How old are the hits?")
        age = (df.groupby(["country", "age_group"], observed=False).size()
               .rename("songs").reset_index())
        age["share"] = age["songs"] / age.groupby("country")["songs"].transform("sum")
        # Sort countries by share of brand-new songs (most new at the top).
        newest = (age[age["age_group"] == AGE_ORDER[0]]
                  .sort_values("share")["country"].tolist())
        fig = px.bar(age, x="share", y="country", color="age_group", orientation="h",
                     category_orders={"age_group": AGE_ORDER},
                     color_discrete_map=AGE_COLORS,
                     labels={"share": "Share of charting songs", "country": "",
                             "age_group": "Released"})
        fig.update_xaxes(tickformat=".0%")
        fig.update_traces(marker_line_width=1, marker_line_color="white")
        fig.update_yaxes(categoryorder="array", categoryarray=newest)
        style(fig)
        fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                          margin=dict(t=70))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Top genres per country")
    genre_counts = (df.groupby(["country", "genre"]).size().rename("songs")
                    .reset_index().sort_values(["country", "songs"], ascending=[True, False]))
    top3 = genre_counts.groupby("country").head(3)
    top3_text = (top3.assign(label=top3["genre"] + " (" + top3["songs"].astype(str) + ")")
                 .groupby("country")["label"].apply(", ".join))
    st.dataframe(top3_text.rename("Top 3 genres (songs)"), use_container_width=True)

# --- tab 3: full table -----------------------------------------------------------
with tab_table:
    cols = ["country", "rank", "title", "artist", "genre", "release_date",
            "duration_min", "countries_charting", "track_url"]
    st.dataframe(
        df[cols].sort_values(["country", "rank"]),
        use_container_width=True, hide_index=True,
        column_config={"track_url": st.column_config.LinkColumn("iTunes", display_text="open"),
                       "release_date": st.column_config.DateColumn("released")},
    )
    st.download_button("Download CSV", df[cols].to_csv(index=False),
                       file_name="global_hits.csv", mime="text/csv")

# --- tab 4: history -------------------------------------------------------------
with tab_history:
    if not config.HISTORY_CSV.exists():
        st.info("No history file yet.")
    else:
        hist = load_history(config.HISTORY_CSV)
        days = hist["snapshot_date"].nunique()
        if days < 2:
            st.info(f"History has {days} day so far. Run the pipeline on more days "
                    "(e.g. a daily scheduled task) to see songs move up and down the charts.")
        else:
            hist["song"] = hist["title"] + " - " + hist["artist"]
            song = st.selectbox("Song", sorted(hist["song"].unique()))
            one = hist[(hist["song"] == song) & hist["country"].isin(countries)]
            fig = px.line(one, x="snapshot_date", y="rank", color="country", markers=True,
                          labels={"snapshot_date": "Date", "rank": "Chart position"})
            fig.update_yaxes(autorange="reversed")   # rank 1 at the top
            st.plotly_chart(style(fig), use_container_width=True)

st.caption("Sources: iTunes Top Songs RSS feed (per country) and iTunes Lookup API. "
           "Built with requests, pandas, Streamlit and Plotly.")
