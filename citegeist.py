import streamlit as st
import requests
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Journal Hype vs. Longevity", layout="wide")

BASE_URL = "https://" + "api.openalex.org"

# --- SIDEBAR CONTROLS ---
st.sidebar.header("Journal & API Settings")
journal_query = st.sidebar.text_input(
    "Journal Name or ISSN",
    value="1083-351X",
    help="Enter an ISSN (e.g., 1083-351X) or search by journal title."
)
api_key = st.sidebar.text_input(
    "OpenAlex API Key (Optional)",
    type="password",
    help="Optional. Increases rate limits if you have an OpenAlex key."
)
email = st.sidebar.text_input("Email (Polite Pool)", value="eic@example.com")

st.sidebar.divider()
st.sidebar.header("Time & Citation Windows")
year_range = st.sidebar.slider("Publication Years", 2000, 2024, (2020, 2021))
early_end = st.sidebar.slider(
    "Early 'Hype' Window (Years after pub)",
    min_value=0, max_value=3, value=1
)
late_start = st.sidebar.slider(
    "Long-Term 'Longevity' Starts (Years after pub)",
    min_value=2, max_value=10, value=3
)
max_pages = st.sidebar.slider("Max Papers to Fetch (x200)", 1, 25, 5)

st.sidebar.divider()
st.sidebar.header("Chart & Taxonomy Options")
color_by = st.sidebar.selectbox(
    "Color Scatter Plot By",
    ["Primary Topic", "Subfield", "Year"]
)
top_n_topics = st.sidebar.slider(
    "Top N Topics in Legend (rest grouped as 'Other')",
    min_value=3, max_value=15, value=8
)
use_log = st.sidebar.checkbox("Use Log Scale (+1) for Scatter Axes", value=False)


# --- HELPER FUNCTIONS ---
@st.cache_data(show_spinner=False)
def resolve_journal(query, api_key, email):
    params = {"mailto": email, "per-page": 1}
    if api_key:
        params["api_key"] = api_key

    clean_q = query.strip()
    if len(clean_q) == 9 and "-" in clean_q:
        params["filter"] = f"issn:{clean_q}"
    else:
        params["search"] = clean_q

    r = requests.get(BASE_URL + "/sources", params=params).json()
    results = r.get("results", [])
    if not results:
        return None, None
    return results[0]["id"], results[0]["display_name"]


@st.cache_data(show_spinner=False)
def fetch_works(source_id, start_year, end_year, max_pages, api_key, email):
    url = BASE_URL + "/works"
    params = {
        "filter": f"primary_location.source.id:{source_id},publication_year:{start_year}-{end_year},type:article",
        "per-page": 200,
        "mailto": email
    }
    if api_key:
        params["api_key"] = api_key

    works = []
    cursor = "*"
    for _ in range(max_pages):
        params["cursor"] = cursor
        r = requests.get(url, params=params).json()
        results = r.get("results", [])
        if not results:
            break
        works.extend(results)
        cursor = r.get("meta", {}).get("next_cursor")
        if not cursor:
            break
    return works


# --- MAIN APP ---
if not journal_query.strip():
    st.info("Enter a journal name or ISSN in the sidebar to begin.")
    st.stop()

with st.spinner("Resolving journal..."):
    source_id, source_name = resolve_journal(journal_query, api_key, email)

if not source_id:
    st.error(f"Could not find a journal matching '{journal_query}'. Try an exact ISSN.")
    st.stop()

st.title("👻CITEGEIST")
st.subheader(f"Hype vs. Longevity: {source_name}")
st.caption(f"Articles published **{year_range[0]}–{year_range[1]}** | Early = **Yr 0–{early_end}** | Long-Term = **Yr {late_start}+**")

with st.spinner(f"Fetching up to {max_pages * 200} articles from OpenAlex..."):
    raw_works = fetch_works(source_id, year_range[0], year_range[1], max_pages, api_key, email)

if not raw_works:
    st.warning("No articles found for those filters. Try widening the year range.")
    st.stop()

rows = []
for w in raw_works:
    pub_year = w.get("publication_year")
    counts = {item["year"]: item["cited_by_count"] for item in w.get("counts_by_year", [])}

    early_cites = sum(c for y, c in counts.items() if pub_year <= y <= pub_year + early_end)
    late_cites = sum(c for y, c in counts.items() if y >= pub_year + late_start)

    authors = w.get("authorships", [])
    first_author = authors[0]["author"]["display_name"].split()[-1] if authors else "Unknown"

    # Extract OpenAlex Taxonomy: primary_topic, top-N topics (up to 3), and keywords
    p_topic_obj = w.get("primary_topic") or {}
    primary_topic = p_topic_obj.get("display_name", "Unclassified")
    subfield = (p_topic_obj.get("subfield") or {}).get("display_name", "Unclassified")

    topics_list = [t.get("display_name") for t in (w.get("topics") or []) if t.get("display_name")]
    keywords_list = [k.get("display_name") for k in (w.get("keywords") or []) if k.get("display_name")]

    rows.append({
        "Title": w.get("title", "Untitled"),
        "First Author": first_author,
        "Year": str(pub_year),
        "Primary Topic": primary_topic,
        "Subfield": subfield,
        "Top Topics": ", ".join(topics_list),
        "Keywords": ", ".join(keywords_list),
        "Keywords_List": keywords_list,
        "Early Citations": early_cites,
        "Long-Term Citations": late_cites,
        "Total Citations": w.get("cited_by_count", 0),
        "DOI": w.get("doi", "")
    })

