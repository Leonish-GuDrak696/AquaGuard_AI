# AquaGuard AI

### India-wide Groundwater Intelligence Platform

**Understand groundwater resources, monitor historical trends, and explore evidence-backed groundwater intelligence across India.**

AquaGuard AI is a data-driven groundwater intelligence platform designed to bring national assessment data, historical groundwater observations, regional water-quality records, and analytical insights into one interface.

The platform combines structured data processing, geographic reconciliation, statistical analysis, and AI-assisted explanations to make groundwater information easier to explore and interpret.

---

## Key Capabilities

- **National Groundwater Intelligence** — Explore state- and district-level groundwater resource assessments, extraction stages, and groundwater categorisation.
- **Historical Groundwater Analysis** — Analyse January, August, and pre-monsoon groundwater-level observations spanning 1994–2025.
- **Seasonal and Geographic Trends** — Examine historical trends and compare groundwater behaviour across states and districts.
- **Regional Groundwater Monitoring** — Explore groundwater-level observations for Rajasthan and Uttar Pradesh.
- **Water Quality Intelligence** — Access historical groundwater chemical-parameter records for Rajasthan and Uttar Pradesh.
- **Assessment Comparison** — Explore changes between the 2024 and 2025 national groundwater assessments.
- **Location Reconciliation** — Use a shared geographic reference system to improve consistency across differently labelled source datasets.
- **Local-Site Intelligence** — Explore selected monitoring-site observations with documented evidence status and interpretation limitations.
- **AI-Assisted Analysis** — Use Gemini-powered explanations grounded in the platform's available data.

## Data Coverage

AquaGuard AI brings together multiple datasets with different geographic and temporal coverage.

| Dataset | Coverage |
|---|---|
| National groundwater resources and categorisation | 2024 |
| National district assessment and category resources | 2025 |
| National assessment changes | 2024–2025 |
| National groundwater snapshot | January 2026 |
| Historical groundwater levels | January, August and pre-monsoon, 1994–2025 |
| Regional groundwater levels | Rajasthan and Uttar Pradesh, 2021–2025 |
| Regional groundwater quality | Rajasthan and Uttar Pradesh, historical records through 2025 |

National historical analysis is designed for state- and district-level coverage wherever source observations are available. Data availability and completeness vary by region and period.

Rajasthan and Uttar Pradesh have additional regional groundwater-level and water-quality datasets. Their deeper regional coverage should not be interpreted as a limitation on the platform's national scope.

## Technology Stack

- Python
- Streamlit
- Pandas
- Plotly
- Google Gemini API
- CSV-based data processing and analytics

## Project Structure

```text
AquaGuard-AI/
├── app.py
├── assets/
│   └── aquaguard_mark.svg
├── data/
│   ├── raw/
│   ├── processed/
│   ├── analytics/
│   └── reference/
├── src/
│   ├── analytics.py
│   ├── data_engine.py
│   ├── gemini_analyst.py
│   ├── intelligence.py
│   ├── location_reference.py
│   ├── national_history.py
│   └── national_trends.py
├── .env.example
├── .gitignore
└── requirements.txt