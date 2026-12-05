from collections import defaultdict
from statistics import mean, median
from datetime import datetime
from math import sqrt


def valid_records(dataset):
    return [
        r for r in dataset.get("records", [])
        if r.get("date") is not None
        and r.get("level_m") is not None
    ]
def _district_group_identity(record):
    """Return a stable district grouping key and traceable metadata."""
    from src.location_reference import resolve_location

    raw = str(record.get("district") or "").strip()
    ids = record.get("location_reference_ids") or ()
    statuses = record.get("location_resolution_status") or ()

    district_id = ids[1] if len(ids) > 1 else None
    status = statuses[1] if len(statuses) > 1 else None

    # Support older or externally constructed datasets without metadata.
    if len(ids) <= 1:
        result = resolve_location(
            "district",
            raw,
            state=record.get("state", "")
        )
        matched = result.get("matched")
        district_id = matched.get("location_id") if matched else None
        status = result.get("status")

    if district_id:
        result = resolve_location(
            "district",
            raw,
            state=record.get("state", "")
        )
        matched = result.get("matched") or {}

        canonical = (
            matched.get("canonical_name")
            if matched.get("location_id") == district_id
            else raw
        )

        return (
            ("reference", district_id),
            canonical or raw,
            district_id,
            status or "observed_unverified",
            raw
        )

    normalized = " ".join(
        raw.casefold().replace("&", "and").split()
    ) or "(not provided)"

    return (
        ("unresolved", normalized),
        raw or "Not provided",
        None,
        status or ("not_provided" if not raw else "unmatched"),
        raw
    )


def _district_output_metadata(records, district, district_id, status):
    source_names = sorted({
        str(r.get("district") or "").strip()
        for r in records
        if str(r.get("district") or "").strip()
    })

    statuses = {
        (r.get("location_resolution_status") or (None, status))[1]
        if len(r.get("location_resolution_status") or ()) > 1
        else status
        for r in records
    }

    return {
        "district": district,
        "district_id": district_id,
        "source_district_names": source_names,
        "source_district_count": len(source_names),
        "location_resolution_status": (
            next(iter(statuses)) if len(statuses) == 1 else "mixed"
        ),
    }

def district_level_summary(dataset):
    grouped = defaultdict(list)
    metadata = {}

    for record in valid_records(dataset):
        key, district, district_id, status, raw = _district_group_identity(record)
        grouped[key].append(record)
        metadata[key] = (district, district_id, status)

    summaries = []

    for key, records in grouped.items():
        district, district_id, status = metadata[key]

        latest_date = max(r["date"] for r in records)
        latest_records = [
            r for r in records if r["date"] == latest_date
        ]

        station_latest = {}
        for record in records:
            station = record["station"].strip().upper()
            if not station:
                continue
            if (
                station not in station_latest
                or record["date"] > station_latest[station]["date"]
            ):
                station_latest[station] = record

        latest_values = [r["level_m"] for r in latest_records]

        summary = _district_output_metadata(
            records, district, district_id, status
        )
        summary.update({
            "observation_count": len(records),
            "station_count": len(station_latest),
            "latest_date": latest_date,
            "latest_mean_m": mean(latest_values),
            "latest_median_m": median(latest_values),
            "latest_station_count": len(latest_values),
            "latest_min_m": min(latest_values),
            "latest_max_m": max(latest_values),
            "latitude": mean(
                r["latitude"] for r in latest_records
                if r.get("latitude") is not None
            ) if any(r.get("latitude") is not None for r in latest_records) else None,
            "longitude": mean(
                r["longitude"] for r in latest_records
                if r.get("longitude") is not None
            ) if any(r.get("longitude") is not None for r in latest_records) else None,
        })
        summaries.append(summary)

    return sorted(summaries, key=lambda x: x["district"])


def station_trends(dataset, minimum_observations=6):
    grouped = defaultdict(list)
    metadata = {}

    for record in valid_records(dataset):
        district_key, district, district_id, status, raw = _district_group_identity(record)
        station = record["station"].strip().upper()

        if station:
            key = (district_key, station)
            grouped[key].append(record)
            metadata[key] = (district, district_id, status)

    trends = []

    for key, records in grouped.items():
        district, district_id, status = metadata[key]
        station = key[1]

        records.sort(key=lambda r: r["date"])

        by_date = defaultdict(list)
        for record in records:
            by_date[record["date"]].append(record["level_m"])

        observations = [
            (date, mean(values))
            for date, values in sorted(by_date.items())
        ]

        if len(observations) < minimum_observations:
            continue

        origin = observations[0][0]
        xs = [
            (date - origin).days / 365.25
            for date, _ in observations
        ]
        ys = [value for _, value in observations]

        x_mean = mean(xs)
        y_mean = mean(ys)

        denominator = sum((x - x_mean) ** 2 for x in xs)
        if denominator == 0:
            continue

        slope = sum(
            (x - x_mean) * (y - y_mean)
            for x, y in zip(xs, ys)
        ) / denominator

        predicted = [
            y_mean + slope * (x - x_mean)
            for x in xs
        ]

        ss_res = sum(
            (actual - estimate) ** 2
            for actual, estimate in zip(ys, predicted)
        )
        ss_tot = sum((y - y_mean) ** 2 for y in ys)

        r_squared = (
            1 - ss_res / ss_tot
            if ss_tot > 0 else None
        )

        trends.append({
            "district": district,
            "district_id": district_id,
            "location_resolution_status": status,
            "source_district_names": sorted({
                str(r.get("district") or "").strip()
                for r in records
                if str(r.get("district") or "").strip()
            }),
            "station": station,
            "observations": len(observations),
            "first_date": observations[0][0],
            "last_date": observations[-1][0],
            "first_level_m": ys[0],
            "last_level_m": ys[-1],
            "change_m": ys[-1] - ys[0],
            "slope_m_per_year": slope,
            "r_squared": r_squared,
            "trend": (
                "Declining water level"
                if slope > 0.05
                else "Rising water level"
                if slope < -0.05
                else "Relatively stable"
            ),
        })

    return sorted(
        trends,
        key=lambda x: abs(x["slope_m_per_year"]),
        reverse=True
    )


