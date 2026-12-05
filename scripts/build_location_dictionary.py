from pathlib import Path
import csv
from collections import defaultdict

ROOT = Path.cwd()
DATA = ROOT / "data" / "processed"
OUT = ROOT / "data" / "reference"
OUT.mkdir(parents=True, exist_ok=True)

FILES = [
    "groundwater_levels_january_1994_2025.csv",
    "groundwater_levels_premonsoon_1994_2025.csv",
    "groundwater_levels_august_1994_2025.csv",
    "groundwater_levels_india_jan_2026.csv",
]

LEVELS = ["state", "district", "block", "village"]

# key -> accumulated evidence
dictionary = defaultdict(lambda: {
    "count": 0,
    "sources": set(),
    "pages": set(),
})

total_rows = 0

for filename in FILES:
    path = DATA / filename
    print(f"Processing: {filename}")

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        for row in reader:
            total_rows += 1

            hierarchy = {
                level: (row.get(level) or "").strip()
                for level in LEVELS
            }

            page = (row.get("source_page") or "").strip()

            for index, level in enumerate(LEVELS):
                name = hierarchy[level]
                if not name:
                    continue

                parents = {
                    "state": hierarchy["state"],
                    "district": hierarchy["district"] if index >= 2 else "",
                    "block": hierarchy["block"] if index >= 3 else "",
                }

                key = (
                    level,
                    parents["state"],
                    parents["district"],
                    parents["block"],
                    name,
                    "dataset_value",
                )

                item = dictionary[key]
                item["count"] += 1
                item["sources"].add(filename)
                if page:
                    item["pages"].add(f"{filename}:p{page}")

            # Preserve original source labels from the January 2026 dataset.
            source_columns = {
                "state": "source_state_label",
                "district": "source_district_label",
                "block": "source_block_label",
                "village": "source_village_label",
            }

            for index, level in enumerate(LEVELS):
                source_column = source_columns[level]
                name = (row.get(source_column) or "").strip()

                if not name:
                    continue

                parents = {
                    "state": hierarchy["state"],
                    "district": hierarchy["district"] if index >= 2 else "",
                    "block": hierarchy["block"] if index >= 3 else "",
                }

                key = (
                    level,
                    parents["state"],
                    parents["district"],
                    parents["block"],
                    name,
                    "original_source_label",
                )

                item = dictionary[key]
                item["count"] += 1
                item["sources"].add(filename)
                if page:
                    item["pages"].add(f"{filename}:p{page}")

output = OUT / "location_dictionary_candidates.csv"

with output.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.writer(f)
    writer.writerow([
        "level",
        "state",
        "district",
        "block",
        "location_name",
        "observation_type",
        "occurrence_count",
        "source_files",
        "sample_source_pages",
    ])

    for key, item in sorted(dictionary.items()):
        level, state, district, block, name, observation_type = key

        writer.writerow([
            level,
            state,
            district,
            block,
            name,
            observation_type,
            item["count"],
            "; ".join(sorted(item["sources"])),
            "; ".join(sorted(item["pages"])[:5]),
        ])

print("\n" + "=" * 65)
print("LOCATION DICTIONARY CANDIDATES CREATED")
print("=" * 65)
print("Input rows processed:", total_rows)
print("Unique hierarchical candidates:", len(dictionary))
print("Output:", output.resolve())

for level in LEVELS:
    count = sum(1 for key in dictionary if key[0] == level)
    print(f"{level.title()} candidates: {count}")

print("\nOriginal datasets were not modified.")
