import csv
import hashlib
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from src.national_history import (
    SEASON_FILES,
    load_national_historical,
)
from src.location_reference import resolve_location


MIN_TREND_YEARS = 6
MIN_TREND_SPAN = 5
SLOPE_TOLERANCE = 0.01

OUTPUT_DIR = Path("data/analytics")


def _identity(value):
    return " ".join(str(value or "").strip().casefold().split())


def _trend(year_values, entity_level):
    points = sorted(year_values.items())
    years = [year for year, _ in points]
    values = [value for _, value in points]

    if not points:
        return {
            "trend_status": "insufficient_data",
            "annual_points": 0,
            "year_min": None,
            "year_max": None,
            "slope_m_per_year": None,
            "robust_slope_m_per_year": None,
            "robust_direction": "insufficient_data",
            "annual_coverage_ratio": 0.0,
            "max_internal_gap_years": None,
            "slope_difference": None,
            "historical_quality_screen": "insufficient_history",
            "screen_reason": "no_annual_observations",
            "direction": "insufficient_data",
        }

    span = max(years) - min(years) + 1
    gaps = [
        years[i] - years[i - 1] - 1
        for i in range(1, len(years))
    ]
    max_gap = max(gaps, default=0)
    coverage = len(years) / span

    result = {
        "annual_points": len(points),
        "year_min": min(years),
        "year_max": max(years),
        "slope_m_per_year": None,
        "robust_slope_m_per_year": None,
        "robust_direction": "insufficient_data",
        "annual_coverage_ratio": round(coverage, 4),
        "max_internal_gap_years": max_gap,
        "slope_difference": None,
        "historical_quality_screen": "insufficient_history",
        "screen_reason": "",
        "direction": "insufficient_data",
        "trend_status": "insufficient_data",
    }

    thresholds = {
        "state": {
            "minimum_points": 8,
            "minimum_span": 10,
            "minimum_coverage": 0.50,
            "maximum_gap": 5,
        },
        "district": {
            "minimum_points": 8,
            "minimum_span": 10,
            "minimum_coverage": 0.50,
            "maximum_gap": 5,
        },
        "location": {
            "minimum_points": 10,
            "minimum_span": 10,
            "minimum_coverage": 0.60,
            "maximum_gap": 4,
        },
    }[entity_level]

    reasons = []
    if len(points) < thresholds["minimum_points"]:
        reasons.append("too_few_annual_points")
    if span < thresholds["minimum_span"]:
        reasons.append("short_observation_span")
    if coverage < thresholds["minimum_coverage"]:
        reasons.append("low_annual_coverage")
    if max_gap > thresholds["maximum_gap"]:
        reasons.append("large_internal_gap")

    if len(points) >= MIN_TREND_YEARS and (
        max(years) - min(years) >= MIN_TREND_SPAN
    ):
        mean_x = sum(years) / len(years)
        mean_y = sum(values) / len(values)

        denominator = sum((year - mean_x) ** 2 for year in years)

        if denominator:
            slope = sum(
                (year - mean_x) * (value - mean_y)
                for year, value in points
            ) / denominator

            if math.isfinite(slope):
                if slope > SLOPE_TOLERANCE:
                    direction = "water_table_deepening"
                elif slope < -SLOPE_TOLERANCE:
                    direction = "water_table_shallowing"
                else:
                    direction = "approximately_stable"

                pairwise_slopes = [
                    (values[j] - values[i]) / (years[j] - years[i])
                    for i in range(len(points))
                    for j in range(i + 1, len(points))
                ]

                robust_slope = median(pairwise_slopes)

                if robust_slope > SLOPE_TOLERANCE:
                    robust_direction = "water_table_deepening"
                elif robust_slope < -SLOPE_TOLERANCE:
                    robust_direction = "water_table_shallowing"
                else:
                    robust_direction = "approximately_stable"

                result.update({
                    "slope_m_per_year": round(slope, 5),
                    "robust_slope_m_per_year": round(robust_slope, 5),
                    "robust_direction": robust_direction,
                    "slope_difference": round(
                        abs(slope - robust_slope), 5
                    ),
                    "direction": direction,
                    "trend_status": "eligible",
                })

    result["historical_quality_screen"] = (
        "candidate_for_backtesting" if not reasons
        else "review_required"
    )
    result["screen_reason"] = (
        "passes_initial_screen" if not reasons
        else ";".join(reasons)
    )

    return result

