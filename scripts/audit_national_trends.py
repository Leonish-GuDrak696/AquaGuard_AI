import csv
from pathlib import Path
from collections import Counter

BASE = Path("data/analytics")

FILES = {
    "January": [
        "january_state_trends.csv",
        "january_district_trends.csv",
        "january_location_trends.csv",
    ],
    "August": [
        "august_state_trends.csv",
        "august_district_trends.csv",
        "august_location_trends.csv",
    ],
    "Pre-monsoon": [
        "pre_monsoon_state_trends.csv",
        "pre_monsoon_district_trends.csv",
        "pre_monsoon_location_trends.csv",
    ],
}

def audit(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    directions = Counter(r["direction"] for r in rows)
    statuses = Counter(r["trend_status"] for r in rows)

    slopes = []
    missing_years = []

    for row in rows:
        if row["slope_m_per_year"]:
            slopes.append(float(row["slope_m_per_year"]))

        if row["year_min"] and row["year_max"]:
            span = int(row["year_max"]) - int(row["year_min"]) + 1
            missing_years.append(span - int(row["annual_points"]))

    slopes.sort()

    def percentile(values, p):
        if not values:
            return None
        return values[round((len(values) - 1) * p)]

    extreme = [
        value for value in slopes if abs(value) > 0.5
    ]

    print(f"\n{path.name}")
    print("-" * 60)
    print("Rows:", len(rows))
    print("Trend eligibility:", dict(statuses))
    print("Directions:", dict(directions))
    print("Slopes (m/year):", {
        "min": min(slopes) if slopes else None,
        "p05": percentile(slopes, 0.05),
        "median": percentile(slopes, 0.50),
        "p95": percentile(slopes, 0.95),
        "max": max(slopes) if slopes else None,
    })
    print("Absolute slope > 0.5 m/year:", len(extreme))
    print("Trends with internal missing years:", sum(
        value > 0 for value in missing_years
    ))

    resolution_field = (
        "district_resolution_status"
        if "district" in path.name
        else "state_resolution_status"
    )

    if rows and resolution_field in rows[0]:
        print("Geographic resolution:", dict(
            Counter(r[resolution_field] for r in rows)
        ))

for season, files in FILES.items():
    print("\n" + "=" * 72)
    print("SEASON:", season.upper())
    print("=" * 72)

    for filename in files:
        path = BASE / filename
        if path.exists():
            audit(path)
        else:
            print("MISSING:", path)
