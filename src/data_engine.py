import csv
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

FILES = {
    "levels_rajasthan": "gwl_rajasthan_2021_2025.csv",
    "levels_up": "gwl_up_2021_2025.csv",
    "quality_rajasthan": "gwq_rajasthan_chemical_parameters_1961_2025.csv",
    "quality_up": "gwq_up_chemical_parameters_1961_2025.csv",
    "categories_2024": "india_groundwater_categorisation_2024.csv",
    "resources_2024": "india_groundwater_resources_2024.csv",
}

LEVEL_FIELD = "Groundwater Level Quarterly Manual (meter)"
DATE_FIELD = "Data Acquisition Time"

def read_csv(name):
    path = RAW / FILES[name]
    if not path.exists():
        raise FileNotFoundError(f"Missing dataset: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def read_processed_csv(filename):
    path = PROCESSED / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing processed dataset: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def number(value):
    if value is None:
        return None
    value = str(value).strip().replace(",", "")
    if value in ("", "-", "--", "NA", "N/A", "null", "None"):
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None

def parse_date(value):
    if not value:
        return None
    value = value.strip()
    for fmt in ("%d-%m-%Y %H:%M", "%d-%m-%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    return None

def normalise(value):
    return (value or "").strip().upper()



def _attach_location_references(records, include_village=False):
    """Attach compact reference IDs/statuses without changing raw names."""
    from src.location_reference import resolve_location
    from collections import Counter

    levels = ["state", "district", "block"]
    if include_village:
        levels.append("village")

    totals = {level: Counter() for level in levels}

    for record in records:
        state = record.get("state", "")
        district = record.get("district", "")
        block = record.get("block", "")

        ids = []
        statuses = []

        for level in levels:
            name = record.get(level, "")
            result = resolve_location(
                level, name,
                state=state if level != "state" else "",
                district=district if level in ("block", "village") else "",
                block=block if level == "village" else ""
            )

            matched = result.get("matched")
            ids.append(matched.get("location_id") if matched else None)
            statuses.append(result["status"])
            totals[level][result["status"]] += 1

        # Tuples keep per-record metadata compact.
        record["location_reference_ids"] = tuple(ids)
        record["location_resolution_status"] = tuple(statuses)

    return {
        level: dict(counts)
        for level, counts in totals.items()
    }


def load_levels(region):
    key = "levels_" + region.lower()
    rows = read_csv(key)
    records = []
    invalid_dates = 0
    invalid_levels = 0
    invalid_coordinates = 0

    for row in rows:
        date = parse_date(row.get(DATE_FIELD))
        level = number(row.get(LEVEL_FIELD))
        lat = number(row.get("Latitude"))
        lon = number(row.get("Longitude"))

        if date is None:
            invalid_dates += 1
        if level is None:
            invalid_levels += 1
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            invalid_coordinates += 1

        records.append({
            "state": row.get("State", ""),
            "district": normalise(row.get("District")),
            "station": (row.get("Station") or "").strip(),
            "date": date,
            "level_m": level,
            "latitude": lat,
            "longitude": lon,
            "block": row.get("Block", ""),
            "tehsil": row.get("Tehsil", ""),
            "agency": row.get("Agency", ""),
            "raw": row,
        })

    location_reference_stats = _attach_location_references(records, include_village=False)

    valid = [r for r in records if r["date"] and r["level_m"] is not None]
    station_counts = Counter(
        (r["district"], normalise(r["station"]))
        for r in valid
    )
    duplicate_keys = Counter(
        (r["district"], normalise(r["station"]), r["date"])
        for r in valid
    )
    duplicate_rows = sum(n - 1 for n in duplicate_keys.values() if n > 1)

    return {
        "records": records,
        "stats": {
            "rows": len(rows),
            "location_reference": location_reference_stats,
            "valid_observations": len(valid),
            "invalid_dates": invalid_dates,
            "missing_or_invalid_levels": invalid_levels,
            "invalid_coordinates": invalid_coordinates,
            "duplicate_observations": duplicate_rows,
            "districts": len({r["district"] for r in valid}),
            "stations": len(station_counts),
            "stations_with_8plus_observations": sum(n >= 8 for n in station_counts.values()),
            "date_min": min((r["date"] for r in valid), default=None),
            "date_max": max((r["date"] for r in valid), default=None),
        }
    }

def load_quality(region):
    key = "quality_" + region.lower()
    rows = read_csv(key)
    if not rows:
        return {"records": [], "parameters": [], "stats": {"rows": 0}}

    excluded = {
        "SlNo", "Station", "Agency", "State LGD Code", "State",
        "District LGD Code", "District", "Tehsil", "Block", "Village",
        "River", "Basin", "Tributary", "Subtributary",
        "SubSubtributary", "Local River", "Latitude", "Longitude",
        DATE_FIELD,
    }
    parameters = [k for k in rows[0].keys() if k not in excluded]

    records = []
    invalid_dates = 0
    parameter_values = defaultdict(list)

    for row in rows:
        date = parse_date(row.get(DATE_FIELD))
        if date is None:
            invalid_dates += 1

        measurements = {}
        for parameter in parameters:
            value = number(row.get(parameter))
            measurements[parameter] = value
            if value is not None:
                parameter_values[parameter].append(value)

        records.append({
            "state": row.get("State", ""),
            "district": normalise(row.get("District")),
            "station": (row.get("Station") or "").strip(),
            "date": date,
            "latitude": number(row.get("Latitude")),
            "longitude": number(row.get("Longitude")),
            "measurements": measurements,
            "raw": row,
        })

    parameter_stats = {}
    for parameter, values in parameter_values.items():
        parameter_stats[parameter] = {
            "count": len(values),
            "min": min(values),
            "max": max(values),
            "mean": sum(values) / len(values),
        }

    return {
        "records": records,
        "parameters": parameters,
        "stats": {
            "rows": len(rows),
            "invalid_dates": invalid_dates,
            "districts": len({r["district"] for r in records}),
            "stations": len({(r["district"], normalise(r["station"])) for r in records}),
            "parameter_stats": parameter_stats,
        }
    }

def load_january_2026_snapshot():
    rows = read_processed_csv("groundwater_levels_india_jan_2026.csv")
    records = []
    invalid_coordinates = 0
    invalid_dates = 0
    invalid_depths = 0
    quality_counts = Counter()

    for row in rows:
        latitude = number(row.get("latitude"))
        longitude = number(row.get("longitude"))
        depth = number(row.get("depth_to_water_m"))
        date = parse_date(row.get("observation_date"))

        if (
            latitude is None or longitude is None
            or not (-90 <= latitude <= 90 and -180 <= longitude <= 180)
        ):
            invalid_coordinates += 1
        if date is None:
            invalid_dates += 1
        if depth is None:
            invalid_depths += 1

        quality_status = (row.get("quality_status") or "unknown").strip()
        quality_counts[quality_status] += 1

        records.append({
            "state": (row.get("state") or "").strip(),
            "district": normalise(row.get("district")),
            "block": (row.get("block") or "").strip(),
            "village": (row.get("village") or "").strip(),
            "latitude": latitude,
            "longitude": longitude,
            "date": date,
            "level_m": depth,
            "source_file": row.get("source_file", ""),
            "source_period": row.get("source_period", ""),
            "source_page": row.get("source_page", ""),
            "quality_status": quality_status,
            "quality_flags": row.get("quality_flags", ""),
            "source_state_label": row.get("source_state_label", ""),
            "source_district_label": row.get("source_district_label", ""),
            "source_block_label": row.get("source_block_label", ""),
            "source_village_label": row.get("source_village_label", ""),
            "coordinate_recovery_note": row.get("coordinate_recovery_note", ""),
            "raw": row,
        })

    location_reference_stats = _attach_location_references(records, include_village=True)

    valid = [
        r for r in records
        if r["date"] is not None
        and r["level_m"] is not None
        and r["latitude"] is not None
        and r["longitude"] is not None
    ]

    return {
        "records": records,
        "stats": {
            "rows": len(rows),
            "location_reference": location_reference_stats,
            "valid_observations": len(valid),
            "invalid_coordinates": invalid_coordinates,
            "invalid_dates": invalid_dates,
            "invalid_depths": invalid_depths,
            "states": len({r["state"] for r in valid}),
            "districts": len({(r["state"], r["district"]) for r in valid}),
            "date_min": min((r["date"] for r in valid), default=None),
            "date_max": max((r["date"] for r in valid), default=None),
            "quality_status_counts": dict(quality_counts),
        },
    }




def load_india_2025_district_data():
    """
    Load the three 2025 district annexures and join them using the
    audited canonical geographic mapping. Original labels are retained.
    """
    reconciliation_rows = read_processed_csv(
        "india_2025_geographic_reconciliation.csv"
    )

    geographic_map = {}
    for row in reconciliation_rows:
        dataset = (row.get("dataset") or "").strip()
        source_key = (
            (row.get("source_state") or "").strip(),
            (row.get("source_district") or "").strip(),
        )
        canonical_key = (
            (row.get("canonical_state") or "").strip(),
            (row.get("canonical_district") or "").strip(),
        )
        if not all(source_key) or not all(canonical_key):
            raise ValueError(f"Incomplete geographic reconciliation row: {row}")
        geographic_map[(dataset, source_key)] = canonical_key

    # The reconciliation file contains alias corrections only.
    # Build the complete canonical reference from Annexure II.
    canonical_reference = {}

    for row in read_processed_csv("india_district_groundwater_resources_2025.csv"):
        source_state = (row.get("state") or "").strip()
        source_district = (row.get("district") or "").strip()
        source_key = (source_state, source_district)

        if not all(source_key):
            raise ValueError(f"Blank geographic key in Annexure II: {row}")

        audited_key = geographic_map.get(("II", source_key))
        canonical_key = audited_key or source_key
        normalized_key = (
            normalise(source_state),
            normalise(source_district),
        )

        if normalized_key in canonical_reference:
            raise ValueError(
                f"Duplicate normalized Annexure II geographic key: {source_key}"
            )

        canonical_reference[normalized_key] = canonical_key

        # Register the canonical spelling as an additional lookup key.
        # This handles cases such as Kupwarar -> Kupwara across annexures.
        canonical_normalized_key = (
            normalise(canonical_key[0]),
            normalise(canonical_key[1]),
        )

        existing = canonical_reference.get(canonical_normalized_key)
        if existing is not None and existing != canonical_key:
            raise ValueError(
                f"Conflicting canonical geographic key: {canonical_key}"
            )

        canonical_reference[canonical_normalized_key] = canonical_key

    def load_district_file(filename, dataset, integer_fields=(), numeric_fields=()):
        rows = read_processed_csv(filename)
        records = []

        for row in rows:
            source_state = (row.get("state") or "").strip()
            source_district = (row.get("district") or "").strip()
            map_key = (dataset, (source_state, source_district))

            if map_key in geographic_map:
                mapped_state, mapped_district = geographic_map[map_key]
                normalized_key = (
                    normalise(mapped_state),
                    normalise(mapped_district),
                )
            else:
                normalized_key = (
                    normalise(source_state),
                    normalise(source_district),
                )

            if normalized_key not in canonical_reference:
                raise ValueError(
                    f"No canonical district reference for {dataset}: "
                    f"{source_state} / {source_district}; "
                    f"mapped key={normalized_key}"
                )

            canonical_state, canonical_district = canonical_reference[
                normalized_key
            ]

            record = dict(row)
            record["state"] = canonical_state
            record["district"] = canonical_district
            record["source_state"] = source_state
            record["source_district"] = source_district

            for field in numeric_fields:
                record[field] = number(row.get(field))

            for field in integer_fields:
                value = number(row.get(field))
                record[field] = int(value) if value is not None and value.is_integer() else value

            records.append(record)

        keys = [(r["state"], r["district"]) for r in records]
        if len(keys) != len(set(keys)):
            raise ValueError(f"Canonical duplicate district records in {filename}")

        return records

    resources = load_district_file(
        "india_district_groundwater_resources_2025.csv",
        "II",
        numeric_fields=(
            "monsoon_rainfall_recharge_ham",
            "monsoon_other_sources_recharge_ham",
            "non_monsoon_rainfall_recharge_ham",
            "non_monsoon_other_sources_recharge_ham",
            "total_annual_recharge_ham",
            "total_natural_discharges_ham",
            "annual_extractable_resource_ham",
            "irrigation_extraction_ham",
            "industrial_extraction_ham",
            "domestic_extraction_ham",
            "total_annual_extraction_ham",
            "domestic_allocation_2035_ham",
            "net_groundwater_availability_future_ham",
            "stage_groundwater_extraction_pct",
        ),
    )

    categories = load_district_file(
        "india_district_groundwater_categories_2025.csv",
        "III_B",
        integer_fields=(
            "total_assessment_units",
            "safe_units",
            "semi_critical_units",
            "critical_units",
            "over_exploited_units",
            "saline_units",
        ),
        numeric_fields=(
            "safe_pct",
            "semi_critical_pct",
            "critical_pct",
            "over_exploited_pct",
            "saline_pct",
        ),
    )

    category_resources = load_district_file(
        "india_district_category_resources_2025.csv",
        "III_D",
        numeric_fields=(
            "total_extractable_resource_mcm",
            "safe_resource_mcm",
            "safe_resource_pct",
            "semi_critical_resource_mcm",
            "semi_critical_resource_pct",
            "critical_resource_mcm",
            "critical_resource_pct",
            "over_exploited_resource_mcm",
            "over_exploited_resource_pct",
        ),
    )

    resource_index = {(r["state"], r["district"]): r for r in resources}
    category_index = {(r["state"], r["district"]): r for r in categories}
    category_resource_index = {
        (r["state"], r["district"]): r for r in category_resources
    }

    expected_keys = set(resource_index)
    if set(category_index) != expected_keys:
        raise ValueError("2025 Annexure II and III(B) district keys do not match")
    if set(category_resource_index) != expected_keys:
        raise ValueError("2025 Annexure II and III(D) district keys do not match")

    joined = []
    for key in sorted(expected_keys):
        joined.append({
            "state": key[0],
            "district": key[1],
            "resources": resource_index[key],
            "categories": category_index[key],
            "category_resources": category_resource_index[key],
        })

    return {
        "resources": resources,
        "categories": categories,
        "category_resources": category_resources,
        "districts": joined,
        "stats": {
            "resource_rows": len(resources),
            "category_rows": len(categories),
            "category_resource_rows": len(category_resources),
            "joined_districts": len(joined),
            "states": len({r["state"] for r in joined}),
            "districts_with_missing_total_recharge": sum(
                r["total_annual_recharge_ham"] is None for r in resources
            ),
            "districts_with_missing_total_category_resource": sum(
                r["total_extractable_resource_mcm"] is None
                for r in category_resources
            ),
            "category_resource_missing_cells": {
                field: sum(r[field] is None for r in category_resources)
                for field in (
                    "safe_resource_mcm",
                    "semi_critical_resource_mcm",
                    "critical_resource_mcm",
                    "over_exploited_resource_mcm",
                )
            },
        },
    }


def load_india_2025_change_data():
    state_rows = read_processed_csv(
        "india_state_category_changes_2024_2025.csv"
    )
    state_changes = []

    state_numeric_fields = (
        "total_assessment_units",
        "improved_units",
        "deteriorated_units",
        "unchanged_units",
        "new_or_reorganized_units",
    )

    for row in state_rows:
        record = dict(row)
        record["state"] = (row.get("state") or "").strip()
        for field in state_numeric_fields:
            value = number(row.get(field))
            record[field] = int(value) if value is not None and value.is_integer() else value
        state_changes.append(record)

    if len({normalise(r["state"]) for r in state_changes}) != len(state_changes):
        raise ValueError("Duplicate state rows in 2025 Annexure V(A)")

    unit_rows = read_processed_csv(
        "india_assessment_unit_changes_2024_2025.csv"
    )
    unit_changes = []

    for row in unit_rows:
        record = dict(row)
        record["source_state_label"] = (row.get("state") or "").strip()

        # The source field contains a section heading, not a state name.
        # Do not infer or fabricate the missing state.
        record["state"] = None
        record["extraction_stage_2024_pct"] = number(
            row.get("extraction_stage_2024_pct")
        )
        record["extraction_stage_2025_pct"] = number(
            row.get("extraction_stage_2025_pct")
        )
        record["district_2024"] = (row.get("district_2024") or "").strip()
        record["district_2025"] = (row.get("district_2025") or "").strip()
        record["assessment_unit_2024"] = (
            row.get("assessment_unit_2024") or ""
        ).strip()
        record["assessment_unit_2025"] = (
            row.get("assessment_unit_2025") or ""
        ).strip()
        record["change_type"] = (row.get("change_type") or "").strip()
        unit_changes.append(record)

    return {
        "state_changes": state_changes,
        "assessment_unit_changes": unit_changes,
        "stats": {
            "state_rows": len(state_changes),
            "unique_states": len({normalise(r["state"]) for r in state_changes}),
            "assessment_unit_rows": len(unit_changes),
            "change_types": dict(Counter(
                r["change_type"] for r in unit_changes
            )),
            "unassigned_state_rows": sum(
                r["state"] is None for r in unit_changes
            ),
            "source_state_labels": dict(Counter(
                r["source_state_label"] for r in unit_changes
            )),
        },
    }


def load_national():
    categories = read_csv("categories_2024")
    resources = read_csv("resources_2024")
    january_2026 = load_january_2026_snapshot()
    india_2025_district = load_india_2025_district_data()
    india_2025_changes = load_india_2025_change_data()

    return {
        "categories_2024": categories,
        "resources_2024": resources,
        "groundwater_levels_jan_2026": january_2026,
        "india_2025_district": india_2025_district,
        "india_2025_changes": india_2025_changes,
    }

def load_all():
    return {
        "levels": {
            "Rajasthan": load_levels("rajasthan"),
            "Uttar Pradesh": load_levels("up"),
        },
        "quality": {
            "Rajasthan": load_quality("rajasthan"),
            "Uttar Pradesh": load_quality("up"),
        },
        "national": load_national(),
    }

def get_level_history(data, state, district=None, station=None):
    result = data["levels"][state]["records"]
    if district:
        result = [r for r in result if r["district"] == normalise(district)]
    if station:
        result = [r for r in result if normalise(r["station"]) == normalise(station)]
    return sorted(
        [r for r in result if r["date"] and r["level_m"] is not None],
        key=lambda r: r["date"]
    )

def get_quality_records(data, state, district=None, station=None):
    result = data["quality"][state]["records"]
    if district:
        result = [r for r in result if r["district"] == normalise(district)]
    if station:
        result = [r for r in result if normalise(r["station"]) == normalise(station)]
    return result

def get_january_2026_snapshot(data, state=None, district=None):
    records = data["national"]["groundwater_levels_jan_2026"]["records"]
    if state:
        records = [
            r for r in records
            if normalise(r["state"]) == normalise(state)
        ]
    if district:
        records = [
            r for r in records
            if r["district"] == normalise(district)
        ]
    return records


def get_resource_state(data, state):
    for row in data["national"]["resources_2024"]:
        if normalise(row.get("Name of State/UT")) == normalise(state):
            return row
    return None

def get_category_state(data, state):
    for row in data["national"]["categories_2024"]:
        if normalise(row.get("State/UT")) == normalise(state):
            return row
    return None

def health_report(data):
    report = {}
    for state, dataset in data["levels"].items():
        report[f"{state}_levels"] = dataset["stats"]
    for state, dataset in data["quality"].items():
        report[f"{state}_quality"] = {
            k: v for k, v in dataset["stats"].items()
            if k != "parameter_stats"
        }
        report[f"{state}_quality"]["parameter_count"] = len(dataset["parameters"])
    report["national_categories_2024"] = len(data["national"]["categories_2024"])
    report["national_resources_2024"] = len(data["national"]["resources_2024"])

    report["national_2025_district"] = (
        data["national"]["india_2025_district"]["stats"]
    )
    report["national_2025_changes"] = (
        data["national"]["india_2025_changes"]["stats"]
    )
    report["national_groundwater_levels_jan_2026"] = (
        data["national"]["groundwater_levels_jan_2026"]["stats"]
    )
    return report
