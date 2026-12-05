from pathlib import Path
from datetime import datetime
import csv
import json
import math
import re
import sys
import time

import pdfplumber


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"

SOURCES = [
    {
        "file": "January_WL_1994-2025.pdf",
        "season": "January",
        "output": "groundwater_levels_january_1994_2025.csv",
    },
    {
        "file": "Pre-monsoon_WL_1994-2025.pdf",
        "season": "Pre-monsoon",
        "output": "groundwater_levels_premonsoon_1994_2025.csv",
    },
    {
        "file": "August_WL_1994-2025.pdf",
        "season": "August",
        "output": "groundwater_levels_august_1994_2025.csv",
    },
]

DATE_RE = re.compile(r"^\d{2}-\d{2}-\d{2,4}$")
NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")

DATA_FIELDS = [
    "state",
    "district",
    "block",
    "village",
    "latitude",
    "longitude",
    "measurement_date",
    "water_level_mbgl",
    "season",
    "source_pdf",
    "source_page",
]


def group_rows(words, tolerance=2):
    rows = []

    for word in sorted(words, key=lambda x: (x["top"], x["x0"])):
        if not rows or abs(word["top"] - rows[-1]["top"]) > tolerance:
            rows.append({
                "top": word["top"],
                "words": [word],
            })
        else:
            rows[-1]["words"].append(word)

    return rows