def _district_identity(
    state,
    district,
    cache,
    state_location_id=None,
    state_resolution_status="",
):
    raw = (district or "").strip()
    state_raw = (state or "").strip()

    if not raw:
        return (
            ("missing", _identity(state_raw)),
            "",
            "missing",
            None,
            None,
        )

    cache_key = (
        _identity(state_raw),
        _identity(raw),
        state_location_id or "",
        state_resolution_status or "",
    )

    if cache_key not in cache:
        accepted_state_statuses = {
            "observed_unverified",
            "resolved",
            "official",
        }
        parent_state_accepted = (
            bool(state_location_id)
            and state_resolution_status in accepted_state_statuses
        )

        if not parent_state_accepted:
            # Preserve an independent dictionary hit as diagnostic evidence
            # only. It is not a validated state-district relationship.
            diagnostic = resolve_location(
                "district", raw, state=state_raw
            )
            diagnostic_match = diagnostic.get("matched") or {}

            cache[cache_key] = (
                ("unresolved_parent", _identity(state_raw), _identity(raw)),
                raw,
                "parent_state_review_required",
                None,
                diagnostic_match.get("location_id"),
            )
        else:
            # Use the resolved parent state, not an unverified source label.
            result = resolve_location(
                "district", raw, state=state_raw
            )
            matched = result.get("matched")

            if matched:
                cache[cache_key] = (
                    ("reference", matched.get("location_id")),
                    matched.get("canonical_name") or raw,
                    result.get("status", "unmatched"),
                    matched.get("location_id"),
                    None,
                )
            else:
                cache[cache_key] = (
                    ("unresolved", state_location_id, _identity(raw)),
                    raw,
                    result.get("status", "unmatched"),
                    None,
                    None,
                )

    return cache[cache_key]


def _write_csv(path, rows):
    if not rows:
        return 0

    fields = list(rows[0].keys())
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    return len(rows)


