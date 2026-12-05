import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import csv
import inspect
from collections import Counter
from src.data_engine import load_levels

FILES = [
    Path("data/processed/groundwater_levels_january_1994_2025.csv"),
    Path("data/processed/groundwater_levels_august_1994_2025.csv"),
    Path("data/processed/groundwater_levels_premonsoon_1994_2025.csv"),
]

print("=" * 76)
print("NATIONAL HISTORICAL DATASET COVERAGE AUDIT")
print("=" * 76)

for path in FILES:
    print(f"\nDATASET: {path.name}")

    if not path.exists():
        print("  MISSING")
        continue

    print(f"  Size: {path.stat().st_size / (1024 * 1024):.1f} MB")

    states = Counter()
    dates = Counter()
    rows = 0
    headers = []

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []

        state_field = next(
            (h for h in headers if h.strip().casefold() in
             ("state", "state_name", "state/ut")), None
        )
        date_field = next(
            (h for h in headers if h.strip().casefold() in
             ("date", "observation_date", "data_acquisition_time",
              "period", "year")), None
        )

        for row in reader:
            rows += 1
            if state_field:
                states[(row.get(state_field) or "").strip()] += 1
            if date_field:
                dates[(row.get(date_field) or "").strip()] += 1

            if rows == 1:
                print("  Sample:", {
                    k: row.get(k) for k in headers[:12]
                })

    print("  Rows:", rows)
    print("  Columns:", headers)
    print("  State field:", state_field)
    print("  Distinct state labels:", len([s for s in states if s]))
    print("  Top state labels:", states.most_common(8))
    print("  Date/period field:", date_field)
    print("  Date/period examples:", dates.most_common(8))

print("\n" + "=" * 76)
print("CURRENT LOADER IMPLEMENTATION")
print("=" * 76)
print(inspect.getsource(load_levels))

print("\nAUDIT COMPLETE — NO SOURCE FILES MODIFIED")

