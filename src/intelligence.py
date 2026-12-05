from collections import Counter, defaultdict


SCHEMA_VERSION = "1.0"

RESOURCE_FIELDS = (
    "total_annual_recharge_ham",
    "total_natural_discharges_ham",
    "annual_extractable_resource_ham",
    "irrigation_extraction_ham",
    "industrial_extraction_ham",
    "domestic_extraction_ham",
    "total_annual_extraction_ham",
    "domestic_allocation_2035_ham",
    "net_groundwater_availability_future_ham",
)

CATEGORY_FIELDS = (
    "safe_units",
    "semi_critical_units",
    "critical_units",
    "over_exploited_units",
    "saline_units",
)

CHANGE_FIELDS = (
    "improved_units",
    "deteriorated_units",
    "unchanged_units",
    "new_or_reorganized_units",
)


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _sum_with_coverage(records, field):
    values = [
        _number((row.get("resources") or {}).get(field))
        for row in records
    ]
    valid = [value for value in values if value is not None]

    return {
        "value": round(sum(valid), 4) if valid else None,
        "available_records": len(valid),
        "missing_records": len(records) - len(valid),
        "total_records": len(records),
        "complete": len(valid) == len(records),
    }


def _percentage(numerator, denominator):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return round((numerator / denominator) * 100, 2)


def _category_signal(categories):
    counts = {
        field: int(_number(categories.get(field)) or 0)
        for field in CATEGORY_FIELDS
    }

    total = int(_number(categories.get("total_assessment_units")) or 0)

    if total <= 0:
        return {
            "status": "unavailable",
            "total_assessment_units": total,
            "counts": counts,
            "percentages": {},
            "interpretation": "No assessment-unit denominator available.",
        }

    percentages = {
        field: round(count / total * 100, 2)
        for field, count in counts.items()
    }

    stressed = (
        counts["semi_critical_units"]
        + counts["critical_units"]
        + counts["over_exploited_units"]
    )

    if counts["over_exploited_units"] > 0:
        status = "over_exploited_units_present"
    elif counts["critical_units"] > 0:
        status = "critical_units_present"
    elif counts["semi_critical_units"] > 0:
        status = "semi_critical_units_present"
    elif counts["saline_units"] > 0:
        status = "saline_units_present"
    else:
        status = "all_reported_units_safe"

    return {
        "status": status,
        "total_assessment_units": total,
        "counts": counts,
        "percentages": percentages,
        "units_outside_safe_category": stressed,
        "interpretation": (
            "Official assessment-unit category distribution; "
            "saline units are reported separately."
        ),
    }


def district_intelligence(dataset):
    districts = dataset.get("districts", [])
    output = []

    for joined in districts:
        resources = joined.get("resources") or {}
        categories = joined.get("categories") or {}
        category_resources = joined.get("category_resources") or {}

        extractable = _number(resources.get("annual_extractable_resource_ham"))
        extraction = _number(resources.get("total_annual_extraction_ham"))
        published_stage = _number(
            resources.get("stage_groundwater_extraction_pct")
        )

        calculated_stage = _percentage(extraction, extractable)

        difference = (
            round(calculated_stage - published_stage, 2)
            if calculated_stage is not None and published_stage is not None
            else None
        )

        if difference is None:
            stage_check = "not_comparable"
        elif abs(difference) <= 0.5:
            stage_check = "consistent_within_0_5_percentage_points"
        else:
            stage_check = "review_difference"

        balance = (
            round(extractable - extraction, 4)
            if extractable is not None and extraction is not None
            else None
        )

        output.append({
            "state": joined.get("state"),
            "district": joined.get("district"),
            "assessment_year": 2025,
            "resources": {
                field: _number(resources.get(field))
                for field in RESOURCE_FIELDS
            },
            "resource_balance_ham": balance,
            "published_extraction_stage_pct": published_stage,
            "calculated_extraction_stage_pct": calculated_stage,
            "extraction_stage_difference_pp": difference,
            "extraction_stage_validation": stage_check,
            "category_profile": _category_signal(categories),
            "category_resources_mcm": {
                field: _number(category_resources.get(field))
                for field in (
                    "total_extractable_resource_mcm",
                    "safe_resource_mcm",
                    "semi_critical_resource_mcm",
                    "critical_resource_mcm",
                    "over_exploited_resource_mcm",
                )
            },
            "source": {
                "resource_annexure": resources.get("source_annexure"),
                "resource_page": resources.get("source_pdf_page"),
                "category_annexure": categories.get("source_annexure"),
                "category_page": categories.get("source_pdf_page"),
                "category_resource_annexure": category_resources.get(
                    "source_annexure"
                ),
                "category_resource_page": category_resources.get(
                    "source_pdf_page"
                ),
            },
        })

    return output


