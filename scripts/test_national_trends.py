import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.national_trends import build_national_historical_trends

print("=" * 72)
print("NATIONAL HISTORICAL TREND ENGINE — VALIDATION")
print("=" * 72)

for season in ("January", "August", "Pre-monsoon"):
    result = build_national_historical_trends(season)

    print(f"\n{season.upper()}")
    print("-" * 72)

    for key in (
        "source_rows",
        "valid_observations",
        "state_count",
        "district_count",
        "location_proxy_count",
        "eligible_state_trends",
        "eligible_district_trends",
        "eligible_location_trends",
        "district_reference_cache_entries",
        "skipped_invalid_observations",
        "skipped_site_coordinates",
    ):
        print(f"{key}: {result[key]:,}")

    print("Output files:")
    for key, path in result["files"].items():
        print(f"  {key}: {path}")

    assert result["source_rows"] == result["valid_observations"]
    assert result["state_count"] > 0
    assert result["district_count"] > 0
    assert result["eligible_state_trends"] <= result["state_count"]
    assert result["eligible_district_trends"] <= result["district_count"]

print("\nRESULT: ALL NATIONAL TREND ASSERTIONS PASSED")
