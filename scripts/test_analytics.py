import sys
from pathlib import Path
from datetime import datetime
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data_engine import load_all
from src.analytics import build_state_analytics, national_resource_overview


def serialise(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Cannot serialise {type(value)}")


if __name__ == "__main__":
    print("Loading datasets...")
    data = load_all()

    for state in ("Rajasthan", "Uttar Pradesh"):
        print(f"\n{'=' * 60}")
        print(state)

        result = build_state_analytics(data, state)
        overview = result["overview"]

        print("Level observations:", overview["level_observations"])
        print("Level stations:", overview["level_stations"])
        print("Latest level date:", overview["latest_level_date"])
        print("District summaries:", len(result["district_levels"]))
        print("Station trends:", len(result["station_trends"]))
        print("District trend summaries:", len(result["district_trends"]))
        print("District quality summaries:", len(result["district_quality"]))

        print("\nSample district summaries:")
        print(json.dumps(
            result["district_levels"][:3],
            indent=2,
            default=serialise
        ))

        print("\nSample station trends:")
        print(json.dumps(
            result["station_trends"][:3],
            indent=2,
            default=serialise
        ))

    national = national_resource_overview(data)
    print("\nNational resource rows:", national["state_count"])
    print("National category rows:", national["category_state_count"])
    print("\nAnalytics verification complete.")