def build_national_historical_trends(
    season,
    data_dir="data/processed",
    output_dir=OUTPUT_DIR,
):
    """Build national state and district trends; local deep dives are separate."""

    if season not in SEASON_FILES:
        raise ValueError(f"Unsupported season: {season}")

    dataset = load_national_historical(season, data_dir=data_dir)

    state_year = defaultdict(list)
    district_year = defaultdict(list)
    state_meta = {}
    district_meta = {}
    district_cache = {}

    skipped_invalid = 0

    for row in dataset["records"]:
        date = row["date"]
        level = row["level_m"]

        if date is None or level is None:
            skipped_invalid += 1
            continue

        year = date.year

        state_id = (
            ("reference", row["state_location_id"])
            if row.get("state_location_id")
            else (
                "unresolved_state",
                _identity(row["source_state_label"]),
                row["state_resolution_status"],
            )
        )

        state_name = row["state"]
        state_key = state_id

        state_year[(state_key, year)].append(level)
        state_meta[state_key] = {
            "state": state_name,
            "state_location_id": row.get("state_location_id"),
            "state_resolution_status": row["state_resolution_status"],
        }

        (
            district_id,
            district_name,
            district_status,
            district_ref,
            district_candidate_ref,
        ) = _district_identity(
            state_name,
            row["district"],
            district_cache,
            state_location_id=row.get("state_location_id"),
            state_resolution_status=row.get("state_resolution_status"),
        )

        district_key = (state_key, district_id)
        district_year[(district_key, year)].append(level)

        district_meta[district_key] = {
            "state": state_name,
            "state_location_id": row.get("state_location_id"),
            "district": district_name,
            "district_location_id": district_ref,
            "district_reference_candidate_id": district_candidate_ref,
            "district_resolution_status": district_status,
            "state_resolution_status": row["state_resolution_status"],
        }

    def build_rows(annual_groups, metadata, key_name, entity_level):
        grouped = defaultdict(dict)
        observation_counts = defaultdict(int)

        for (entity_key, year), values in annual_groups.items():
            grouped[entity_key][year] = median(values)
            observation_counts[entity_key] += len(values)

        rows = []

        for entity_key, year_values in grouped.items():
            row = dict(metadata[entity_key])
            row.update(_trend(year_values, entity_level))
            row.update({
                "season": season,
                "annual_observation_medians": len(year_values),
                "total_observations": observation_counts[entity_key],
            })
            rows.append(row)

        rows.sort(
            key=lambda item: (
                item.get("state", ""),
                item.get(key_name, ""),
                item.get("year_min") or 0,
            )
        )
        return rows

    state_rows = build_rows(state_year, state_meta, "state", "state")
    district_rows = build_rows(
        district_year, district_meta, "district", "district"
    )

    base = Path(output_dir)
    base.mkdir(parents=True, exist_ok=True)

    files = {
        "state_trends": base / f"{season.lower().replace('-', '_')}_state_trends.csv",
        "district_trends": base / f"{season.lower().replace('-', '_')}_district_trends.csv",
    }

    written = {
        "state_trends": _write_csv(files["state_trends"], state_rows),
        "district_trends": _write_csv(files["district_trends"], district_rows),
    }

    def screen_counts(rows):
        return {
            "candidate_for_backtesting": sum(
                row.get("historical_quality_screen") == "candidate_for_backtesting"
                for row in rows
            ),
            "review_required": sum(
                row.get("historical_quality_screen") == "review_required"
                for row in rows
            ),
            "ols_eligible": sum(
                row.get("trend_status") == "eligible"
                for row in rows
            ),
        }

    return {
        "season": season,
        "source_file": dataset["source_file"],
        "source_rows": dataset["stats"]["rows"],
        "valid_observations": dataset["stats"]["valid_observations"],
        "state_count": len(state_rows),
        "district_count": len(district_rows),
        "location_proxy_count": 0,
        "eligible_location_trends": 0,
        "skipped_site_coordinates": 0,
        "eligible_state_trends": sum(
            row["trend_status"] == "eligible" for row in state_rows
        ),
        "eligible_district_trends": sum(
            row["trend_status"] == "eligible" for row in district_rows
        ),
        "state_quality_screen": screen_counts(state_rows),
        "district_quality_screen": screen_counts(district_rows),
        "district_reference_cache_entries": len(district_cache),
        "skipped_invalid_observations": skipped_invalid,
        "files": {key: str(value) for key, value in files.items()},
        "written_rows": written,
        "method": {
            "analysis_priority": "district_first",
            "annual_statistic": "median of available observations",
            "state_and_district_aggregation": "observation-based, not area-weighted",
            "default_geographic_detail": "state_and_district",
            "locality_deep_dives": "separate targeted workflow",
            "location_proxy_trends": "disabled in standard rebuild",
            "minimum_annual_points": MIN_TREND_YEARS,
            "minimum_year_span": MIN_TREND_SPAN,
            "district_quality_screen": {
                "minimum_annual_points": 8,
                "minimum_year_span": 10,
                "minimum_annual_coverage": 0.50,
                "maximum_internal_gap_years": 5,
                "status": "provisional engineering screen; not an official standard",
            },
            "slope_unit": "metres below ground level per year",
            "positive_slope": "water table deepening",
            "negative_slope": "water table shallowing",
            "slope_tolerance": SLOPE_TOLERANCE,
            "robust_comparison": "Theil-Sen median pairwise slope",
        },
    }
