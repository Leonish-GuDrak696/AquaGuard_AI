import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from src.data_engine import load_national
from src.intelligence import build_groundwater_intelligence

national = load_national()
result = build_groundwater_intelligence(national)

districts = result["districts"]
states = result["states"]
validation = result["validation"]

print("=" * 72)
print("GROUNDWATER INTELLIGENCE ENGINE — VALIDATION")
print("=" * 72)

print("Assessment year:", result["assessment_year"])
print("District records:", len(districts))
print("State records:", len(states))
print("Assessment-unit change records:",
      result["assessment_unit_changes"]["total_records"])

print("\nEXTRACTION STAGE VALIDATION")
for status, count in validation["extraction_stage_checks"].items():
    print(f"  {status}: {count}")

print("\nMISSING RESOURCE COVERAGE")
for field, details in districts[0]["resources"].items():
    pass

stats = validation["source_stats"]
print("  Districts:", stats.get("joined_districts"))
print("  Missing total recharge:", stats.get(
    "districts_with_missing_total_recharge"))
print("  Missing category resource:", stats.get(
    "districts_with_missing_total_category_resource"))

print("\nCHANGE TYPES")
for change, count in result["assessment_unit_changes"][
    "change_type_counts"
].items():
    print(f"  {change}: {count}")

print("\nSAMPLE DISTRICT")
sample = next(
    (r for r in districts
     if r["state"] == "Andhra Pradesh"
     and r["district"] == "Alluri Sitharama Raju"),
    districts[0]
)
print("  Location:", sample["state"], "/", sample["district"])
print("  Recharge (ham):",
      sample["resources"]["total_annual_recharge_ham"])
print("  Extractable (ham):",
      sample["resources"]["annual_extractable_resource_ham"])
print("  Extraction (ham):",
      sample["resources"]["total_annual_extraction_ham"])
print("  Published stage (%):", sample["published_extraction_stage_pct"])
print("  Calculated stage (%):", sample["calculated_extraction_stage_pct"])
print("  Category signal:", sample["category_profile"]["status"])
print("  Source:", sample["source"])

print("\nSAMPLE STATE")
state = next(
    (r for r in states if r["state"] == "Andhra Pradesh"),
    states[0]
)
print("  State:", state["state"])
print("  Districts:", state["district_count"])
print("  Weighted extraction stage (%):",
      state["calculated_extraction_stage_pct"])
print("  Category changes:", state["state_category_changes"])

assert len(districts) == 709, "Unexpected district count"
assert len(states) == 36, "Unexpected state count"
assert result["assessment_unit_changes"]["total_records"] == 319
assert result["assessment_unit_changes"]["state_attribution_available"] is False
assert all(row["state"] for row in districts)
assert all(row["district"] for row in districts)

print("\nRESULT: CORE ASSERTIONS PASSED")