def _aggregate_group(state, records, state_change=None):
    resource_totals = {
        field: _sum_with_coverage(records, field)
        for field in RESOURCE_FIELDS
    }

    category_totals = {
        field: sum(
            int(_number((row.get("categories") or {}).get(field)) or 0)
            for row in records
        )
        for field in CATEGORY_FIELDS
    }

    assessment_units = sum(
        int(_number((row.get("categories") or {}).get(
            "total_assessment_units"
        )) or 0)
        for row in records
    )

    extractable = resource_totals["annual_extractable_resource_ham"]["value"]
    extraction = resource_totals["total_annual_extraction_ham"]["value"]

    weighted_stage = _percentage(extraction, extractable)

    category_percentages = {
        field: _percentage(value, assessment_units)
        for field, value in category_totals.items()
    }

    result = {
        "state": state,
        "district_count": len(records),
        "assessment_year": 2025,
        "resources": resource_totals,
        "calculated_extraction_stage_pct": weighted_stage,
        "category_profile": {
            "total_assessment_units": assessment_units,
            "counts": category_totals,
            "percentages": category_percentages,
        },
        "state_category_changes": state_change,
    }

    if state_change:
        result["state_category_changes"] = {
            field: state_change.get(field)
            for field in (
                "total_assessment_units",
                *CHANGE_FIELDS,
            )
        }
        result["state_category_changes"]["source_pdf_page"] = (
            state_change.get("source_pdf_page")
        )
    return result


def state_intelligence(dataset, change_data=None):
    grouped = defaultdict(list)

    for row in dataset.get("districts", []):
        grouped[row.get("state")].append(row)

    changes = {
        str(row.get("state", "")).strip().casefold(): row
        for row in (change_data or {}).get("state_changes", [])
    }

    output = []
    for state, records in sorted(grouped.items(), key=lambda item: str(item[0])):
        change = changes.get(str(state).strip().casefold())
        output.append(_aggregate_group(state, records, change))

    return output


def build_groundwater_intelligence(national_data):
    district_data = national_data.get("india_2025_district", {})
    change_data = national_data.get("india_2025_changes", {})

    districts = district_intelligence(district_data)
    states = state_intelligence(district_data, change_data)

    change_rows = change_data.get("assessment_unit_changes", [])
    change_counts = Counter(
        str(row.get("change_type") or "Unspecified").strip()
        for row in change_rows
    )

    stage_checks = Counter(
        row["extraction_stage_validation"] for row in districts
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "assessment_year": 2025,
        "units": {
            "resource": "hectare-metres (ham)",
            "category_resource": "million cubic metres (MCM)",
            "extraction_stage": "percent",
        },
        "districts": districts,
        "states": states,
        "assessment_unit_changes": {
            "total_records": len(change_rows),
            "change_type_counts": dict(change_counts),
            "state_attribution_available": False,
            "state_attribution_note": (
                "Source assessment-unit change rows do not contain "
                "reliable state attribution. No state has been inferred."
            ),
        },
        "validation": {
            "district_records": len(districts),
            "state_records": len(states),
            "extraction_stage_checks": dict(stage_checks),
            "source_stats": district_data.get("stats", {}),
            "change_stats": change_data.get("stats", {}),
        },
    }
