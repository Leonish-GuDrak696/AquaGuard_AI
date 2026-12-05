
import csv
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import pdfplumber


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent

PDF_PATH = ROOT / "data" / "raw" / "January_2026.pdf"
OUTPUT_DIR = ROOT / "data" / "processed"

OUTPUT_CSV = OUTPUT_DIR / "groundwater_levels_india_jan_2026.csv"
REJECTED_CSV = OUTPUT_DIR / "january_2026_rejected_rows.csv"
REPORT_JSON = OUTPUT_DIR / "january_2026_validation.json"

SOURCE_FILE = "January_2026.pdf"
SOURCE_PERIOD = "Pre-Monsoon January - 2026"

# Tested column boundaries. Assign words by their horizontal centre.
BOUNDS = [157, 249, 374, 479, 542, 594, 668]

DATE_PATTERN = re.compile(r"^\d{2}-\d{2}-\d{4}$")


# ---------------------------------------------------------
# PDF ROW RECONSTRUCTION
# ---------------------------------------------------------

def group_words_into_rows(words, tolerance=2.5):
    """Group PDF words sharing approximately the same vertical position."""

    grouped = []

    for word in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if not grouped or abs(word["top"] - grouped[-1][0]) > tolerance:
            grouped.append((word["top"], [word]))
        else:
            grouped[-1][1].append(word)

    return [items for _, items in grouped]


def reconstruct_columns(words):
    """Reconstruct the eight table columns using word-centre positions."""

    columns = [[] for _ in range(8)]

    for word in words:
        centre = (word["x0"] + word["x1"]) / 2

        column_index = next(
            (i for i, boundary in enumerate(BOUNDS) if centre < boundary),
            7
        )

        columns[column_index].append(word["text"])

    return [" ".join(column).strip() for column in columns]


# ---------------------------------------------------------
# VALUE VALIDATION
# ---------------------------------------------------------

def parse_float(value):
    value = value.strip().replace(",", "")

    if not value:
        raise ValueError("Missing numeric value")

    number = float(value)

    if not math.isfinite(number):
        raise ValueError("Non-finite numeric value")

    return number


def parse_date(value):
    return datetime.strptime(value.strip(), "%d-%m-%Y").date()


# ---------------------------------------------------------
# TARGETED ADMINISTRATIVE REPAIR
# ---------------------------------------------------------

def normalize_administration(state, district, block, latitude, longitude):
    """
    Repair only the identified Dadra and Nagar Haveli and Daman and Diu
    administrative-cell corruption.

    Original extracted labels are retained separately.
    """

    raw_state = state
    raw_district = district
    raw_block = block

    if "Dadra" in state:
        state = "Dadra and Nagar Haveli and Daman and Diu"

        if 20.00 <= latitude <= 20.34 and 72.90 <= longitude <= 73.20:
            district = "Dadra and Nagar Haveli"

        elif 20.35 <= latitude <= 20.50 and 72.80 <= longitude <= 72.90:
            district = "Daman"

        elif 20.65 <= latitude <= 20.75 and 70.80 <= longitude <= 71.00:
            district = "Diu"

        else:
            district = ""

        # The source block text is interleaved and cannot be trusted.
        block = ""

    return (
        state,
        district,
        block,
        raw_state,
        raw_district,
        raw_block
    )


# ---------------------------------------------------------
# EXTRACTION
# ---------------------------------------------------------