def district_trend_summary(trends):
    grouped = defaultdict(list)

    for trend in trends:
        district_id = trend.get("district_id")
        if district_id:
            key = ("reference", district_id)
        else:
            raw = str(trend.get("district") or "").strip()
            normalized = " ".join(
                raw.casefold().replace("&", "and").split()
            ) or "(not provided)"
            key = ("unresolved", normalized)

        grouped[key].append(trend)

    summaries = []

    for records in grouped.values():
        first = records[0]
        slopes = [r["slope_m_per_year"] for r in records]

        declining = sum(s > 0.05 for s in slopes)
        rising = sum(s < -0.05 for s in slopes)
        stable = len(slopes) - declining - rising

        source_names = sorted({
            name
            for record in records
            for name in record.get("source_district_names", [])
        })

        summaries.append({
            "district": first["district"],
            "district_id": first.get("district_id"),
            "location_resolution_status": first.get(
                "location_resolution_status", "unresolved"
            ),
            "source_district_names": source_names,
            "source_district_count": len(source_names),
            "stations_analysed": len(records),
            "declining_stations": declining,
            "rising_stations": rising,
            "stable_stations": stable,
            "median_change_m_per_year": median(slopes),
        })

    return sorted(summaries, key=lambda x: x["district"])


def quality_district_summary(
    dataset,
    minimum_year=2015,
    minimum_samples=1
):
    grouped = defaultdict(lambda: defaultdict(list))
    latest_dates = defaultdict(dict)

    for record in dataset.get("records", []):
        date = record.get("date")
        if date is None or date.year < minimum_year:
            continue

        district = record.get("district", "")
        if not district:
            continue

        for parameter, value in record.get("measurements", {}).items():
            if value is not None:
                grouped[district][parameter].append(value)

                previous = latest_dates[district].get(parameter)
                if previous is None or date > previous:
                    latest_dates[district][parameter] = date

    results = []

    for district, parameters in grouped.items():
        parameter_summary = {}

        for parameter, values in parameters.items():
            if len(values) < minimum_samples:
                continue

            parameter_summary[parameter] = {
                "sample_count": len(values),
                "mean": mean(values),
                "median": median(values),
                "min": min(values),
                "max": max(values),
                "latest_sample_date": latest_dates[district][parameter],
            }

        results.append({
            "district": district,
            "parameters": parameter_summary,
        })

    return sorted(results, key=lambda x: x["district"])


def state_overview(data, state):
    levels = data["levels"][state]
    quality = data["quality"][state]

    level_records = valid_records(levels)
    quality_records = quality.get("records", [])

    latest_level_date = max(
        (r["date"] for r in level_records),
        default=None
    )

    latest_quality_date = max(
        (
            r["date"] for r in quality_records
            if r.get("date") is not None
        ),
        default=None
    )

    district_keys = set()
    station_keys = set()

    for record in level_records:
        district_key, _, _, _, _ = _district_group_identity(record)
        district_keys.add(district_key)

        station = record["station"].strip().upper()
        if station:
            station_keys.add((district_key, station))

    return {
        "state": state,
        "level_observations": len(level_records),
        "level_stations": len(station_keys),
        "level_districts": len(district_keys),
        "latest_level_date": latest_level_date,
        "quality_records": len(quality_records),
        "quality_districts": len({
            r["district"] for r in quality_records
        }),
        "latest_quality_date": latest_quality_date,
    }


def build_state_analytics(data, state):
    level_dataset = data["levels"][state]
    quality_dataset = data["quality"][state]

    trends = station_trends(level_dataset)

    return {
        "overview": state_overview(data, state),
        "district_levels": district_level_summary(level_dataset),
        "station_trends": trends,
        "district_trends": district_trend_summary(trends),
        "district_quality": quality_district_summary(
            quality_dataset,
            minimum_year=2015
        ),
    }


def national_resource_overview(data):
    resources = data["national"].get("resources_2024", [])
    categories = data["national"].get("categories_2024", [])

    return {
        "resources_2024": resources,
        "categories_2024": categories,
        "state_count": len(resources),
        "category_state_count": len(categories),
    }
