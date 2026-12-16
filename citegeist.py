# citegeist_new.py
# next: add FWCI option to BCG charts

import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import colorcet as cc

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
    min_value=5, max_value=20, value=14
)

ref_mode = st.sidebar.radio(
    "Reference Lines",
    ["Both (Quadrants + Diagonal)", "BCG Quadrants Only", "Diagonal Trajectory (y = x)"],
)
quadrant_stat = st.sidebar.radio(
    "Quadrant Crosshair Baseline",
    ["Median", "Mean (Trimmed 95%)"],
    horizontal=True
)

agg_metric = st.sidebar.radio(
    "Topic Bubble Chart Metric",
    ["Median", "Mean"],
    horizontal=True
)
min_topic_papers = st.sidebar.slider(
    "Min Papers per Topic (Bubble & FWCI Charts)",
    min_value=1, max_value=20, value=3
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


def apply_reference_overlays(fig, ref_mode, qx, qy, min_val, max_val):
    """Adds diagonal trajectory line and/or BCG quadrant crosshairs + corner labels."""
    if "Diagonal" in ref_mode or "Both" in ref_mode:
        fig.add_shape(
            type="line", x0=min_val, y0=min_val, x1=max_val, y1=max_val,
            line=dict(color="royalblue", width=1.2, dash="dot")
        )

    if "Quadrants" in ref_mode or "Both" in ref_mode:
        fig.add_vline(x=qx, line_dash="dash", line_color="#666666", line_width=1.2)
        fig.add_hline(y=qy, line_dash="dash", line_color="#666666", line_width=1.2)
        
        corners = [
            (0.98, 0.98, "⭐ STARS", "right", "top"),
            (0.02, 0.98, "🌹💤 SLEEPING BEAUTIES", "left", "top"),
            (0.98, 0.02, "💥🍳 FLASH IN THE PANS", "right", "bottom"),
            (0.02, 0.02, "💀 NICHE / BACKLIST ", "left", "bottom"),
        ]
        for cx, cy, label, xanchor, yanchor in corners:
            fig.add_annotation(
                xref="paper", yref="paper", x=cx, y=cy, text=label,
                showarrow=False, xanchor=xanchor, yanchor=yanchor,
                font=dict(size=11, color="rgba(90, 90, 90, 0.65)")
            )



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
        "FWCI": w.get("fwci"),
        "DOI": w.get("doi", "")
    })

df = pd.DataFrame(rows)
df["Longevity Ratio"] = ((df["Long-Term Citations"] + 1) / (df["Early Citations"] + 1)).round(2)

# Calculate BCG Quadrant Thresholds
if quadrant_stat == "Median":
    x_thresh = df["Early Citations"].median()
    y_thresh = df["Long-Term Citations"].median()
else:
    x_thresh = df[df["Early Citations"] <= df["Early Citations"].quantile(0.95)]["Early Citations"].mean()
    y_thresh = df[df["Long-Term Citations"] <= df["Long-Term Citations"].quantile(0.95)]["Long-Term Citations"].mean()

def assign_quadrant(row):
    high_x = row["Early Citations"] >= x_thresh
    high_y = row["Long-Term Citations"] >= y_thresh
    if high_x and high_y:
        return "Stars (High Hype, High Longevity)"
    elif not high_x and high_y:
        return "Sleeping Beauties (Low Hype, High Longevity)"
    elif high_x and not high_y:
        return "Flash in the Pans (High Hype, Low Longevity)"
    else:
        return "Niche / Low-Volume (Low Hype, Low Longevity)"

df["Quadrant"] = df.apply(assign_quadrant, axis=1)

# --- COLORCET PALETTE SETUP ---
plot_df = df.copy()
if color_by in ["Primary Topic", "Subfield"]:
    top_cats = list(plot_df[color_by].value_counts().nlargest(top_n_topics).index)
    plot_df["Color Group"] = plot_df[color_by].where(plot_df[color_by].isin(top_cats), "Other")
    category_order = top_cats + (["Other"] if "Other" in plot_df["Color Group"].values else [])
else:
    category_order = sorted(plot_df["Year"].unique())
    plot_df["Color Group"] = plot_df["Year"]

glasbey_colors = cc.glasbey_dark[:len(category_order)]
color_map = {cat: glasbey_colors[i] for i, cat in enumerate(category_order) if cat != "Other"}
if "Other" in category_order:
    color_map["Other"] = "#D3D3D3"

if use_log:
    plot_df["X_Val"] = plot_df["Early Citations"] + 1
    plot_df["Y_Val"] = plot_df["Long-Term Citations"] + 1
    qx, qy = x_thresh + 1, y_thresh + 1