df = pd.DataFrame(rows)
df["Longevity Ratio"] = ((df["Long-Term Citations"] + 1) / (df["Early Citations"] + 1)).round(2)

# Prepare color column (grouping tail categories into 'Other' for readability)
plot_df = df.copy()
if color_by in ["Primary Topic", "Subfield"]:
    top_cats = plot_df[color_by].value_counts().nlargest(top_n_topics).index
    plot_df["Color Group"] = plot_df[color_by].where(plot_df[color_by].isin(top_cats), "Other")
else:
    plot_df["Color Group"] = plot_df["Year"]

if use_log:
    plot_df["X_Val"] = plot_df["Early Citations"] + 1
    plot_df["Y_Val"] = plot_df["Long-Term Citations"] + 1
else:
    plot_df["X_Val"] = plot_df["Early Citations"]
    plot_df["Y_Val"] = plot_df["Long-Term Citations"]

# --- PLOTLY SCATTER ---
fig = px.scatter(
    plot_df,
    x="X_Val",
    y="Y_Val",
    hover_name="Title",
    hover_data={
        "First Author": True,
        "Year": True,
        "Primary Topic": True,
        "Top Topics": True,
        "Keywords": True,
        "Early Citations": True,
        "Long-Term Citations": True,
        "X_Val": False,
        "Y_Val": False,
        "Color Group": False
    },
    color="Color Group",
    log_x=use_log,
    log_y=use_log,
    template="plotly_white",
    opacity=0.8,
    height=600
)

max_val = max(plot_df["X_Val"].max(), plot_df["Y_Val"].max(), 10)
min_val = 1 if use_log else 0
fig.add_shape(
    type="line", x0=min_val, y0=min_val, x1=max_val, y1=max_val,
    line=dict(color="gray", width=1, dash="dash")
)
fig.update_traces(marker=dict(size=9, line=dict(width=0.5, color="DarkSlateGrey")))
fig.update_layout(
    legend_title_text=color_by,
    xaxis_title=f"Early 'Hype' Citations (Yr 0 to Yr {early_end})" + (" [Log +1]" if use_log else ""),
    yaxis_title=f"Long-Term 'Longevity' Citations (Yr {late_start}+)" + (" [Log +1]" if use_log else "")
)

st.plotly_chart(fig, use_container_width=True)

# --- TAXONOMY & KEYWORD BREAKDOWN ---
st.divider()
st.subheader("Editorial Portfolio: Hype vs. Longevity by Primary Topic")

topic_summary = (
    df.groupby("Primary Topic")
    .agg(
        Articles=("Title", "count"),
        Mean_Early=("Early Citations", "mean"),
        Mean_Long_Term=("Long-Term Citations", "mean"),
        Median_Longevity_Ratio=("Longevity Ratio", "median")
    )
    .reset_index()
    .sort_values(by="Articles", ascending=False)
)
topic_summary["Mean_Early"] = topic_summary["Mean_Early"].round(1)
topic_summary["Mean_Long_Term"] = topic_summary["Mean_Long_Term"].round(1)

t_col1, t_col2 = st.columns([1.2, 1])

with t_col1:
    st.dataframe(topic_summary, hide_index=True, use_container_width=True, height=350)

with t_col2:
    # Top Keywords by Mean Long-Term Citations (for keywords appearing at least 3 times)
    kw_exploded = df.explode("Keywords_List").dropna(subset=["Keywords_List"])
    if not kw_exploded.empty:
        kw_stats = (
            kw_exploded.groupby("Keywords_List")
            .agg(
                Count=("Title", "count"),
                Mean_Early=("Early Citations", "mean"),
                Mean_Long_Term=("Long-Term Citations", "mean")
            )
            .query("Count >= 3")
            .sort_values(by="Mean_Long_Term", ascending=False)
            .head(12)
            .reset_index()
        )
        fig_kw = px.bar(
            kw_stats,
            x=["Mean_Early", "Mean_Long_Term"],
            y="Keywords_List",
            orientation="h",
            barmode="group",
            title="Top Keywords (n ≥ 3): Early vs. Long-Term Mean Citations",
            template="plotly_white",
            height=350
        )
        fig_kw.update_layout(yaxis=dict(autorange="reversed"), yaxis_title="", xaxis_title="Mean Citations", legend_title="")
        st.plotly_chart(fig_kw, use_container_width=True)

# --- OUTLIER TABLES ---
st.divider()
active_df = df[df["Total Citations"] >= 10]
col1, col2 = st.columns(2)

with col1:
    st.subheader("Sleeping Beauties (Slow Burners)")
    beauties = active_df.sort_values(by="Longevity Ratio", ascending=False).head(10)
    st.dataframe(
        beauties[["Year", "Title", "Primary Topic", "Early Citations", "Long-Term Citations", "Longevity Ratio"]],
        hide_index=True,
        use_container_width=True
    )

with col2:
    st.subheader("Flash in the Pans (Fast Faders)")
    flashes = active_df.sort_values(by="Longevity Ratio", ascending=True).head(10)
    st.dataframe(
        flashes[["Year", "Title", "Primary Topic", "Early Citations", "Long-Term Citations", "Longevity Ratio"]],
        hide_index=True,
        use_container_width=True
    )
