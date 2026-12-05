import csv
import json
import re
from pathlib import Path

import pdfplumber

PDF = Path("data/raw/national groundwater assessment, 2025.pdf")
OUT = Path("data/processed")
OUT.mkdir(parents=True, exist_ok=True)

def clean(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()

def number(value):
    value = clean(value).replace(",", "")
    if not value:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return None

def is_number(value):
    return number(value) is not None and clean(value) != ""

def optional_number(value):
    """Parse a numeric cell while preserving a genuinely blank cell as None."""
    value = clean(value).replace(",", "")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None

def write_csv(filename, rows, fields):
    path = OUT / filename
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return str(path)

def state_from_table(table):
    for row in table[:4]:
        values = [clean(v) for v in row if clean(v)]
        if len(values) == 1:
            candidate = values[0]
            if (
                candidate.upper() != "DYNAMIC GROUND WATER RESOURCES OF INDIA, 2025"
                and not candidate.lower().startswith("s. no")
                and not candidate.lower().startswith("s.no")
                and not candidate.isdigit()
            ):
                return candidate.title()
    return ""

def rows_with_serial(table, minimum_columns):
    for row in table:
        row = list(row) + [None] * max(0, minimum_columns - len(row))
        first = clean(row[0])
        second = clean(row[1])

        # Reject column-numbering rows such as 1, 2, 3 ... 16.
        # Real district/state names must not be numeric.
        if first.isdigit() and second and not is_number(second):
            yield row

def numeric_columns(row, start, end):
    return [number(row[i]) for i in range(start, end)]

resources = []
categories = []
category_resources = []
state_changes = []
unit_changes = []

audit = {
    "source_pdf": str(PDF),
    "annexures": {
        "II_district_resources": {"pages": [], "records": 0},
        "III_B_district_unit_categories": {"pages": [], "records": 0},
        "III_D_district_category_resources": {"pages": [], "records": 0},
        "V_A_state_changes": {"pages": [], "records": 0},
        "V_B_assessment_unit_changes": {"pages": [], "records": 0},
    },
    "warnings": [],
}

current_change_section = ""

with pdfplumber.open(PDF) as pdf:
    print(f"Scanning {len(pdf.pages)} PDF pages...")

    for page_index, page in enumerate(pdf.pages, start=1):
        tables = page.extract_tables()
        if not tables:
            continue

        for table in tables:
            if not table:
                continue

            blob = " ".join(clean(cell) for row in table for cell in row if clean(cell))
            compact = re.sub(r"\s+", " ", blob).lower()
            state = state_from_table(table)

            # ANNEXURE II: district-level resource availability and extraction
            is_annexure_ii = (
                "name of district" in compact
                and "ground water recharge" in compact
                and "stage of ground water extraction" in compact
                and "annual extractable ground water resource" in compact
            )

            if is_annexure_ii:
                key = "II_district_resources"
                audit["annexures"][key]["pages"].append(page_index)

                for row in rows_with_serial(table, 16):
                    if len(row) < 16:
                        continue
                    raw_values = [clean(row[i]) for i in range(2, 16)]
                    values = [optional_number(v) for v in raw_values]

                    invalid = [
                        raw for raw, parsed in zip(raw_values, values)
                        if raw not in ("", "-") and parsed is None
                    ]
                    if invalid:
                        audit["warnings"].append(
                            f"Annexure II: invalid numeric cells on PDF page "
                            f"{page_index}: {row}"
                        )
                        continue

                    resources.append({
                        "state": state,
                        "district": clean(row[1]),
                        "monsoon_rainfall_recharge_ham": values[0],
                        "monsoon_other_sources_recharge_ham": values[1],
                        "non_monsoon_rainfall_recharge_ham": values[2],
                        "non_monsoon_other_sources_recharge_ham": values[3],
                        "total_annual_recharge_ham": values[4],
                        "total_natural_discharges_ham": values[5],
                        "annual_extractable_resource_ham": values[6],
                        "irrigation_extraction_ham": values[7],
                        "industrial_extraction_ham": values[8],
                        "domestic_extraction_ham": values[9],
                        "total_annual_extraction_ham": values[10],
                        "domestic_allocation_2035_ham": values[11],
                        "net_groundwater_availability_future_ham": values[12],
                        "stage_groundwater_extraction_pct": values[13],
                        "source_pdf_page": page_index,
                        "source_annexure": "II",
                    })

            # ANNEXURE III(B): assessment-unit counts by district and category
            compact_alnum = re.sub(r"[^a-z0-9]+", "", compact)

            is_annexure_iii_b = (
                "totalno" in compact_alnum
                and "semicritical" in compact_alnum
                and "overexploited" in compact_alnum
                and "saline" in compact_alnum
                and "nameofdistrict" in compact_alnum
            )

            if is_annexure_iii_b:
                key = "III_B_district_unit_categories"
                audit["annexures"][key]["pages"].append(page_index)

                for row in rows_with_serial(table, 13):
                    if len(row) < 13:
                        continue
                    values = numeric_columns(row, 2, 13)
                    if any(v is None for v in values):
                        audit["warnings"].append(
                            f"Annexure III(B): unparsed row on PDF page {page_index}: {row}"
                        )
                        continue

                    categories.append({
                        "state": state,
                        "district": clean(row[1]),
                        "total_assessment_units": int(values[0]),
                        "safe_units": int(values[1]),
                        "safe_pct": values[2],
                        "semi_critical_units": int(values[3]),
                        "semi_critical_pct": values[4],
                        "critical_units": int(values[5]),
                        "critical_pct": values[6],
                        "over_exploited_units": int(values[7]),
                        "over_exploited_pct": values[8],
                        "saline_units": int(values[9]),
                        "saline_pct": values[10],
                        "source_pdf_page": page_index,
                        "source_annexure": "III(B)",
                    })

            # ANNEXURE III(D): district extractable resources by category
            is_annexure_iii_d = (
                "total annual extractable resource" in compact
                and "name of district" in compact
                and "semi-critical" in compact
                and "over-exploited" in compact
                and "assessed units" in compact
            )

            if is_annexure_iii_d:
                key = "III_D_district_category_resources"
                audit["annexures"][key]["pages"].append(page_index)

                for row in rows_with_serial(table, 11):
                    if len(row) < 11:
                        continue
                    raw_values = [clean(row[i]) for i in range(2, 11)]
                    values = [optional_number(v) for v in raw_values]

                    invalid = [
                        raw for raw, parsed in zip(raw_values, values)
                        if raw not in ("", "-") and parsed is None
                    ]
                    if invalid:
                        audit["warnings"].append(
                            f"Annexure III(D): invalid numeric cells on PDF page "
                            f"{page_index}: {row}"
                        )
                        continue

                    # Blank totals and category values are retained as missing.
                    category_resources.append({
                        "state": state,
                        "district": clean(row[1]),
                        "total_extractable_resource_mcm": values[0],
                        "safe_resource_mcm": values[1],
                        "safe_resource_pct": values[2],
                        "semi_critical_resource_mcm": values[3],
                        "semi_critical_resource_pct": values[4],
                        "critical_resource_mcm": values[5],
                        "critical_resource_pct": values[6],
                        "over_exploited_resource_mcm": values[7],
                        "over_exploited_resource_pct": values[8],
                        "source_pdf_page": page_index,
                        "source_annexure": "III(D)",
                    })

            # ANNEXURE V(A): state-wise assessment unit change summary
            is_annexure_v_a = (
                "state-wise summary" in compact
                and "assessment units improved" in compact
                and "assessment units deteriorated" in compact
                and "newly formed" in compact
            )

            if is_annexure_v_a:
                key = "V_A_state_changes"
                audit["annexures"][key]["pages"].append(page_index)

                for row in rows_with_serial(table, 7):
                    if len(row) < 7:
                        continue
                    values = numeric_columns(row, 2, 7)
                    if any(v is None for v in values):
                        audit["warnings"].append(
                            f"Annexure V(A): unparsed row on PDF page {page_index}: {row}"
                        )
                        continue

                    state_changes.append({
                        "state": clean(row[1]),
                        "total_assessment_units": int(values[0]),
                        "improved_units": int(values[1]),
                        "deteriorated_units": int(values[2]),
                        "unchanged_units": int(values[3]),
                        "new_or_reorganized_units": int(values[4]),
                        "source_pdf_page": page_index,
                        "source_annexure": "V(A)",
                    })

            # ANNEXURE V(B): assessment-unit-level comparison
            is_annexure_v_b = (
                "comparison of categorization of assessment units" in compact
                and "categorization 2024" in compact
                and "categorization 2025" in compact
                and "name of assessment unit" in compact
            )

            if is_annexure_v_b:
                key = "V_B_assessment_unit_changes"
                audit["annexures"][key]["pages"].append(page_index)

                for row in table:
                    row = list(row) + [None] * max(0, 10 - len(row))
                    first = clean(row[0])

                    if first.lower() in {"improved", "deteriorated"}:
                        current_change_section = first.title()
                        continue

                    if not first.isdigit() or not clean(row[1]):
                        continue

                    old_stage = number(row[3])
                    new_stage = number(row[7])

                    if old_stage is None or new_stage is None:
                        audit["warnings"].append(
                            f"Annexure V(B): unparsed stage on PDF page {page_index}: {row}"
                        )
                        continue

                    unit_changes.append({
                        "change_type": current_change_section or clean(row[9]),
                        "district_2024": clean(row[1]),
                        "assessment_unit_2024": clean(row[2]),
                        "extraction_stage_2024_pct": old_stage,
                        "category_2024": clean(row[4]),
                        "district_2025": clean(row[5]),
                        "assessment_unit_2025": clean(row[6]),
                        "extraction_stage_2025_pct": new_stage,
                        "category_2025": clean(row[8]),
                        "remark": clean(row[9]),
                        "state": state,
                        "source_pdf_page": page_index,
                        "source_annexure": "V(B)",
                    })

# Remove duplicate page numbers from audit while retaining order.
for item in audit["annexures"].values():
    item["pages"] = list(dict.fromkeys(item["pages"]))

outputs = [
    (
        "india_district_groundwater_resources_2025.csv",
        resources,
        list(resources[0].keys()) if resources else [],
        "II_district_resources",
    ),
    (
        "india_district_groundwater_categories_2025.csv",
        categories,
        list(categories[0].keys()) if categories else [],
        "III_B_district_unit_categories",
    ),
    (
        "india_district_category_resources_2025.csv",
        category_resources,
        list(category_resources[0].keys()) if category_resources else [],
        "III_D_district_category_resources",
    ),
    (
        "india_state_category_changes_2024_2025.csv",
        state_changes,
        list(state_changes[0].keys()) if state_changes else [],
        "V_A_state_changes",
    ),
    (
        "india_assessment_unit_changes_2024_2025.csv",
        unit_changes,
        list(unit_changes[0].keys()) if unit_changes else [],
        "V_B_assessment_unit_changes",
    ),
]

for filename, rows, fields, audit_key in outputs:
    if not rows:
        audit["warnings"].append(f"No records extracted for {filename}")
        continue
    write_csv(filename, rows, fields)
    audit["annexures"][audit_key]["records"] = len(rows)

# Basic consistency checks
checks = {}

if resources:
    checks["annexure_ii_unique_states"] = len(set(r["state"] for r in resources))
    checks["annexure_ii_unique_state_districts"] = len(
        set((r["state"], r["district"]) for r in resources)
    )
    checks["annexure_ii_invalid_extraction_stage"] = sum(
        r["stage_groundwater_extraction_pct"] is not None
        and not 0 <= r["stage_groundwater_extraction_pct"] <= 500
        for r in resources
    )

if categories:
    checks["annexure_iii_b_unique_state_districts"] = len(
        set((r["state"], r["district"]) for r in categories)
    )
    checks["annexure_iii_b_category_count_mismatches"] = sum(
        r["safe_units"] + r["semi_critical_units"] + r["critical_units"]
        + r["over_exploited_units"] + r["saline_units"]
        != r["total_assessment_units"]
        for r in categories
    )

if category_resources:
    checks["annexure_iii_d_unique_state_districts"] = len(
        set((r["state"], r["district"]) for r in category_resources)
    )

    category_fields = [
        "safe_resource_mcm",
        "semi_critical_resource_mcm",
        "critical_resource_mcm",
        "over_exploited_resource_mcm",
    ]

    complete_rows = [
        r for r in category_resources
        if r["total_extractable_resource_mcm"] is not None
        and all(r[field] is not None for field in category_fields)
    ]

    checks["annexure_iii_d_rows_with_missing_category_values"] = (
        len(category_resources) - len(complete_rows)
    )
    checks["annexure_iii_d_resource_sum_mismatches_over_1mcm"] = sum(
        abs(
            sum(r[field] for field in category_fields)
            - r["total_extractable_resource_mcm"]
        ) > 1.0
        for r in complete_rows
    )

if state_changes:
    checks["annexure_v_a_state_rows"] = len(state_changes)
    checks["annexure_v_a_count_mismatches"] = sum(
        r["improved_units"] + r["deteriorated_units"]
        + r["unchanged_units"] + r["new_or_reorganized_units"]
        != r["total_assessment_units"]
        for r in state_changes
    )

if unit_changes:
    checks["annexure_v_b_change_types"] = {
        k: sum(r["change_type"] == k for r in unit_changes)
        for k in sorted(set(r["change_type"] for r in unit_changes))
    }

audit["checks"] = checks
audit_path = OUT / "india_groundwater_2025_extraction_audit.json"
audit_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")

print("\nEXTRACTION SUMMARY")
print("=" * 75)
for filename, rows, _, audit_key in outputs:
    print(f"{filename}: {len(rows):,} rows")

print("\nVALIDATION CHECKS")
print(json.dumps(checks, indent=2))

print("\nAUDIT")
print(f"Warnings: {len(audit['warnings'])}")
for warning in audit["warnings"][:20]:
    print("WARNING:", warning)

print(f"\nAudit file: {audit_path}")
print("\nExtracted source pages:")
for name, item in audit["annexures"].items():
    print(f"{name}: {item['pages'][:5]} ... ({len(item['pages'])} pages)")
