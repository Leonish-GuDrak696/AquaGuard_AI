import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.national_trends import build_national_historical_trends


def print_screen(label, values):
    print(f"{label} quality screen:")
    print("  Candidates for backtesting:", values["candidate_for_backtesting"])
    print("  Review required:", values["review_required"])
    print("  OLS trend eligible:", values["ols_eligible"])


for season in ("January", "August", "Pre-monsoon"):
    result = build_national_historical_trends(season)

    print("\n" + "=" * 72)
    print(season.upper())
    print("=" * 72)
    print("Source rows:", f'{result["source_rows"]:,}')
    print("Valid observations:", f'{result["valid_observations"]:,}')
    print("States / state groups:", result["state_count"])
    print("District groups:", result["district_count"])
    print("Invalid observations skipped:", result["skipped_invalid_observations"])

    print_screen("State", result["state_quality_screen"])
    print_screen("District", result["district_quality_screen"])

    print("Written outputs:")
    for key, path in result["files"].items():
        print(f"  {key}: {path}")

    print("Nationwide location-proxy trends: DISABLED")
    print("Raw locality observations and coordinates: RETAINED")

print("\nAll three district-first seasonal datasets rebuilt.")
