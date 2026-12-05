import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.location_reference import LocationReference

resolver = LocationReference()

tests = [
    ("district", "RAIBARELI", "Uttar Pradesh"),
    ("district", "BARABANKI", "Uttar Pradesh"),
    ("district", "ALLAHABAD", "Uttar Pradesh"),
    ("district", "PRAYAGRAJ", "Uttar Pradesh"),
    ("state", "Jammu And Kashmir", ""),
    ("state", "Dadra and Nagar Haveli and Daman and Diu", ""),
]

print("=" * 94)
print("LOCATION ALIAS REGRESSION")
print("=" * 94)

failed = 0

for level, name, state in tests:
    result = resolver.resolve(level, name, state=state)
    matched = result.get("matched") or {}

    status = result.get("status")
    canonical = matched.get("canonical_name", "-")
    alias = result.get("alias_matched", False)

    print(
        f"{name:42} | {status:18} | "
        f"{canonical:25} | alias={alias}"
    )

    if name == "RAIBARELI":
        passed = status == "observed_unverified" and canonical == "Rae Bareli" and alias
    elif name == "BARABANKI":
        passed = status == "observed_unverified" and canonical == "Bara Banki" and alias
    elif name == "ALLAHABAD":
        passed = status in {"unmatched", "review_required"} and not alias
    elif name == "PRAYAGRAJ":
        passed = status == "observed_unverified" and canonical == "Prayagraj" and not alias
    elif name == "Jammu And Kashmir":
        passed = status == "observed_unverified"
    else:
        passed = status == "review_required"

    if not passed:
        failed += 1
        print("  FAIL: Unexpected resolver result")
    else:
        print("  PASS")

print("\n" + "=" * 94)
print(f"RESULT: {len(tests) - failed}/{len(tests)} passed")
print("Duplicate groups collapsed:", resolver.duplicate_groups_collapsed)
print("=" * 94)

if failed:
    raise SystemExit(1)