else:
    plot_df["X_Val"] = plot_df["Early Citations"]
    plot_df["Y_Val"] = plot_df["Long-Term Citations"]
    qx, qy = x_thresh, y_thresh

# --- 1. PAPER-LEVEL BCG QUADRANT SCATTER PLOT ---
st.subheader(f"1. Paper-Level BCG Matrix ({quadrant_stat} Cutoffs: Early = {x_thresh:.1f}, Long-Term = {y_thresh:.1f})")

fig = px.scatter(
    plot_df,
    x="X_Val",
    y="Y_Val",
    hover_name="Title",
    hover_data={
        "First Author": True,
        "Year": True,
        "Primary Topic": True,
        "Quadrant": True,
        "FWCI": True,
        "Early Citations": True,
        "Long-Term Citations": True,
        "X_Val": False,
        "Y_Val": False,
        "Color Group": False
    },
    color="Color Group",
    category_orders={"Color Group": category_order},
    color_discrete_map=color_map,
    log_x=use_log,
    log_y=use_log,
    template="plotly_white",
    opacity=0.82,
    height=580
)

max_val = max(plot_df["X_Val"].max(), plot_df["Y_Val"].max(), 10)
min_val = 1 if use_log else 0
apply_reference_overlays(fig, ref_mode, qx, qy, min_val, max_val)


fig.update_traces(marker=dict(size=9, line=dict(width=0.5, color="DarkSlateGrey")))
fig.update_layout(
    legend_title_text=color_by,
    xaxis_title=f"Early 'Hype' Citations (Yr 0 to Yr {early_end})" + (" [Log +1]" if use_log else ""),
    yaxis_title=f"Long-Term 'Longevity' Citations (Yr {late_start}+)" + (" [Log +1]" if use_log else "")
)

st.plotly_chart(fig, use_container_width=True)

# --- 2. AGGREGATE PRIMARY TOPIC BUBBLE CHART ---
st.divider()
st.subheader(f"2. Topic-Level BCG Landscape ({agg_metric} Citations, Bubble Size = Paper Count)")

agg_func = "median" if agg_metric == "Median" else "mean"
topic_agg = (
    df.groupby("Primary Topic")
    .agg(
        Articles=("Title", "count"),
        Early=("Early Citations", agg_func),
        Long_Term=("Long-Term Citations", agg_func),
        Median_FWCI=("FWCI", "median"),
        Mean_FWCI=("FWCI", "mean"),
        Median_Longevity_Ratio=("Longevity Ratio", "median")
    )
    .reset_index()
)
topic_agg = topic_agg[topic_agg["Articles"] >= min_topic_papers].copy()
topic_agg["Early"] = topic_agg["Early"].round(1)
topic_agg["Long_Term"] = topic_agg["Long_Term"].round(1)
topic_agg["Median_FWCI"] = topic_agg["Median_FWCI"].round(2)
topic_agg["Mean_FWCI"] = topic_agg["Mean_FWCI"].round(2)

topic_agg["Color Group"] = topic_agg["Primary Topic"].where(
    topic_agg["Primary Topic"].isin(color_map.keys()), "Other"
)

if not topic_agg.empty:
    bx_thresh = topic_agg["Early"].median()
    by_thresh = topic_agg["Long_Term"].median()

    fig_bubble = px.scatter(
        topic_agg,
        x="Early",
        y="Long_Term",
        size="Articles",
        size_max=48,
        color="Color Group",
        color_discrete_map=color_map,
        hover_name="Primary Topic",
        hover_data={
            "Articles": True,
            "Early": True,
            "Long_Term": True,
            "Median_FWCI": True,
            "Mean_FWCI": True,
            "Color Group": False
        },
        text="Primary Topic",
        template="plotly_white",
        height=550
    )
    
    b_max = max(topic_agg["Early"].max(), topic_agg["Long_Term"].max(), 5)
    apply_reference_overlays(fig_bubble, ref_mode, bx_thresh, by_thresh, 0, b_max)

    fig_bubble.update_traces(
        textposition="top center",
        textfont=dict(size=10, color="#333333"),
        marker=dict(opacity=0.82, line=dict(width=1, color="DarkSlateGrey"))
    )
    fig_bubble.update_layout(
        showlegend=False,
        xaxis_title=f"{agg_metric} Early 'Hype' Citations (Yr 0 to Yr {early_end})",
        yaxis_title=f"{agg_metric} Long-Term 'Longevity' Citations (Yr {late_start}+)"
    )
    st.plotly_chart(fig_bubble, use_container_width=True)
else:
    st.info("No topics meet the minimum paper count threshold. Lower the slider in the sidebar.")

