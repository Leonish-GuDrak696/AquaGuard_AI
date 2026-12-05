import gc
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.national_history import (
    load_national_historical,
    national_historical_catalog,
)

print("=" * 72)
print("NATIONAL HISTORICAL LOADER — VALIDATION")
print("=" * 72)

for season, info in national_historical_catalog().items():
    print(f"{season}: {info}")

expected = {
    "January": 403738,
    "August": 397930,
    "Pre-monsoon": 394466,
}

for season, expected_rows in expected.items():
    result = load_national_historical(season)
    stats = result["stats"]

    print(f"\n{season.upper()}")
    print("Rows:", stats["rows"])
    print("Valid observations:", stats["valid_observations"])
    print("Source labels:", stats["source_state_labels"])
    print("Resolved groups:", stats["resolved_state_groups"])
    print("Review-required groups:", stats["review_required_state_groups"])
    print("Invalid dates:", stats["invalid_dates"])
    print("Invalid levels:", stats["invalid_levels"])
    print("Invalid coordinates:", stats["invalid_coordinates"])

    assert stats["rows"] == expected_rows
    assert stats["invalid_dates"] == 0
    assert stats["invalid_levels"] == 0
    assert stats["invalid_coordinates"] == 0

    print("Top coverage groups:")
    for state, coverage in sorted(
        result["coverage"].items(),
        key=lambda pair: pair[1]["rows"],
        reverse=True
    )[:5]:
        print(
            f"  {state}: {coverage['rows']:,} rows, "
            f"{coverage['districts']} districts, "
            f"{coverage['year_min']}-{coverage['year_max']}, "
            f"{coverage['resolution_status']}"
        )

    del result
    gc.collect()

print("\nRESULT: ALL SEASON LOADER ASSERTIONS PASSED")
