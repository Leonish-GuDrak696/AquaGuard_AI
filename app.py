import streamlit as st
import plotly.graph_objects as go
import csv
import json
from pathlib import Path
from statistics import median
from src.data_engine import load_all
from src.intelligence import build_groundwater_intelligence
from src.analytics import (
    build_state_analytics,
    national_resource_overview,
)

st.set_page_config(
    page_title="AquaGuard AI",
    page_icon="A",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .block-container {padding-top: 1.5rem; padding-bottom: 2rem;}
    [data-testid="stMetric"] {
        background: #111c2e;
        border: 1px solid #263750;
        padding: 16px;
        border-radius: 10px;
    }
    .section-note {color: #8da4bd; font-size: 0.9rem;}
    [data-testid="stSidebar"] [data-testid="stButton"] > button {
        width: 100%;
        min-height: 48px;
        justify-content: flex-start;
        text-align: left;
        border-radius: 9px;
        padding: 0.65rem 0.85rem;
        font-size: 0.88rem;
        font-weight: 550;
        transition: background 140ms ease, border-color 140ms ease;
    }

    [data-testid="stSidebar"] [data-testid="stButton"] > button[kind="secondary"] {
        background: transparent;
        border: 1px solid #263750;
        color: #B8C8D9;
    }

    [data-testid="stSidebar"] [data-testid="stButton"] > button[kind="secondary"]:hover {
        background: #17283D;
        border-color: #398B9C;
        color: #F1FAFC;
    }

    [data-testid="stSidebar"] [data-testid="stButton"] > button[kind="primary"] {
        background: linear-gradient(105deg, #123C50, #14566A);
        border: 1px solid #35C6D3;
        color: #F4FEFF;
        box-shadow: inset 3px 0 0 #48D6DB;
    }

    .nav-heading {
        color: #7893AB;
        font-size: 0.70rem;
        font-weight: 700;
        letter-spacing: 1.5px;
        margin: 0.35rem 0 0.7rem 0;
    }
\n</style>
""", unsafe_allow_html=True)


from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv

load_dotenv()

from src.gemini_analyst import generate_grounded_answer


def load_core_intelligence():
    loaded_data = load_all()
    overview = national_resource_overview(loaded_data)
    intelligence = build_groundwater_intelligence(loaded_data["national"])
    return loaded_data, overview, intelligence


@st.cache_resource
def get_core_loader():
    # One shared loader and one shared future for the lifetime of this server.
    executor = ThreadPoolExecutor(
        max_workers=1,
        thread_name_prefix="aquaguard-loader",
    )
    future = executor.submit(load_core_intelligence)
    return executor, future

@st.cache_resource(show_spinner=False)
def read_analytics_csv(filename):
    file_path = Path('data/analytics') / filename
    if not file_path.exists():
        return []
    with file_path.open('r', encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))

@st.cache_resource(show_spinner=False)
def read_local_catalogue():
    file_path = Path('data/analytics/local_site_intelligence_catalogue.json')
    if not file_path.exists():
        return {'sites': [], 'methodology': {}}
    return json.loads(file_path.read_text(encoding='utf-8'))

eligible_districts = read_analytics_csv('district_three_season_eligible.csv')
january_trends = read_analytics_csv('january_district_trends.csv')
august_trends = read_analytics_csv('august_district_trends.csv')
pre_monsoon_trends = read_analytics_csv('pre_monsoon_district_trends.csv')
local_catalogue = read_local_catalogue()

st.sidebar.image("assets/aquaguard_mark.svg", width=64)
st.sidebar.markdown(
    "<div style='font-size:1.35rem;font-weight:700;letter-spacing:-0.5px;'>"
    "AquaGuard <span style='color:#35C6D3;'>AI</span></div>",
    unsafe_allow_html=True,
)
st.sidebar.caption("GROUNDWATER INTELLIGENCE")
st.sidebar.divider()

workspaces = [
    "Groundwater Intelligence Map",
    "Groundwater Trend & Prediction Engine",
    "AI Groundwater Analyst",
    "Conservation Intervention Planner",
]

if "active_page" not in st.session_state:
    st.session_state.active_page = workspaces[0]

st.sidebar.markdown(
    "<div class='nav-heading'>WORKSPACES</div>",
    unsafe_allow_html=True,
)

for index, workspace in enumerate(workspaces, start=1):
    selected = st.session_state.active_page == workspace
    if st.sidebar.button(
        f"{index:02d}   {workspace}",
        key=f"workspace_nav_{index}",
        type="primary" if selected else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_page = workspace
        st.rerun()

page = st.session_state.active_page

# Start expensive data preparation without blocking the workspace navigation.
# Shared across browser sessions and page reruns.
_loader_executor, app_load_future = get_core_loader()


def render_loading_status():
    if app_load_future.done():
        st.rerun()
    st.info("AquaGuard AI is preparing groundwater intelligence in the background...")
    st.caption("Your workspace navigation is ready. The selected workspace will open automatically when preparation finishes.")


if not app_load_future.done():
    if hasattr(st, "fragment"):
        loading_fragment = st.fragment(run_every=0.5)(render_loading_status)
        loading_fragment()
    else:
        st.info("Loading groundwater intelligence in the background...")
    st.stop()

try:
    data, national, national_intelligence = app_load_future.result()
except Exception as exc:
    st.error("AquaGuard AI could not finish loading its data.")
    st.exception(exc)
    st.stop()

st.sidebar.divider()
st.sidebar.caption("DATA COVERAGE")
st.sidebar.write("National resources: 2024")
st.sidebar.write("Regional groundwater levels: 2021–2024")
st.sidebar.write("Regional water quality: historical records")
st.sidebar.caption("Dataset dates vary by region and station.")


def metric_row(items):
    columns = st.columns(len(items))
    for column, (label, value, help_text) in zip(columns, items):
        column.metric(label, value, help=help_text)


def make_bar(labels, values, title, y_title):
    fig = go.Figure(go.Bar(
        x=labels,
        y=values,
        marker=dict(color="#22b8cf"),
        hovertemplate="%{x}<br>%{y:.2f}<extra></extra>",
    ))
    fig.update_layout(
        title=title,
        height=390,
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis_title=y_title,
        margin=dict(l=20, r=20, t=55, b=35),
    )
    return fig


def resource_value(row, key):
    value = row.get(key, "")
    try:
        return float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return None



def render_january_snapshot_map():
    snapshot = data["national"]["groundwater_levels_jan_2026"]
    records = snapshot.get("records", [])
    parsed = [
        r for r in records
        if r.get("quality_status") == "parsed"
        and r.get("latitude") is not None
        and r.get("longitude") is not None
        and r.get("level_m") is not None
    ]

    st.subheader("January 2026 groundwater observation map")
    st.caption(
        "Point locations from the 10 January 2026 snapshot. "
        "These are observed depths to water, not a continuous groundwater surface."
    )

    states = sorted({r["state"] for r in parsed if r.get("state")})
    selected_state = st.selectbox(
        "State / UT for map",
        ["All India"] + states,
        key="snapshot_map_state",
    )
    shown = parsed if selected_state == "All India" else [
        r for r in parsed if r.get("state") == selected_state
    ]

    metric_row([
        ("Parsed observations", f"{len(shown):,}", None),
        ("States / UTs in source", snapshot.get("stats", {}).get("states", 0), None),
        ("Districts in source", snapshot.get("stats", {}).get("districts", 0), None),
        ("Review-required rows", f"{snapshot.get('stats', {}).get('quality_status_counts', {}).get('review_required', 0):,}", None),
    ])

    if not shown:
        st.info("No parsed coordinate observations are available for this selection.")
        return

    fig = go.Figure(go.Scattergeo(
        lon=[r["longitude"] for r in shown],
        lat=[r["latitude"] for r in shown],
        text=[
            f"{r.get('village') or r.get('block') or r.get('district', 'Unknown')}, "
            f"{r.get('district', '')}, {r.get('state', '')}"
            f"<br>Depth: {r['level_m']:.2f} m"
            for r in shown
        ],
        mode="markers",
        marker=dict(
            size=5,
            color=[r["level_m"] for r in shown],
            colorscale="Turbo",
            colorbar=dict(title="Depth (m)"),
            opacity=0.72,
        ),
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_layout(
        template="plotly_dark",
        height=620,
        paper_bgcolor="rgba(0,0,0,0)",
        geo=dict(
            scope="asia",
            projection_type="mercator",
            showland=True,
            landcolor="#17263a",
            showcountries=True,
            countrycolor="#52657d",
            showocean=True,
            oceancolor="#0b1422",
            center=dict(lat=22, lon=80),
            lataxis_range=[6, 38],
            lonaxis_range=[67, 98],
        ),
        margin=dict(l=0, r=0, t=20, b=0),
    )
    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "The source contains 16,925 rows; only parsed observations are plotted here. "
        "Review-required records are excluded from the map, not discarded from the source."
    )


def render_2025_national_assessment():
    st.subheader("India Groundwater Resource Assessment — 2025")
    st.caption(
        "National coverage and state-wise assessment records. Resource values are in "
        "hectare-metres (ham); category resource values are in million cubic metres (MCM)."
    )

    national_district_count = len(national_intelligence["districts"])
    national_state_count = len(national_intelligence["states"])
    national_assessment_units = sum(
        (r.get("category_profile") or {}).get("total_assessment_units", 0) or 0
        for r in national_intelligence["districts"]
    )

    st.markdown("**National coverage**")
    metric_row([
        ("States / UTs", national_state_count, "States and Union Territories represented in the assessment."),
        ("District records", national_district_count, "District records available in the national assessment dataset."),
        ("Assessment units", national_assessment_units, "Sum of assessment units represented in district records."),
    ])

    st.divider()
    st.subheader("State / UT Groundwater Assessment — 2025")
    st.caption(
        "Select a state or Union Territory to inspect its aggregated resources, "
        "assessment categories and district-level records."
    )

    states = sorted(r["state"] for r in national_intelligence["states"])
    selected_state = st.selectbox(
        "Assessment state / UT",
        states,
        key="assessment_state",
    )
    state_record = next(
        r for r in national_intelligence["states"]
        if r["state"] == selected_state
    )

    resources = state_record["resources"]
    stage = state_record.get("calculated_extraction_stage_pct")
    profile = state_record.get("category_profile", {})
    counts = profile.get("counts", {})

    metric_row([
        ("Districts assessed", state_record.get("district_count", 0), None),
        ("Extraction stage", f"{stage:.2f}%" if stage is not None else "N/A",
         "Calculated from aggregated extraction and extractable resource."),
        ("Assessment units", profile.get("total_assessment_units", 0), None),
        ("Safe units", counts.get("safe_units", 0), None),
    ])

    st.markdown("**State resource summary**")
    resource_fields = [
        ("Total annual recharge", "total_annual_recharge_ham"),
        ("Annual extractable resource", "annual_extractable_resource_ham"),
        ("Total annual extraction", "total_annual_extraction_ham"),
        ("Net availability for future", "net_groundwater_availability_future_ham"),
    ]
    cols = st.columns(4)
    for col, (label, key) in zip(cols, resource_fields):
        item = resources.get(key, {})
        value = item.get("value")
        col.metric(label, f"{value:,.2f} ham" if value is not None else "N/A")
        col.caption(
            f"{item.get('available_records', 0)}/{item.get('total_records', 0)} "
            "district records available"
        )

    districts = [
        r for r in national_intelligence["districts"]
        if r.get("state") == selected_state
    ]
    if districts:
        st.markdown("**District assessment details**")
        rows = []
        for r in districts:
            res = r.get("resources", {})
            cat = r.get("category_profile", {})
            rows.append({
                "District": r.get("district"),
                "Extraction stage (%)": r.get("calculated_extraction_stage_pct"),
                "Published stage (%)": r.get("published_extraction_stage_pct"),
                "Validation": r.get("extraction_stage_validation"),
                "Safe units": cat.get("counts", {}).get("safe_units"),
                "Semi-critical": cat.get("counts", {}).get("semi_critical_units"),
                "Critical": cat.get("counts", {}).get("critical_units"),
                "Over-exploited": cat.get("counts", {}).get("over_exploited_units"),
                "Annual extraction (ham)": res.get("total_annual_extraction_ham"),
            })
        st.dataframe(rows, use_container_width=True, hide_index=True)

    st.caption(
        "Category counts describe assessment units, not the percentage of land area. "
        "Missing resource values are not treated as zero."
    )


def render_groundwater_intelligence_map():
    st.title("Groundwater Intelligence Map")
    st.caption(
        "National groundwater resources, assessment categories, observed monitoring locations "
        "and available regional water-quality evidence."
    )

    tabs = st.tabs([
        "2025 National Assessment",
        "January 2026 Observation Map",
        "Regional Groundwater Explorer",
        "Water Quality",
    ])
    with tabs[0]:
        render_2025_national_assessment()
    with tabs[1]:
        render_january_snapshot_map()
    with tabs[2]:
        render_groundwater_explorer()
    with tabs[3]:
        render_quality()


def render_national_trend_engine():
    st.title("Groundwater Trend & Prediction Engine")
    st.caption(
        "National district-first historical trend intelligence, with selected local-site deep dives."
    )

    st.warning(
        "The current national trend layer is historical analysis, not a future forecast. "
        "District trends use annual observation medians; changing monitoring-site composition "
        "can influence the result. Eligibility is an evidence screen, not an official classification."
    )

    eligible = [r for r in eligible_districts if r.get("eligibility") == "eligible"]
    states = sorted({r["state"] for r in eligible})
    metric_row([
        ("Eligible districts", f"{len(eligible):,}", None),
        ("States / UTs represented", len(states), None),
        ("Seasonal trend engines", 3, "January, August and pre-monsoon"),
        ("Local investigation sites", len(local_catalogue.get("sites", [])), None),
    ])

    st.subheader("Three-season district trend explorer")
    selected_state = st.selectbox("State / UT", states, key="trend_state")
    state_districts = sorted(
        r["district"] for r in eligible if r["state"] == selected_state
    )
    selected_district = st.selectbox(
        "Eligible district",
        state_districts,
        key="trend_district",
    )
    eligible_record = next(
        r for r in eligible
        if r["state"] == selected_state and r["district"] == selected_district
    )

    trend_sources = [
        ("January", january_trends),
        ("August", august_trends),
        ("Pre-monsoon", pre_monsoon_trends),
    ]
    detail_rows = []
    for season, records in trend_sources:
        match = next(
            (
                r for r in records
                if r.get("state") == selected_state
                and r.get("district") == selected_district
                and r.get("trend_status") == "eligible"
            ),
            None,
        )
        if match:
            slope = float(match["slope_m_per_year"])
            robust = float(match["robust_slope_m_per_year"])
            detail_rows.append({
                "Season": season,
                "Direction": match.get("direction", "").replace("water_table_", ""),
                "OLS slope (m/year)": slope,
                "Theil-Sen slope (m/year)": robust,
                "Annual points": int(match.get("annual_points", 0)),
                "Year range": f"{match.get('year_min')}–{match.get('year_max')}",
                "Coverage": f"{float(match.get('annual_coverage_ratio', 0))*100:.1f}%",
                "Observations": int(match.get("total_observations", 0)),
            })

    st.write(
        f"**Three-season eligibility:** {eligible_record.get('eligibility')}  "
        f"| **Direction:** {eligible_record.get('january_direction')} / "
        f"{eligible_record.get('august_direction')} / "
        f"{eligible_record.get('pre_monsoon_direction')}"
    )
    if detail_rows:
        st.dataframe(detail_rows, use_container_width=True, hide_index=True)
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=[r["Season"] for r in detail_rows],
            y=[r["OLS slope (m/year)"] for r in detail_rows],
            name="OLS",
        ))
        fig.add_trace(go.Bar(
            x=[r["Season"] for r in detail_rows],
            y=[r["Theil-Sen slope (m/year)"] for r in detail_rows],
            name="Theil-Sen",
        ))
        fig.update_layout(
            title="Historical change in depth to water",
            yaxis_title="Metres per year",
            barmode="group",
            template="plotly_dark",
            height=390,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)
        st.caption(
            "Positive slope = depth to water increasing (deepening). "
            "Negative slope = depth to water decreasing (shallowing)."
        )
    else:
        st.info("No matching eligible seasonal trend records were found for this district.")

    # Local investigations belong to the selected geographic context.
    matching_sites = [
        s for s in local_catalogue.get("sites", [])
        if s.get("state", "").strip().casefold() == selected_state.strip().casefold()
        and s.get("district", "").strip().casefold() == selected_district.strip().casefold()
    ]

    st.divider()
    st.subheader(f"Local investigations — {selected_district}, {selected_state}")

    if not matching_sites:
        st.info(
            "No targeted local-site investigation is currently available for "
            "this district. National district-level trend results remain available above."
        )
    else:
        for site in matching_sites:
            st.markdown(f"**{site.get('block', 'Local site')}**")
            st.write(site.get("interpretation", ""))

            metric_row([
                ("Observations", site.get("total_observations", 0), None),
                ("Block", site.get("block", "N/A"), None),
                ("Evidence status", site.get("evidence_status", "N/A"), None),
            ])

            local_rows = []
            for season in site.get("seasons", []):
                local_rows.append({
                    "Season": season.get("season"),
                    "Direction": season.get("direction"),
                    "OLS (m/year)": season.get("ols_slope_m_per_year"),
                    "Theil-Sen (m/year)": season.get("theil_sen_slope_m_per_year"),
                    "Years": f"{season.get('first_year')}–{season.get('last_year')}",
                    "Annual observations": season.get("annual_observations"),
                    "Coverage": f"{season.get('annual_coverage', 0)*100:.1f}%",
                    "Screen": season.get("quality_screen"),
                })

            if local_rows:
                st.dataframe(local_rows, use_container_width=True, hide_index=True)

            for limitation in site.get("limitations", []):
                st.caption("• " + limitation)



def render_conservation_planner():
    st.title("Conservation Intervention Planner")
    st.caption(
        "Evidence-informed intervention options. These are planning prompts, "
        "not site-specific engineering prescriptions."
    )

    states = sorted(r["state"] for r in national_intelligence["states"])
    selected_state = st.selectbox("State / UT context", states, key="planner_state")
    state_record = next(
        r for r in national_intelligence["states"]
        if r["state"] == selected_state
    )
    profile = state_record.get("category_profile", {})
    counts = profile.get("counts", {})
    stage = state_record.get("calculated_extraction_stage_pct")

    metric_row([
        ("Assessment districts", state_record.get("district_count", 0), None),
        ("Extraction stage", f"{stage:.2f}%" if stage is not None else "N/A", None),
        ("Critical units", counts.get("critical_units", 0), None),
        ("Over-exploited units", counts.get("over_exploited_units", 0), None),
    ])
    st.caption(
        "This state-level context is derived from the 2025 groundwater assessment. "
        "It does not identify the best intervention for an individual village or site."
    )

    interventions = [
        ("Rainwater harvesting",
         "Assess rooftop and institutional runoff capture, storage capacity, "
         "local rainfall seasonality and demand."),
        ("Artificial recharge",
         "Screen hydrogeology, aquifer conditions, water quality, land availability "
         "and source-water suitability before considering recharge structures."),
        ("Efficient irrigation",
         "Evaluate crop-water demand, irrigation scheduling, conveyance losses "
         "and suitability of micro-irrigation."),
        ("Demand management",
         "Review extraction demand, metering, community water budgets and "
         "opportunities to reduce avoidable groundwater withdrawals."),
        ("Monitoring and protection",
         "Protect monitoring locations, improve repeat measurement coverage, "
         "and investigate anomalous or rapidly changing observations."),
    ]
    for title, description in interventions:
        with st.expander(title):
            st.write(description)
            st.caption(
                "Before implementation: validate local hydrogeology, water demand, "
                "environmental safeguards, costs and responsible authority approvals."
            )


def render_ai_groundwater_analyst():
    st.title("AI Groundwater Analyst")
    st.caption(
        "Ask questions about India's groundwater resources, historical trends, "
        "district assessments and selected local investigations."
    )

    st.info(
        "AquaGuard retrieves facts and calculates numerical results from its "
        "groundwater datasets. Gemini assists with evidence-grounded explanations "
        "when interpretation is useful and supporting evidence is available."
    )

    if "analyst_messages" not in st.session_state:
        st.session_state.analyst_messages = []

    if not st.session_state.analyst_messages:
        st.markdown(
            "**Welcome.** Ask me about groundwater conditions, resource "
            "assessments, historical trends or available local investigations. "
            "I'll explain what the available evidence supports and identify "
            "important data limitations."
        )

    question = st.chat_input(
        "Ask the AI Groundwater Analyst...",
        key="analyst_chat_input",
    )

    if question and question.strip():
        q = question.strip().casefold()
        st.session_state.analyst_messages.append(
            {"role": "user", "content": question.strip()}
        )

        answer = None
        # National state-level extraction ranking from 2025 intelligence.
        ranking_terms = ("highest", "top", "rank", "ranking", "most", "maximum", "lowest", "least", "bottom")
        extraction_terms = ("extraction", "extracted", "groundwater use", "groundwater usage", "withdrawal", "withdrawals")
        if any(term in q for term in ranking_terms) and any(term in q for term in extraction_terms) and ("state" in q or "states" in q or "india" in q):
            states = national_intelligence.get("states", [])
            years = [r.get("assessment_year") for r in states if isinstance(r.get("assessment_year"), int)]
            latest_year = max(years) if years else None
            year_records = [r for r in states if r.get("assessment_year") == latest_year]
            if "stage" in q or "pressure" in q or "percentage" in q:
                metric_key, metric_label, metric_unit, use_resource = "calculated_extraction_stage_pct", "Extraction stage", "%", False
            elif "irrigation" in q:
                metric_key, metric_label, metric_unit, use_resource = "irrigation_extraction_ham", "Irrigation extraction", "ham", True
            elif "industrial" in q:
                metric_key, metric_label, metric_unit, use_resource = "industrial_extraction_ham", "Industrial extraction", "ham", True
            elif "domestic" in q:
                metric_key, metric_label, metric_unit, use_resource = "domestic_extraction_ham", "Domestic extraction", "ham", True
            else:
                metric_key, metric_label, metric_unit, use_resource = "total_annual_extraction_ham", "Total annual groundwater extraction", "ham", True
            ranked = []
            for record in year_records:
                if use_resource:
                    metric = record.get("resources", {}).get(metric_key)
                    if not isinstance(metric, dict) or metric.get("complete") is not True or metric.get("available_records") != metric.get("total_records"):
                        continue
                    value = metric.get("value")
                else:
                    value = record.get(metric_key)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    ranked.append((record.get("state", "Unknown"), float(value)))
            descending = not any(term in q for term in ("lowest", "least", "bottom"))
            ranked.sort(key=lambda item: item[1], reverse=descending)
            if ranked:
                direction = "highest" if descending else "lowest"
                answer = f"## States with the {direction} {metric_label.lower()} ({latest_year})\n\n"
                answer += f"Showing up to 10 states/UTs with complete records. Values are in {metric_unit}.\n\n"
                answer += "\n".join(f"{i}. **{name}** — {value:,.2f} {metric_unit}" for i, (name, value) in enumerate(ranked[:10], 1))
                answer += f"\n\n**Coverage:** {len(ranked)} of {len(year_records)} state/UT records had usable values."
                answer += "\n\nAbsolute extraction volume is not the same as groundwater stress. For pressure comparisons, ask for the highest extraction stage."
                answer += f"\n\nSource: AquaGuard national groundwater resource intelligence, assessment year {latest_year}."
            else:
                answer = f"No complete state-level records were available for {metric_label}."


        sites = local_catalogue.get("sites", [])
        matching_site = next(
            (
                site for site in sites
                if site["block"].casefold() in q
                or site["district"].casefold() in q
            ),
            None,
        )

        if matching_site:
            site = matching_site
            answer = (
                f"### {site['block']} — {site['district']}, {site['state']}\n\n"
                f"{site.get('interpretation', '')}\n\n"
                f"**Evidence status:** {site.get('evidence_status', 'Not specified')}\n\n"
            )

            seasons = site.get("seasons", [])
            if seasons:
                answer += (
                    "| Season | Direction | OLS slope (m/year) | "
                    "Theil-Sen slope (m/year) | Period |\n"
                    "|---|---|---:|---:|---|\n"
                )
                for item in seasons:
                    answer += (
                        f"| {item.get('season', 'N/A')} "
                        f"| {item.get('direction', 'N/A')} "
                        f"| {item.get('ols_slope_m_per_year', 'N/A')} "
                        f"| {item.get('theil_sen_slope_m_per_year', 'N/A')} "
                        f"| {item.get('first_year', 'N/A')}–{item.get('last_year', 'N/A')} |\n"
                    )

            limitations = site.get("limitations", [])
            if limitations:
                answer += "\n**Limitations**\n"
                answer += "\n".join(f"- {item}" for item in limitations)

        if answer is None:
            district_match = next(
                (
                    record for record in national_intelligence["districts"]
                    if record.get("district", "").casefold() in q
                ),
                None,
            )

            if district_match:
                record = district_match
                resources = record.get("resources", {})
                categories = record.get("category_profile", {})
                counts = categories.get("counts", {})
                stage = record.get("calculated_extraction_stage_pct")

                answer = (
                    f"### {record['district']} — {record['state']} "
                    f"(2025 assessment)\n\n"
                    f"- **Extraction stage:** "
                    f"{f'{stage:.2f}%' if stage is not None else 'N/A'}\n"
                    f"- **Assessment units:** {categories.get('total_assessment_units', 0)}\n"
                    f"- **Safe units:** {counts.get('safe_units', 0)}\n"
                    f"- **Over-exploited units:** {counts.get('over_exploited_units', 0)}\n"
                    f"- **Annual recharge:** {resources.get('total_annual_recharge_ham', 'N/A')} ham\n"
                    f"- **Annual extraction:** {resources.get('total_annual_extraction_ham', 'N/A')} ham\n\n"
                    f"**Stage validation:** {record.get('extraction_stage_validation', 'Not specified')}\n\n"
                    "Source: 2025 district groundwater resource assessment."
                )

        if answer is None:
            state_match = next(
                (
                    record for record in national_intelligence["states"]
                    if record.get("state", "").casefold() in q
                ),
                None,
            )

            if state_match:
                record = state_match
                stage = record.get("calculated_extraction_stage_pct")
                categories = record.get("category_profile", {})
                counts = categories.get("counts", {})
                high_risk = (
                    counts.get("critical_units", 0)
                    + counts.get("over_exploited_units", 0)
                )

                answer = (
                    f"### {record['state']} — 2025 assessment\n\n"
                    f"- **Districts:** {record.get('district_count', 0)}\n"
                    f"- **Extraction stage:** "
                    f"{f'{stage:.2f}%' if stage is not None else 'N/A'}\n"
                    f"- **Assessment units:** {categories.get('total_assessment_units', 0)}\n"
                    f"- **Critical + over-exploited units:** {high_risk}\n\n"
                    "This state summary is aggregated from district records. "
                    "Missing resource components retain their coverage metadata "
                    "and are not assumed to be zero."
                )

        if answer is None and (
            "january" in q or "2026" in q or "snapshot" in q
        ):
            stats = data["national"]["groundwater_levels_jan_2026"].get("stats", {})
            answer = (
                "### January 2026 national observation snapshot\n\n"
                f"- **Source rows:** {stats.get('rows', 0):,}\n"
                f"- **States / UTs:** {stats.get('states', 0)}\n"
                f"- **Districts:** {stats.get('districts', 0)}\n"
                f"- **Parsed records:** "
                f"{stats.get('quality_status_counts', {}).get('parsed', 0):,}\n"
                f"- **Review-required records:** "
                f"{stats.get('quality_status_counts', {}).get('review_required', 0):,}\n\n"
                "Snapshot date: 10 January 2026. This is a dated observation "
                "dataset, not a live groundwater feed."
            )

        retrieval_succeeded = answer is not None

        if answer is None:
            answer = (
                "I couldn't confidently match that question to the currently "
                "supported evidence. Try an exact state, district or local site "
                "name, or ask about the January 2026 snapshot or extraction stage.\n\n"
                "I will not invent an answer when the available dataset does not "
                "support one."
            )

        # Keep retrieved evidence separate from AI-generated interpretation.
        retrieved_evidence = answer
        st.session_state.analyst_last_evidence = retrieved_evidence
        prior_history = st.session_state.analyst_messages[:-1]

        interpretation_terms = (
            "explain", "why", "how does", "what does", "meaning",
            "interpret", "implication", "compare", "difference",
            "summarize", "recommend",
        )
        needs_interpretation = any(term in q for term in interpretation_terms)

        # Simple lookups and numerical answers bypass the network call.
        if retrieval_succeeded and needs_interpretation:
            try:
                answer = generate_grounded_answer(
                    question=question.strip(),
                    evidence=retrieved_evidence,
                    history=prior_history,
                )
            except Exception as exc:
                st.warning(
                    "AI interpretation is temporarily unavailable "
                    f"({type(exc).__name__}). Showing the retrieved answer."
                )

        st.session_state.analyst_messages.append(
            {"role": "assistant", "content": answer}
        )

    for message in st.session_state.analyst_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])


def render_national_dashboard():
    st.title("National Groundwater Intelligence")
    st.caption(
        "India-wide resource assessment with deeper regional monitoring "
        "for Rajasthan and Uttar Pradesh."
    )

    resources = national["resources_2024"]
    categories = national["categories_2024"]

    st.subheader("National data coverage")
    metric_row([
        ("States / UTs", len(resources), "Rows in the 2024 resource dataset"),
        ("Regional observations", f"{overview['level_observations']:,}",
         f"{state} groundwater-level records"),
        ("Monitoring stations", f"{overview['level_stations']:,}",
         f"{state} stations with valid observations"),
        ("Quality records", f"{overview['quality_records']:,}",
         f"{state} historical chemical records"),
    ])

    st.divider()
    st.subheader("State-wise groundwater resource assessment — 2024")

    selected = next(
        (
            row for row in resources
            if row.get("Name of State/UT", "").strip().upper()
            == state.upper()
        ),
        None,
    )

    if selected:
        st.markdown(f"**{state}**")
        fields = [
            ("Total annual groundwater recharge",
             "Total annual groundwater recharge"),
            ("Annual extractable resource",
             "Annual Extractable Groundwater Resource"),
            ("Total annual extraction",
             "Total Annual Extraction"),
            ("Extraction stage",
             "Stage of GW extraction (%)"),
        ]
        cols = st.columns(4)
        for col, (label, key) in zip(cols, fields):
            value = resource_value(selected, key)
            col.metric(
                label,
                f"{value:,.2f}" if value is not None else "N/A",
            )

    st.caption(
        "These are 2024 assessment figures, not live measurements. "
        "Resource and extraction values retain their source units."
    )

    st.divider()
    st.subheader("Groundwater extraction stage by state")

    chart_rows = []
    for row in resources:
        name = row.get("Name of State/UT", "").strip()
        value = resource_value(row, "Stage of GW extraction (%)")
        if name and value is not None:
            chart_rows.append((name, value))

    chart_rows.sort(key=lambda x: x[1], reverse=True)

    if chart_rows:
        st.plotly_chart(
            make_bar(
                [x[0] for x in chart_rows],
                [x[1] for x in chart_rows],
                "Stage of groundwater extraction",
                "Extraction stage (%)",
            ),
            use_container_width=True,
        )

    st.caption(
        "Extraction stage is an assessment indicator. "
        "It should not be interpreted as a direct measurement of "
        "all-source water consumption."
    )


def render_groundwater_explorer():
    st.title("Groundwater Explorer")
    state = st.selectbox(
        "Regional dataset",
        sorted(data["levels"].keys()),
        key="explorer_region",
    )
    analytics = build_state_analytics(data, state)
    overview = analytics["overview"]
    st.caption(f"Regional monitoring — {state}")

    metric_row([
        ("Districts", overview["level_districts"], None),
        ("Stations", f"{overview['level_stations']:,}", None),
        ("Observations", f"{overview['level_observations']:,}", None),
        ("Latest record", overview["latest_level_date"].strftime("%d %b %Y")
         if overview["latest_level_date"] else "N/A", None),
    ])

    summaries = analytics["district_levels"]

    st.subheader("District groundwater observations")
    st.caption(
        "Depth is measured in metres below ground level. "
        "District summaries use each district's latest available "
        "observation date."
    )

    names = [r["district"] for r in summaries]
    selected_district = st.selectbox("Select district", names)

    district = next(
        r for r in summaries if r["district"] == selected_district
    )

    metric_row([
        ("Latest mean depth", f"{district['latest_mean_m']:.2f} m", None),
        ("Median depth", f"{district['latest_median_m']:.2f} m", None),
        ("Stations on latest date", district["latest_station_count"], None),
        ("Latest observation",
         district["latest_date"].strftime("%d %b %Y"), None),
    ])

    st.write(
        f"Observed range: {district['latest_min_m']:.2f} m to "
        f"{district['latest_max_m']:.2f} m below ground level."
    )

    st.divider()
    st.subheader("Monitoring station distribution")

    valid_points = [
        r for r in data["levels"][state]["records"]
        if r.get("latitude") is not None
        and r.get("longitude") is not None
        and r.get("level_m") is not None
    ]

    district_points = [
        r for r in valid_points
        if r["district"] == selected_district
    ]

    if district_points:
        fig = go.Figure(go.Scattergeo(
            lat=[r["latitude"] for r in district_points],
            lon=[r["longitude"] for r in district_points],
            text=[
                f"{r['station']}<br>{r['level_m']:.2f} m<br>"
                f"{r['date'].strftime('%d %b %Y')}"
                for r in district_points
            ],
            mode="markers",
            marker=dict(
                size=8,
                color=[r["level_m"] for r in district_points],
                colorscale="Turbo",
                showscale=True,
                colorbar=dict(title="Depth (m)"),
                opacity=0.8,
            ),
            name="Observations",
        ))
        fig.update_geos(
            showcountries=True,
            showland=True,
            landcolor="#172337",
            bgcolor="rgba(0,0,0,0)",
            fitbounds="locations",
        )
        fig.update_layout(
            template="plotly_dark",
            height=480,
            margin=dict(l=0, r=0, t=15, b=0),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No mappable station records found for this district.")

    st.subheader("District comparison")
    top = sorted(
        summaries,
        key=lambda r: r["latest_mean_m"],
        reverse=True,
    )[:15]
    st.plotly_chart(
        make_bar(
            [r["district"] for r in top],
            [r["latest_mean_m"] for r in top],
            "15 districts with greatest latest mean depth",
            "Depth below ground level (m)",
        ),
        use_container_width=True,
    )


def render_trends():
    st.title("Groundwater Trend & Prediction")
    state = st.selectbox(
        "Regional dataset",
        sorted(data["levels"].keys()),
        key="regional_trend_region",
    )
    analytics = build_state_analytics(data, state)
    overview = analytics["overview"]
    st.caption(f"Historical station analysis — {state}")

    trends = analytics["station_trends"]
    district_trends = analytics["district_trends"]

    metric_row([
        ("Stations analysed", len(trends), None),
        ("Districts represented", len(district_trends), None),
        ("Latest source observation",
         overview["latest_level_date"].strftime("%d %b %Y")
         if overview["latest_level_date"] else "N/A", None),
    ])

    st.warning(
        "These are exploratory linear trends, not validated forecasts. "
        "Seasonality, irregular sampling and anomalous measurements can "
        "affect the calculated slopes. Extreme trends require review."
    )

    st.subheader("Station trend explorer")

    districts = sorted({r["district"] for r in trends})
    selected = st.selectbox("District for trend analysis", districts)

    district_records = [
        r for r in trends if r["district"] == selected
    ]

    station_names = [r["station"] for r in district_records]
    station = st.selectbox("Monitoring station", station_names)

    record = next(r for r in district_records if r["station"] == station)

    metric_row([
        ("First observation", f"{record['first_level_m']:.2f} m", None),
        ("Latest observation", f"{record['last_level_m']:.2f} m", None),
        ("Observed change", f"{record['change_m']:+.2f} m", None),
        ("Observations", record["observations"], None),
    ])

    st.write("**Calculated trend:**", record["trend"])
    st.write(
        f"Estimated linear slope: {record['slope_m_per_year']:+.2f} "
        "metres per year."
    )
    if record["r_squared"] is not None:
        st.write(f"Linear fit RÂ²: {record['r_squared']:.3f}")

    st.divider()
    st.subheader("District trend distribution")

    if district_trends:
        fig = go.Figure()
        for label, key in [
            ("Declining water level", "declining_stations"),
            ("Rising water level", "rising_stations"),
            ("Relatively stable", "stable_stations"),
        ]:
            fig.add_trace(go.Bar(
                x=[r["district"] for r in district_trends],
                y=[r[key] for r in district_trends],
                name=label,
            ))
        fig.update_layout(
            barmode="stack",
            template="plotly_dark",
            height=450,
            title="Station trend classifications by district",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)


def render_quality():
    st.title("Groundwater Quality Intelligence")
    state = st.selectbox(
        "Regional dataset",
        sorted(data["quality"].keys()),
        key="quality_region",
    )
    analytics = build_state_analytics(data, state)
    st.caption(f"Historical chemical observations — {state}")

    records = analytics["district_quality"]
    st.metric("Districts with quality records", len(records))

    parameters = data["quality"][state]["parameters"]
    parameter = st.selectbox("Chemical parameter", parameters)

    rows = []
    for district_record in records:
        summary = district_record["parameters"].get(parameter)
        if summary:
            rows.append((district_record["district"], summary))

    if not rows:
        st.info("No usable measurements for this parameter.")
        return

    st.subheader(parameter)
    st.caption(
        "Summaries use available records from 2015 onwards. "
        "Sample counts and dates vary by district."
    )

    metric_row([
        ("Districts with samples", len(rows), None),
        ("Total samples", sum(s["sample_count"] for _, s in rows), None),
        ("Overall median",
         f"{median([s['median'] for _, s in rows]):.2f}", None),
    ])

    rows.sort(key=lambda x: x[1]["median"], reverse=True)

    fig = go.Figure(go.Bar(
        x=[r[0] for r in rows],
        y=[r[1]["median"] for r in rows],
        text=[r[1]["sample_count"] for r in rows],
        marker_color="#f0b45b",
        hovertemplate="%{x}<br>Median: %{y:.2f}<br>"
                      "Samples: %{text}<extra></extra>",
    ))
    fig.update_layout(
        title=f"District median — {parameter}",
        yaxis_title=parameter,
        template="plotly_dark",
        height=450,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("District sample details")
    for district, summary in rows:
        with st.expander(district):
            st.write(f"Samples: {summary['sample_count']}")
            st.write(f"Mean: {summary['mean']:.2f}")
            st.write(f"Median: {summary['median']:.2f}")
            st.write(f"Range: {summary['min']:.2f} – {summary['max']:.2f}")
            st.write(
                "Latest sample: "
                + summary["latest_sample_date"].strftime("%d %b %Y")
            )


if page == "Groundwater Intelligence Map":
    render_groundwater_intelligence_map()
elif page == "Groundwater Trend & Prediction Engine":
    render_national_trend_engine()
elif page == "AI Groundwater Analyst":
    render_ai_groundwater_analyst()
elif page == "Conservation Intervention Planner":
    render_conservation_planner()

st.divider()
st.caption(
    "AquaGuard AI | Groundwater intelligence, evidence-led analysis "
    "and decision support. Data limitations apply."
)