# --- 3. WITHIN-TOPIC FWCI OUTLIER DETECTOR ---
st.divider()
st.subheader("3. Within-Topic FWCI Outlier Detector")

with st.expander("Cheat Sheet: How to read FWCI & this chart (Click to expand)", expanded=False):
    st.markdown("""
    **What is FWCI (Field-Weighted Citation Impact)?**
    * **FWCI = 1.0** means the paper has been cited **exactly as expected** compared to similar articles worldwide (same publication year, document type, and OpenAlex topic).
    * **FWCI = 2.5** means it is cited **2.5× (150% more)** than the global average for that specific topic.
    * **FWCI = 0.5** means it has received **half** the expected citations for its field.

    **Why compare Paper FWCI against Topic Median FWCI?**
    * Raw citation counts punish slower-citing subfields (like *Protein Structure* or *Glycobiology*) compared to fast-moving fields (*Virology* or *Cancer*).
    * **Horizontal Strip Plot below:** Each dot is a paper in one of your journal's main topics. The **vertical black bar** marks your journal's **median FWCI** in that topic, and the **dashed line at 1.0** marks the global baseline.
    * **Dots far to the right** of their topic's black bar are your true **within-topic breakout stars**, even if their raw citation count isn't #1 overall.
    """)

fwci_df = df.dropna(subset=["FWCI"]).copy()
valid_topics = topic_agg.sort_values(by="Articles", ascending=False)["Primary Topic"].head(15).tolist()
fwci_sub = fwci_df[fwci_df["Primary Topic"].isin(valid_topics)].copy()

if not fwci_sub.empty:
    # Compute topic median FWCI and relative outperformance ratio
    topic_med_fwci = fwci_sub.groupby("Primary Topic")["FWCI"].transform("median")
    fwci_sub["Topic Median FWCI"] = topic_med_fwci.round(2)
    fwci_sub["Relative FWCI (Paper / Topic Median)"] = (fwci_sub["FWCI"] / topic_med_fwci.replace(0, 0.01)).round(2)

    fig_fwci = px.strip(
        fwci_sub,
        x="FWCI",
        y="Primary Topic",
        color="Quadrant",
        category_orders={"Primary Topic": valid_topics},
        hover_name="Title",
        hover_data={
            "First Author": True,
            "Year": True,
            "FWCI": True,
            "Topic Median FWCI": True,
            "Relative FWCI (Paper / Topic Median)": True,
            "Early Citations": True,
            "Long-Term Citations": True,
            "Primary Topic": False
        },
        stripmode="overlay",
        template="plotly_white",
        height=550
    )
    fig_fwci.update_traces(jitter=0.35, marker=dict(size=8, opacity=0.8, line=dict(width=0.5, color="DarkSlateGrey")))

    # Add global baseline (FWCI = 1.0)
    fig_fwci.add_vline(x=1.0, line_dash="dot", line_color="crimson", line_width=1.5, annotation_text="Global Avg (1.0)")

    # Overlay topic median markers
    med_markers = fwci_sub.groupby("Primary Topic")["FWCI"].median().reindex(valid_topics)
    fig_fwci.add_scatter(
        x=med_markers.values,
        y=med_markers.index,
        mode="markers",
        marker=dict(symbol="line-ns-open", size=16, color="black", line=dict(width=3)),
        name="Journal Topic Median FWCI",
        hoverinfo="skip"
    )

    fig_fwci.update_layout(
        xaxis_title="Field-Weighted Citation Impact (FWCI)",
        yaxis_title="",
        legend_title="BCG Quadrant"
    )
    st.plotly_chart(fig_fwci, use_container_width=True)

# --- 4. PORTFOLIO & OUTLIER TABLES ---
st.divider()
st.subheader("4. Top Within-Topic FWCI Outliers & Quadrant Summary")

q_col1, q_col2 = st.columns([1, 1.8])

with q_col1:
    st.markdown("**BCG Quadrant Distribution**")
    q_counts = df["Quadrant"].value_counts().reset_index()
    q_counts.columns = ["Quadrant", "Papers"]
    q_counts["Share (%)"] = (q_counts["Papers"] / len(df) * 100).round(1)
    st.dataframe(q_counts, hide_index=True, use_container_width=True)

with q_col2:
    st.markdown("**Top Breakout Papers Relative to Their Topic Median FWCI**")
    if not fwci_sub.empty:
        top_rel = fwci_sub.sort_values(by="Relative FWCI (Paper / Topic Median)", ascending=False).head(10)
        st.dataframe(
            top_rel[["Year", "Title", "Primary Topic", "FWCI", "Topic Median FWCI", "Relative FWCI (Paper / Topic Median)", "Quadrant"]],
            hide_index=True,
            use_container_width=True
        )
