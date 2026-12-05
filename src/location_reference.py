
import csv
import re
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_FILE = ROOT / "data" / "reference" / "location_reference.csv"
ALIASES_FILE = ROOT / "data" / "reference" / "location_aliases.csv"
REVIEW_FILE = ROOT / "data" / "reference" / "location_review_queue.csv"


def normalize_name(value):
    value = str(value or "").strip().lower()
    value = value.replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parent_context(level, state="", district="", block=""):
    if level == "district":
        return (normalize_name(state),)
    if level == "block":
        return (normalize_name(state), normalize_name(district))
    if level == "village":
        return (
            normalize_name(state),
            normalize_name(district),
            normalize_name(block),
        )
    return ()


def _entry_priority(row):
    # Prefer actual dataset observations, then more frequently observed entries.
    observation_type = row.get("observation_type", "").strip().lower()
    priority = 0 if observation_type == "dataset_value" else 1
    try:
        frequency = -int(row.get("occurrence_count") or 0)
    except ValueError:
        frequency = 0
    return (priority, frequency, row.get("location_id", ""))


class LocationReference:
    def __init__(self):
        self.entries = read_csv(REFERENCE_FILE)
        self.aliases = read_csv(ALIASES_FILE)
        self.review_items = read_csv(REVIEW_FILE)

        self.exact_index = {}
        self.scoped_entries = {}
        self.alias_index = {}
        self.review_index = {}
        self.cache = {}
        self.duplicate_groups_collapsed = 0

        grouped = {}

        for row in self.entries:
            level = row.get("level", "").strip().lower()
            key = normalize_name(row.get("match_key") or row.get("canonical_name"))
            parents = parent_context(
                level, row.get("state", ""),
                row.get("district", ""), row.get("block", "")
            )

            if not key:
                continue

            row["_key"] = key
            row["_parents"] = parents
            grouped.setdefault((level, parents, key), []).append(row)

        for index_key, rows in grouped.items():
            rows.sort(key=_entry_priority)
            selected = rows[0]

            if len(rows) > 1:
                self.duplicate_groups_collapsed += 1

            # One deterministic reference per normalized name and hierarchy.
            self.exact_index[index_key] = selected
            self.scoped_entries.setdefault(
                (index_key[0], index_key[1]), []
            ).append(selected)

        for row in self.aliases:
            if row.get("status", "").strip().lower() != "approved":
                continue
            key = (
                row.get("level", "").strip().lower(),
                normalize_name(row.get("raw_name"))
            )
            self.alias_index.setdefault(key, []).append(row)

        for row in self.review_items:
            key = (
                row.get("level", "").strip().lower(),
                normalize_name(row.get("raw_name"))
            )
            self.review_index.setdefault(key, []).append(row)

    @staticmethod
    def public_entry(row):
        if row is None:
            return None
        return {k: v for k, v in row.items() if not k.startswith("_")}

    def result(self, status, raw_name, **extra):
        return {
            "status": status,
            "raw_name": raw_name,
            "matched": None,
            "alias_matched": False,
            "suggestions": [],
            **extra,
        }

    def resolve(self, level, name, state="", district="", block="", limit=5):
        level = str(level or "").strip().lower()
        raw_name = str(name or "").strip()
        key = normalize_name(raw_name)

        if not key or key in {"na", "n a", "not available", "null", "none"}:
            return self.result("not_provided", raw_name)

        parents = parent_context(level, state, district, block)
        cache_key = (level, parents, key, limit)

        if cache_key in self.cache:
            return self.cache[cache_key]

        review_key = (level, key)
        if review_key in self.review_index:
            item = self.review_index[review_key][0]
            answer = self.result(
                "review_required", raw_name,
                reason=item.get("reason", "Manual review required.")
            )
            self.cache[cache_key] = answer
            return answer

        row = self.exact_index.get((level, parents, key))
        if row is not None:
            answer = self.result(
                row.get("reference_status", "observed_unverified"),
                raw_name, matched=self.public_entry(row)
            )
            self.cache[cache_key] = answer
            return answer

        aliases = self.alias_index.get((level, key), [])
        if aliases:
            targets = []
            for alias in aliases:
                target_key = normalize_name(alias.get("canonical_name"))
                target = self.exact_index.get((level, parents, target_key))
                if target is not None:
                    targets.append(target)

            unique_targets = {
                row.get("location_id"): row for row in targets
            }

            if len(unique_targets) == 1:
                target = next(iter(unique_targets.values()))
                answer = self.result(
                    target.get("reference_status", "observed_unverified"),
                    raw_name, matched=self.public_entry(target),
                    alias_matched=True
                )
                self.cache[cache_key] = answer
                return answer

            answer = self.result(
                "review_required", raw_name,
                reason="Approved alias target could not be uniquely resolved."
            )
            self.cache[cache_key] = answer
            return answer

        scored = []
        for candidate in self.scoped_entries.get((level, parents), []):
            score = SequenceMatcher(None, key, candidate["_key"]).ratio()
            if score >= 0.72:
                scored.append((score, candidate))

        scored.sort(key=lambda item: item[0], reverse=True)
        suggestions = [
            {
                **self.public_entry(candidate),
                "match_score": round(score, 3)
            }
            for score, candidate in scored[:limit]
        ]

        answer = self.result(
            "unmatched", raw_name,
            suggestions=suggestions,
            reason="No exact match. Suggestions require human review."
        )
        self.cache[cache_key] = answer
        return answer


_default_reference = None


def resolve_location(level, name, state="", district="", block="", limit=5):
    global _default_reference
    if _default_reference is None:
        _default_reference = LocationReference()
    return _default_reference.resolve(
        level, name, state=state, district=district,
        block=block, limit=limit
    )