def parse_date(value):
    for fmt in ("%d-%m-%y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass

    return None


def parse_page(page):
    words = page.extract_words(x_tolerance=2, y_tolerance=2)

    if not words:
        return False, [], "empty_page"

    rows = group_rows(words)

    aliases = {
        "state": ["state", "stateut"],
        "district": ["district"],
        "block": ["block"],
        "village": ["village", "villagena"],
        "latitude": ["latitude", "latitute"],
        "longitude": ["longitude"],
        "date": ["date"],
    }

    header = None
    header_top = None

    for row in rows:
        tokens = {
            re.sub(r"[^a-z]", "", word["text"].lower()): word["x0"]
            for word in row["words"]
        }

        found = {}

        for field, names in aliases.items():
            for name in names:
                if name in tokens:
                    found[field] = tokens[name]
                    break

        if len(found) == 7:
            header = found
            header_top = row["top"]
            break

    if not header:
        return False, [], "header_not_found"

    text_starts = [
        header["state"],
        header["district"],
        header["block"],
        header["village"],
    ]

    records = []
    rejected_rows = 0

    for row in rows:
        if row["top"] <= header_top:
            continue

        row_words = sorted(row["words"], key=lambda w: w["x0"])

        # Latitude: first numeric coordinate in the latitude column.
        lat_word = next((
            word for word in row_words
            if word["x0"] >= header["latitude"] - 2
            and NUM_RE.fullmatch(word["text"])
            and -90 <= float(word["text"]) <= 90
        ), None)

        if lat_word is None:
            continue

        # Longitude: first valid numeric coordinate after latitude.
        lon_word = next((
            word for word in row_words
            if word["x0"] >= header["longitude"] - 2
            and word["x0"] > lat_word["x0"]
            and NUM_RE.fullmatch(word["text"])
            and -180 <= float(word["text"]) <= 180
        ), None)

        date_word = next((
            word for word in row_words
            if DATE_RE.fullmatch(word["text"])
        ), None)

        if lon_word is None or date_word is None:
            rejected_rows += 1
            continue

        measurement_date = parse_date(date_word["text"])

        if measurement_date is None:
            rejected_rows += 1
            continue

        # Water level is the rightmost numeric value after longitude.
        # The date is excluded because it does not match NUM_RE.
        wl_candidates = [
            word for word in row_words
            if word["x0"] > lon_word["x0"]
            and NUM_RE.fullmatch(word["text"])
        ]

        if not wl_candidates:
            rejected_rows += 1
            continue

        wl_word = max(wl_candidates, key=lambda word: word["x0"])

        latitude = float(lat_word["text"])
        longitude = float(lon_word["text"])
        water_level = float(wl_word["text"])

        if not all(map(math.isfinite, [
            latitude, longitude, water_level
        ])):
            rejected_rows += 1
            continue

        # Assign location words using the nearest preceding header start.
        # Midpoint boundaries are deliberately avoided.
        cells = [[] for _ in range(4)]

        for word in row_words:
            if word["x0"] >= lat_word["x0"]:
                continue

            if DATE_RE.fullmatch(word["text"]):
                continue

            eligible = [
                index
                for index, start in enumerate(text_starts)
                if word["x0"] >= start - 3
            ]

            if eligible:
                cells[max(eligible)].append(word["text"])

        location = [
            " ".join(cell).strip()
            for cell in cells
        ]

        if not all(location):
            rejected_rows += 1
            continue

        records.append({
            "state": location[0],
            "district": location[1],
            "block": location[2],
            "village": location[3],
            "latitude": latitude,
            "longitude": longitude,
            "measurement_date": measurement_date,
            "water_level_mbgl": water_level,
        })

    status = "ok" if records else "header_found_no_records"

    if rejected_rows:
        status += f";rejected_rows={rejected_rows}"

    return True, records, status


def extract_pdf(source):
    filename = source["file"]
    season = source["season"]

    pdf_path = RAW_DIR / filename
    final_path = OUT_DIR / source["output"]
    partial_path = OUT_DIR / (source["output"] + ".partial")

    if not pdf_path.exists():
        raise FileNotFoundError(f"Missing source PDF: {pdf_path}")

    started = time.time()

    stats = {
        "source_pdf": filename,
        "season": season,
        "pages_total": 0,
        "pages_header_detected": 0,
        "pages_header_missing": 0,
        "pages_with_records": 0,
        "pages_without_records": 0,
        "pages_with_errors": 0,
        "records_extracted": 0,
    }

    print("\n" + "=" * 100)
    print(f"STARTING: {filename}")
    print("=" * 100)
    sys.stdout.flush()

    with pdfplumber.open(pdf_path) as pdf:
        stats["pages_total"] = len(pdf.pages)

        with partial_path.open(
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as csv_file:

            writer = csv.DictWriter(
                csv_file,
                fieldnames=DATA_FIELDS,
                extrasaction="ignore",
            )
            writer.writeheader()

            audit_path = OUT_DIR / "groundwater_extraction_page_audit.csv"
            audit_exists = audit_path.exists()

            with audit_path.open(
                "a",
                newline="",
                encoding="utf-8-sig" if not audit_exists else "utf-8",
            ) as audit_file:

                audit_writer = csv.DictWriter(
                    audit_file,
                    fieldnames=[
                        "source_pdf",
                        "season",
                        "page",
                        "header_detected",
                        "records_extracted",
                        "status",
                    ],
                )

                if not audit_exists:
                    audit_writer.writeheader()

                for page_index, page in enumerate(pdf.pages):
                    page_number = page_index + 1

                    try:
                        header_found, records, status = parse_page(page)

                        if header_found:
                            stats["pages_header_detected"] += 1
                        else:
                            stats["pages_header_missing"] += 1

                        if records:
                            stats["pages_with_records"] += 1
                        else:
                            stats["pages_without_records"] += 1

                        for record in records:
                            record["season"] = season
                            record["source_pdf"] = filename
                            record["source_page"] = page_number
                            writer.writerow(record)

                        stats["records_extracted"] += len(records)

                    except Exception as exc:
                        stats["pages_with_errors"] += 1
                        status = f"page_error:{type(exc).__name__}:{str(exc)[:180]}"
                        header_found = False
                        records = []

                    audit_writer.writerow({
                        "source_pdf": filename,
                        "season": season,
                        "page": page_number,
                        "header_detected": header_found,
                        "records_extracted": len(records),
                        "status": status,
                    })

                    if page_number % 250 == 0 or page_number == stats["pages_total"]:
                        elapsed = time.time() - started
                        print(
                            f"{filename} | "
                            f"{page_number:,}/{stats['pages_total']:,} pages | "
                            f"records={stats['records_extracted']:,} | "
                            f"errors={stats['pages_with_errors']} | "
                            f"elapsed={elapsed / 60:.1f} min"
                        )
                        sys.stdout.flush()

    # Publish the season CSV only after the PDF finishes.
    partial_path.replace(final_path)

    stats["output_file"] = str(final_path.relative_to(ROOT))
    stats["elapsed_seconds"] = round(time.time() - started, 2)

    print(f"\nCOMPLETED: {filename}")
    print(json.dumps(stats, indent=2))
    sys.stdout.flush()

    return stats


def combine_season_files():
    final_path = OUT_DIR / "groundwater_levels_india_1994_2025.csv"
    partial_path = OUT_DIR / "groundwater_levels_india_1994_2025.csv.partial"

    total = 0

    with partial_path.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as output_file:

        writer = csv.DictWriter(
            output_file,
            fieldnames=DATA_FIELDS,
        )
        writer.writeheader()

        for source in SOURCES:
            input_path = OUT_DIR / source["output"]

            print(f"Combining {input_path.name}...")
            count = 0

            with input_path.open(
                "r",
                newline="",
                encoding="utf-8-sig",
            ) as input_file:

                reader = csv.DictReader(input_file)

                for row in reader:
                    writer.writerow(row)
                    count += 1

            print(f"  Added {count:,} records")
            total += count

    partial_path.replace(final_path)

    print(f"\nCombined national dataset: {final_path}")
    print(f"Total combined records: {total:,}")

    return total


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Start a fresh page audit for this extraction run.
    audit_path = OUT_DIR / "groundwater_extraction_page_audit.csv"

    if audit_path.exists():
        audit_path.unlink()

    summaries = []

    for source in SOURCES:
        summaries.append(extract_pdf(source))

    combined_records = combine_season_files()

    summary = {
        "dataset": "India groundwater levels 1994-2025",
        "combined_records": combined_records,
        "sources": summaries,
        "outputs": {
            "national_csv": "groundwater_levels_india_1994_2025.csv",
            "page_audit": "groundwater_extraction_page_audit.csv",
        },
        "notes": [
            "Original measurement dates are retained and normalized to YYYY-MM-DD.",
            "Water levels are in metres below ground level (mbgl).",
            "Source PDF and 1-based source page are retained.",
            "Duplicate-looking station measurements are not automatically removed.",
            "Existing regional datasets are not modified.",
        ],
    }

    summary_path = OUT_DIR / "groundwater_extraction_summary.json"

    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 100)
    print("EXTRACTION PIPELINE FINISHED")
    print("=" * 100)
    print(json.dumps(summary, indent=2))
    print(f"\nSummary saved to: {summary_path}")


if __name__ == "__main__":
    main()