def main():

    if not PDF_PATH.exists():
        raise FileNotFoundError(f"Source PDF not found: {PDF_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    accepted = []
    rejected = []

    state_counts = Counter()
    district_counts = Counter()
    quality_counts = Counter()

    total_pages = 0
    candidate_rows = 0
    rows_without_date = 0
    rows_with_wrong_date_column = 0

    print("Opening January 2026 groundwater PDF...")

    with pdfplumber.open(PDF_PATH) as pdf:

        total_pages = len(pdf.pages)

        for page_number, page in enumerate(pdf.pages, start=1):

            words = page.extract_words(
                x_tolerance=2,
                y_tolerance=3
            )

            rows = group_words_into_rows(words)

            for row_words in rows:

                columns = reconstruct_columns(row_words)

                # Ignore headings, page furniture and unrelated text.
                if not any(DATE_PATTERN.fullmatch(v) for v in columns):
                    rows_without_date += 1
                    continue

                candidate_rows += 1

                # The date must be in column 7 (zero-indexed 6).
                if not DATE_PATTERN.fullmatch(columns[6]):
                    rows_with_wrong_date_column += 1

                    rejected.append({
                        "source_page": page_number,
                        "raw_columns": " | ".join(columns),
                        "rejection_reason": "Date found outside expected date column"
                    })
                    continue

                state, district, block, village = columns[:4]
                latitude_text, longitude_text = columns[4:6]
                date_text = columns[6]
                depth_text = columns[7]

                                # Preserve original village text for extraction audit.
                source_village = village
                recovery_note = ""

                # Explicit visual recoveries from PDF character overlap.
                if (
                    page_number == 330
                    and state == "Rajasthan"
                    and district == "Jaipur (Gramin)"
                    and block == "Sanganer"
                    and village == "Indra Gandhi Nagar Sector"
                    and latitude_text == "5. 26.83889"
                ):
                    village = "Indra Gandhi Nagar Sector 5"
                    latitude_text = "26.83889"
                    recovery_note = "Page 330: visually verified coordinate recovery"

                elif (
                    page_number == 330
                    and state == "Rajasthan"
                    and district == "Jaipur (Gramin)"
                    and block == "Sanganer"
                    and village == "Ropara Govindpura JDA"
                    and latitude_text == "Zone 2160.85417"
                ):
                    village = "Ropara Govindpura JDA Zone 2"
                    latitude_text = "26.85417"
                    recovery_note = "Page 330: visually verified coordinate recovery"

                elif (
                    page_number == 344
                    and state == "Rajasthan"
                    and district == "Kota"
                    and block == "Ladpura"
                    and village == "Mahaveer Nagar Extension"
                    and latitude_text == "W2a5rd.1 N41o4 625"
                ):
                    latitude_text = "25.14142"
                    recovery_note = "Page 344: visually verified coordinate recovery"

                try:
                    latitude = parse_float(latitude_text)
                    longitude = parse_float(longitude_text)
                    depth = parse_float(depth_text)
                    observation_date = parse_date(date_text)

                    if not (-90 <= latitude <= 90):
                        raise ValueError("Latitude outside valid geographic range")

                    if not (-180 <= longitude <= 180):
                        raise ValueError("Longitude outside valid geographic range")

                    (
                        normalized_state,
                        normalized_district,
                        normalized_block,
                        raw_state,
                        raw_district,
                        raw_block
                    ) = normalize_administration(
                        state,
                        district,
                        block,
                        latitude,
                        longitude
                    )

                    quality_flags = []

                    if recovery_note:
                        quality_flags.append("pdf_text_overlap_recovered")

                    if not normalized_state:
                        quality_flags.append("missing_state")

                    if not normalized_district:
                        quality_flags.append("missing_district")

                    if not village:
                        quality_flags.append("missing_village")

                    if not normalized_block:
                        quality_flags.append("missing_block")

                    if depth < 0:
                        quality_flags.append("negative_depth_review")

                    if depth > 300:
                        quality_flags.append("unusually_high_depth_review")

                    if normalized_state == "Dadra and Nagar Haveli and Daman and Diu":
                        if not normalized_district:
                            quality_flags.append("dadra_ut_location_unresolved")

                    quality_status = (
                        "review_required" if quality_flags else "parsed"
                    )

                    record = {
                        "state": normalized_state,
                        "district": normalized_district,
                        "block": normalized_block,
                        "village": village,
                        "latitude": latitude,
                        "longitude": longitude,
                        "observation_date": observation_date.isoformat(),
                        "depth_to_water_m": depth,
                        "source_file": SOURCE_FILE,
                        "source_period": SOURCE_PERIOD,
                        "source_page": page_number,
                        "source_state_label": raw_state,
                        "source_district_label": raw_district,
                        "source_block_label": raw_block,
                        "quality_status": quality_status,
                        "quality_flags": ";".join(quality_flags),
                        "source_village_label": source_village,
                        "coordinate_recovery_note": recovery_note,
                    }

                    accepted.append(record)

                    state_counts[normalized_state] += 1

                    if normalized_district:
                        district_counts[
                            (normalized_state, normalized_district)
                        ] += 1

                    quality_counts[quality_status] += 1

                    for flag in quality_flags:
                        quality_counts[f"flag:{flag}"] += 1

                except (ValueError, TypeError) as error:

                    rejected.append({
                        "source_page": page_number,
                        "raw_columns": " | ".join(columns),
                        "rejection_reason": str(error)
                    })

            if page_number % 50 == 0:
                print(
                    f"Processed {page_number}/{total_pages} pages | "
                    f"Accepted: {len(accepted)} | "
                    f"Rejected: {len(rejected)}"
                )

    # -----------------------------------------------------
    # CSV EXPORT
    # -----------------------------------------------------

    output_fields = [
        "state",
        "district",
        "block",
        "village",
        "latitude",
        "longitude",
        "observation_date",
        "depth_to_water_m",
        "source_file",
        "source_period",
        "source_page",
        "source_state_label",
        "source_district_label",
        "source_block_label",
        "quality_status",
        "source_village_label",
        "coordinate_recovery_note",
        "quality_flags"
    ]

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=output_fields)
        writer.writeheader()
        writer.writerows(accepted)

    rejected_fields = [
        "source_page",
        "raw_columns",
        "rejection_reason"
    ]

    with REJECTED_CSV.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=rejected_fields)
        writer.writeheader()
        writer.writerows(rejected)

    # -----------------------------------------------------
    # VALIDATION REPORT
    # -----------------------------------------------------

    date_counts = Counter(
        row["observation_date"] for row in accepted
    )

    report = {
        "source_file": SOURCE_FILE,
        "source_period": SOURCE_PERIOD,
        "total_pdf_pages": total_pages,
        "candidate_rows": candidate_rows,
        "accepted_rows": len(accepted),
        "rejected_rows": len(rejected),
        "rows_without_detected_date": rows_without_date,
        "rows_with_date_in_wrong_column": rows_with_wrong_date_column,
        "unique_states_or_uts": len(state_counts),
        "unique_state_district_pairs": len(district_counts),
        "observation_dates": dict(date_counts),
        "state_counts": dict(sorted(state_counts.items())),
        "district_counts": {
            f"{state} | {district}": count
            for (state, district), count in sorted(district_counts.items())
        },
        "quality_counts": dict(sorted(quality_counts.items())),
        "output_csv": str(OUTPUT_CSV.relative_to(ROOT)),
        "rejected_csv": str(REJECTED_CSV.relative_to(ROOT)),
        "validation_checks": {
            "all_accepted_rows_have_valid_coordinates": all(
                -90 <= row["latitude"] <= 90
                and -180 <= row["longitude"] <= 180
                for row in accepted
            ),
            "all_accepted_rows_have_valid_dates": all(
                bool(DATE_PATTERN.fullmatch(
                    datetime.strptime(
                        row["observation_date"], "%Y-%m-%d"
                    ).strftime("%d-%m-%Y")
                ))
                for row in accepted
            ),
            "all_accepted_rows_have_finite_depth": all(
                math.isfinite(row["depth_to_water_m"])
                for row in accepted
            ),
            "all_accepted_rows_have_source_page": all(
                1 <= row["source_page"] <= total_pages
                for row in accepted
            )
        }
    }

    with REPORT_JSON.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    print("\n" + "=" * 65)
    print("JANUARY 2026 EXTRACTION COMPLETE")
    print("=" * 65)

    print(f"PDF pages:                  {total_pages}")
    print(f"Candidate rows:             {candidate_rows}")
    print(f"Accepted rows:              {len(accepted)}")
    print(f"Rejected rows:              {len(rejected)}")
    print(f"State/UT coverage:          {len(state_counts)}")
    print(f"State-district pairs:       {len(district_counts)}")
    print(f"Rows with wrong date col:   {rows_with_wrong_date_column}")

    print("\nSTATE/UT COUNTS")
    for state, count in sorted(state_counts.items()):
        print(f"{state:48} {count:>6}")

    print("\nQUALITY FLAGS")
    for label, count in sorted(quality_counts.items()):
        print(f"{label:48} {count:>6}")

    print("\nOUTPUT FILES")
    print(OUTPUT_CSV)
    print(REJECTED_CSV)
    print(REPORT_JSON)

    print("\nVALIDATION CHECKS")
    for check, passed in report["validation_checks"].items():
        print(f"{check}: {'PASS' if passed else 'FAIL'}")


if __name__ == "__main__":
    main()
