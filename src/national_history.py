import csv
import math
from collections import defaultdict
from datetime import datetime
from src.location_reference import resolve_location
from pathlib import Path

SCHEMA_VERSION = "1.0"

SEASON_FILES = {
    "January": "groundwater_levels_january_1994_2025.csv",
    "August": "groundwater_levels_august_1994_2025.csv",
    "Pre-monsoon": "groundwater_levels_premonsoon_1994_2025.csv",
}

def _resolve_state(source_label):
    """Resolve state/UT labels through the shared location reference."""
    label = (source_label or "").strip()

    if not label:
        return {
            "canonical_name": "",
            "status": "unmatched",
            "location_id": None,
            "alias_matched": False,
        }

    result = resolve_location("state", label)
    matched = result.get("matched")

    if matched:
        return {
            "canonical_name": matched.get("canonical_name") or label,
            "status": result.get("status", "unmatched"),
            "location_id": matched.get("location_id"),
            "alias_matched": bool(result.get("alias_matched")),
        }

    return {
        "canonical_name": label,
        "status": result.get("status", "unmatched"),
        "location_id": None,
        "alias_matched": False,
    }

def _number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _date(value):
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d")
    except (AttributeError, TypeError, ValueError):
        return None


def load_national_historical(season, data_dir="data/processed"):
    """Load one national historical season without retaining raw CSV rows."""

    if season not in SEASON_FILES:
        raise ValueError(
            f"Unknown season {season!r}. Choose from {list(SEASON_FILES)}"
        )

    path = Path(data_dir) / SEASON_FILES[season]
    if not path.exists():
        raise FileNotFoundError(path)

    records = []
    state_coverage = defaultdict(lambda: {
        "rows": 0,
        "valid_observations": 0,
        "districts": set(),
        "years": set(),
        "source_labels": set(),
        "location_ids": set(),
        "resolution_statuses": set(),
        "alias_matches": 0,
    })

    invalid_dates = 0
    invalid_levels = 0
    invalid_coordinates = 0
    source_labels = set()

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)

        required = {
            "state", "district", "block", "village",
            "latitude", "longitude", "measurement_date",
            "water_level_mbgl", "season", "source_pdf", "source_page",
        }
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)}")

        for row in reader:
            source_state = (row.get("state") or "").strip()
            resolution = _resolve_state(source_state)
            state = resolution["canonical_name"]
            state_status = resolution["status"]
            source_labels.add(source_state)

            district = (row.get("district") or "").strip()
            block = (row.get("block") or "").strip()
            village = (row.get("village") or "").strip()

            date = _date(row.get("measurement_date"))
            level = _number(row.get("water_level_mbgl"))
            lat = _number(row.get("latitude"))
            lon = _number(row.get("longitude"))

            if date is None:
                invalid_dates += 1
            if level is None:
                invalid_levels += 1
            if (
                lat is None or lon is None
                or not (-90 <= lat <= 90)
                or not (-180 <= lon <= 180)
            ):
                invalid_coordinates += 1

            item = state_coverage[state]
            item["rows"] += 1
            item["source_labels"].add(source_state)
            item["resolution_statuses"].add(state_status)

            if resolution["location_id"]:
                item["location_ids"].add(resolution["location_id"])

            if resolution["alias_matched"]:
                item["alias_matches"] += 1

            if date is not None and level is not None:
                item["valid_observations"] += 1
                item["years"].add(date.year)

            if district:
                item["districts"].add(district)

            records.append({
                "state": state,
                "source_state_label": source_state,
                "state_resolution_status": state_status,
                "state_location_id": resolution["location_id"],
                "state_alias_matched": resolution["alias_matched"],
                "district": district,
                "block": block,
                "village": village,
                "latitude": lat,
                "longitude": lon,
                "date": date,
                "level_m": level,
                "season": season,
                "source_pdf": row.get("source_pdf"),
                "source_page": row.get("source_page"),
            })

    coverage = {}
    for state, item in sorted(state_coverage.items()):
        years = item["years"]
        coverage[state] = {
            "rows": item["rows"],
            "valid_observations": item["valid_observations"],
            "districts": len(item["districts"]),
            "year_min": min(years) if years else None,
            "year_max": max(years) if years else None,
            "source_labels": sorted(item["source_labels"]),
            "resolution_status": (
                "review_required"
                if "review_required" in item["resolution_statuses"]
                else (
                    "unmatched"
                    if "unmatched" in item["resolution_statuses"]
                    else "observed_unverified"
                )
            ),
            "location_ids": sorted(item["location_ids"]),
            "alias_match_rows": item["alias_matches"],
            "resolution_statuses": sorted(item["resolution_statuses"]),
        }

    valid = sum(
        1 for row in records
        if row["date"] is not None and row["level_m"] is not None
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "season": season,
        "source_file": path.name,
        "records": records,
        "coverage": coverage,
        "stats": {
            "rows": len(records),
            "valid_observations": valid,
            "invalid_dates": invalid_dates,
            "invalid_levels": invalid_levels,
            "invalid_coordinates": invalid_coordinates,
            "source_state_labels": len(source_labels),
            "resolved_state_groups": len(coverage),
            "review_required_state_groups": sum(
                1 for value in coverage.values()
                if value["resolution_status"] == "review_required"
            ),
        },
    }


def national_historical_catalog(data_dir="data/processed"):
    """Return file availability without loading the observation records."""
    base = Path(data_dir)
    return {
        season: {
            "file": filename,
            "exists": (base / filename).exists(),
            "size_mb": (
                round((base / filename).stat().st_size / (1024 * 1024), 2)
                if (base / filename).exists() else None
            ),
        }
        for season, filename in SEASON_FILES.items()
    }
