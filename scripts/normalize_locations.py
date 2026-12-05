import csv
from pathlib import Path

ROOT = Path.cwd()
REF = ROOT / "data" / "reference"
SOURCE = ROOT / "data" / "processed"
OUTPUT = ROOT / "data" / "processed" / "normalized"
OUTPUT.mkdir(parents=True, exist_ok=True)

LEVELS = ["state", "district", "block", "village"]

FILES = [
    "groundwater_levels_january_1994_2025.csv",
    "groundwater_levels_premonsoon_1994_2025.csv",
    "groundwater_levels_august_1994_2025.csv",
    "groundwater_levels_india_jan_2026.csv",
]

def key(value):
    return (value or "").strip().casefold()

# Load approved aliases.
aliases = {}
with (REF / "location_aliases.csv").open(
    encoding="utf-8-sig", newline=""
) as f:
    for row in csv.DictReader(f):
        if row["status"].strip().casefold() == "approved":
            aliases[(row["level"].strip().lower(), key(row["raw_name"]))] = (
                row["canonical_name"].strip()
            )

# Load review candidates.
review = set()
with (REF / "location_review_queue.csv").open(
    encoding="utf-8-sig", newline=""
) as f:
    for row in csv.DictReader(f):
        if row["status"].strip().casefold() == "review_required":
            review.add((row["level"].strip().lower(), key(row["raw_name"])))

print("Loaded approved aliases:", len(aliases))
print("Loaded review candidates:", len(review))

for filename in FILES:
    source_path = SOURCE / filename
    output_path = OUTPUT / filename.replace(".csv", "_normalized.csv")

    total = 0
    changed = 0
    flagged = 0

    print("\nProcessing:", filename)

    with source_path.open(
        encoding="utf-8-sig", newline=""
    ) as source, output_path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as destination:

        reader = csv.DictReader(source)
        original_fields = reader.fieldnames or []

        extra_fields = []
        for level in LEVELS:
            extra_fields.extend([
                f"normalized_{level}",
                f"{level}_normalization_status",
            ])

        writer = csv.DictWriter(
            destination,
            fieldnames=original_fields + extra_fields,
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in reader:
            total += 1
            normalized = dict(row)

            for level in LEVELS:
                raw = (row.get(level) or "").strip()
                lookup = (level, key(raw))

                if lookup in aliases:
                    value = aliases[lookup]
                    status = "auto_approved_alias"
                    if value != raw:
                        changed += 1

                elif lookup in review:
                    value = raw
                    status = "review_required"
                    flagged += 1

                else:
                    value = raw
                    status = "unchanged_unverified"

                normalized[f"normalized_{level}"] = value
                normalized[f"{level}_normalization_status"] = status

            writer.writerow(normalized)

    print("  Records:", total)
    print("  Approved alias changes:", changed)
    print("  Review flags:", flagged)
    print("  Output:", output_path)

print("\n" + "=" * 65)
print("NORMALIZATION COMPLETE")
print("Original datasets untouched.")
print("Normalized copies:", OUTPUT)
print("=" * 65)
