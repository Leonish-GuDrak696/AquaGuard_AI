import csv
import re
from pathlib import Path
from collections import Counter

BASE = Path("data/processed")

FILES = {
    "II": "india_district_groundwater_resources_2025.csv",
    "III_B": "india_district_groundwater_categories_2025.csv",
    "III_D": "india_district_category_resources_2025.csv",
}

def norm(value):
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()

STATE_ALIASES = {
    "chhatisgarh": "Chhattisgarh",
    "andaman & nicobar island": "Andaman & Nicobar Islands",
    "uttarakhnad": "Uttarakhand",
}

DISTRICT_ALIASES = {
    ("chhattisgarh", "gourela-pendra- marwahi"):
        "Gourela-Pendra-Marwahi",

    ("chhattisgarh", "khairagarh- chhuikhadan_ganda i"):
        "Khairagarh-Chhuikhadan_Gandai",

    ("chhattisgarh", "khairagarh- chhuikhadan_gandai"):
        "Khairagarh-Chhuikhadan_Gandai",

    ("chhattisgarh", "mohla- manpur_ambagarhchowk i"):
        "Mohla-Manpur_Ambagarhchowki",

    ("chhattisgarh", "mohla- manpur_ambagarhch owki"):
        "Mohla-Manpur_Ambagarhchowki",

    ("chhattisgarh", "mohla- manpur_ambagarhchowki"):
        "Mohla-Manpur_Ambagarhchowki",

    ("dadra and nagar haveli and daman and diu", "dadra and nagar haveli"):
        "Dadra Nagar Haveli",

    ("dadra and nagar haveli and daman and diu", "dadra nagar haveli"):
        "Dadra Nagar Haveli",

    ("jammu & kashmir", "kupwarar"):
        "Kupwara",
}

def canonicalize(state, district):
    raw_state = (state or "").strip()
    raw_district = (district or "").strip()

    canonical_state = STATE_ALIASES.get(norm(raw_state), raw_state)
    state_key = norm(canonical_state)

    canonical_district = DISTRICT_ALIASES.get(
        (state_key, norm(raw_district)),
        raw_district
    )

    return canonical_state, canonical_district

datasets = {}
audit_rows = []

for dataset_name, filename in FILES.items():
    path = BASE / filename

    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    canonical_pairs = []
    raw_pairs = []

    for row in rows:
        raw_state = row["state"]
        raw_district = row["district"]

        canonical_state, canonical_district = canonicalize(
            raw_state, raw_district
        )

        raw_pairs.append((raw_state, raw_district))
        canonical_pairs.append((
            norm(canonical_state),
            norm(canonical_district)
        ))

        if (
            norm(raw_state) != norm(canonical_state)
            or norm(raw_district) != norm(canonical_district)
        ):
            audit_rows.append({
                "dataset": dataset_name,
                "source_state": raw_state,
                "source_district": raw_district,
                "canonical_state": canonical_state,
                "canonical_district": canonical_district,
            })

    duplicates = [
        (pair, count)
        for pair, count in Counter(canonical_pairs).items()
        if count > 1
    ]

    datasets[dataset_name] = set(canonical_pairs)

    print(f"\n{dataset_name}")
    print("Rows:", len(rows))
    print("Unique canonical pairs:", len(set(canonical_pairs)))
    print("Canonical duplicates:", duplicates[:10])

print("\nCANONICAL CROSS-ANNEXURE COMPARISON")

all_match = True

for a, b in [("II", "III_B"), ("II", "III_D"), ("III_B", "III_D")]:
    only_a = sorted(datasets[a] - datasets[b])
    only_b = sorted(datasets[b] - datasets[a])
    matched = datasets[a] == datasets[b]

    print(f"\n{a} vs {b}")
    print("Only in", a, ":", only_a)
    print("Only in", b, ":", only_b)
    print("Exact canonical match:", matched)

    all_match = all_match and matched

audit_path = BASE / "india_2025_geographic_reconciliation.csv"

with audit_path.open("w", encoding="utf-8-sig", newline="") as f:
    fields = [
        "dataset", "source_state", "source_district",
        "canonical_state", "canonical_district"
    ]
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(audit_rows)

print("\nRECONCILIATION AUDIT")
print("Alias applications:", len(audit_rows))
print("Audit file:", audit_path)
print("\nFINAL RESULT:", "PASS" if all_match else "REVIEW REQUIRED")
