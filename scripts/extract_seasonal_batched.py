from pathlib import Path
import argparse
import csv
import gc
import json
import os
import shutil
import sys
import time
from datetime import datetime

import pdfplumber
from extract_national_groundwater import parse_page, DATA_FIELDS


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"

SOURCES = {
    "Pre-monsoon": {
        "file": "Pre-monsoon_WL_1994-2025.pdf",
        "output": "groundwater_levels_premonsoon_1994_2025.csv",
        "slug": "premonsoon",
        "season": "Pre-monsoon",
        "pages": 10270,
    },
    "August": {
        "file": "August_WL_1994-2025.pdf",
        "output": "groundwater_levels_august_1994_2025.csv",
        "slug": "august",
        "season": "August",
        "pages": 9351,
    },
}

BATCH_SIZE = 100
MAX_PAGES_PER_RUN = 10000


def batch_name(start, end):
    return f"batch_{start:05d}_{end:05d}"


def validate_batch(folder, source, start, end):
    records_path = folder / "records.csv"
    audit_path = folder / "audit.csv"
    manifest_path = folder / "complete.json"

    for path in (records_path, audit_path, manifest_path):
        if not path.exists():
            raise RuntimeError(f"Incomplete batch: {folder}")

    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    if manifest["source_pdf"] != source["file"]:
        raise RuntimeError(f"Wrong source PDF in {folder}")

    if manifest["start_page"] != start or manifest["end_page"] != end:
        raise RuntimeError(f"Wrong page range in {folder}")

    with audit_path.open("r", encoding="utf-8-sig", newline="") as f:
        audit_rows = list(csv.DictReader(f))

    expected_pages = list(range(start, end + 1))
    actual_pages = [int(row["page"]) for row in audit_rows]

    if actual_pages != expected_pages:
        raise RuntimeError(f"Audit page coverage failed: {folder}")

    audit_records = sum(
        int(row["records_extracted"]) for row in audit_rows
    )

    with records_path.open("r", encoding="utf-8-sig", newline="") as f:
        record_count = sum(1 for _ in csv.DictReader(f))

    if record_count != audit_records:
        raise RuntimeError(f"Record/audit mismatch: {folder}")

    if record_count != int(manifest["records"]):
        raise RuntimeError(f"Manifest record count mismatch: {folder}")

    return manifest


def process_batch(pdf, source, folder, start, end):
    name = batch_name(start, end)
    final_dir = folder / name
    temp_dir = folder / (name + ".tmp")

    if final_dir.exists():
        validate_batch(final_dir, source, start, end)
        print(f"Already complete: {start:,}-{end:,}")
        return 0

    if temp_dir.exists():
        shutil.rmtree(temp_dir)

    temp_dir.mkdir(parents=True)

    records_path = temp_dir / "records.csv"
    audit_path = temp_dir / "audit.csv"

    total_records = 0
    errors = 0
    started = time.time()

    audit_fields = [
        "source_pdf",
        "season",
        "page",
        "header_detected",
        "records_extracted",
        "status",
    ]

    with records_path.open("w", encoding="utf-8", newline="") as data_file, \
         audit_path.open("w", encoding="utf-8", newline="") as audit_file:

        writer = csv.DictWriter(
            data_file,
            fieldnames=DATA_FIELDS,
            extrasaction="ignore",
        )
        writer.writeheader()

        audit_writer = csv.DictWriter(
            audit_file,
            fieldnames=audit_fields,
        )
        audit_writer.writeheader()

        for page_number in range(start, end + 1):
            try:
                header, records, status = parse_page(
                    pdf.pages[page_number - start]
                )

                for record in records:
                    record["season"] = source["season"]
                    record["source_pdf"] = source["file"]
                    record["source_page"] = page_number
                    writer.writerow(record)

                count = len(records)

            except Exception as exc:
                header = False
                count = 0
                errors += 1
                status = (
                    f"page_error:{type(exc).__name__}:"
                    f"{str(exc)[:180]}"
                )

            audit_writer.writerow({
                "source_pdf": source["file"],
                "season": source["season"],
                "page": page_number,
                "header_detected": header,
                "records_extracted": count,
                "status": status,
            })

            total_records += count

        data_file.flush()
        os.fsync(data_file.fileno())

        audit_file.flush()
        os.fsync(audit_file.fileno())

    manifest = {
        "source_pdf": source["file"],
        "season": source["season"],
        "start_page": start,
        "end_page": end,
        "records": total_records,
        "errors": errors,
        "completed_at": datetime.now().isoformat(),
        "duration_seconds": round(time.time() - started, 2),
    }

    with (temp_dir / "complete.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.flush()
        os.fsync(f.fileno())

    temp_dir.replace(final_dir)
    validate_batch(final_dir, source, start, end)

    print(
        f"Completed {start:,}-{end:,} | "
        f"records={total_records:,} | errors={errors}"
    )
    sys.stdout.flush()

    return end - start + 1


def build_final(source, batch_root):
    final_path = OUT_DIR / source["output"]
    audit_final = OUT_DIR / (
        f"groundwater_extraction_{source['slug']}_page_audit.csv"
    )

    if final_path.exists():
        raise FileExistsError(f"Refusing to overwrite {final_path}")

    staging = OUT_DIR / (source["output"] + ".staging")
    audit_staging = OUT_DIR / (audit_final.name + ".staging")

    staging.unlink(missing_ok=True)
    audit_staging.unlink(missing_ok=True)

    total_records = 0
    total_errors = 0
    audited_pages = []

    with staging.open("w", encoding="utf-8-sig", newline="") as output, \
         audit_staging.open("w", encoding="utf-8-sig", newline="") as audit_out:

        writer = csv.DictWriter(
            output,
            fieldnames=DATA_FIELDS,
            extrasaction="ignore",
        )
        writer.writeheader()

        audit_fields = [
            "source_pdf",
            "season",
            "page",
            "header_detected",
            "records_extracted",
            "status",
        ]

        audit_writer = csv.DictWriter(
            audit_out,
            fieldnames=audit_fields,
        )
        audit_writer.writeheader()

        for start in range(1, source["pages"] + 1, BATCH_SIZE):
            end = min(start + BATCH_SIZE - 1, source["pages"])
            folder = batch_root / batch_name(start, end)

            manifest = validate_batch(folder, source, start, end)
            total_errors += int(manifest["errors"])

            with (folder / "records.csv").open(
                "r", encoding="utf-8-sig", newline=""
            ) as batch_file:
                for row in csv.DictReader(batch_file):
                    writer.writerow(row)
                    total_records += 1

            with (folder / "audit.csv").open(
                "r", encoding="utf-8-sig", newline=""
            ) as batch_file:
                for row in csv.DictReader(batch_file):
                    audit_writer.writerow(row)
                    audited_pages.append(int(row["page"]))

        output.flush()
        os.fsync(output.fileno())

        audit_out.flush()
        os.fsync(audit_out.fileno())

    if audited_pages != list(range(1, source["pages"] + 1)):
        staging.unlink(missing_ok=True)
        audit_staging.unlink(missing_ok=True)
        raise RuntimeError("Final audit page coverage is incomplete.")

    # Publish audit first; publish final CSV last.
    os.replace(audit_staging, audit_final)
    os.replace(staging, final_path)

    print("\n========== SEASONAL CSV PUBLISHED ==========")
    print(f"Season: {source['season']}")
    print(f"File: {final_path}")
    print(f"Total records: {total_records:,}")
    print(f"Pages audited: {len(audited_pages):,}")
    print(f"Page errors: {total_errors}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--season",
        choices=list(SOURCES.keys()),
        default="Pre-monsoon",
    )
    args = parser.parse_args()

    source = SOURCES[args.season]

    pdf_path = RAW_DIR / source["file"]
    final_path = OUT_DIR / source["output"]

    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    if final_path.exists():
        raise FileExistsError(
            f"Final CSV already exists: {final_path}"
        )

    batch_root = OUT_DIR / (
        source["slug"] + "_recovery_batches"
    )
    batch_root.mkdir(parents=True, exist_ok=True)

    print("========== SEASONAL EXTRACTION ==========")
    print(f"Season: {source['season']}")
    print(f"PDF: {source['file']}")
    print(f"Total PDF pages: {source['pages']:,}")
    print(f"Batch size: {BATCH_SIZE}")
    print(f"Maximum pages this run: {MAX_PAGES_PER_RUN:,}")
    print()

    started = time.time()
    processed_this_run = 0

    for start in range(1, source["pages"] + 1, BATCH_SIZE):
        end = min(start + BATCH_SIZE - 1, source["pages"])
        folder = batch_root / batch_name(start, end)

        if folder.exists():
            validate_batch(folder, source, start, end)
            continue

        batch_count = end - start + 1

        if processed_this_run + batch_count > MAX_PAGES_PER_RUN:
            break

        print(f"Opening pages {start:,}-{end:,} only...")
        sys.stdout.flush()

        # Only selected pages are instantiated and cached.
        with pdfplumber.open(
            pdf_path,
            pages=range(start, end + 1),
        ) as batch_pdf:

            if len(batch_pdf.pages) != batch_count:
                raise RuntimeError(
                    f"Selected-page count mismatch for {start}-{end}: "
                    f"expected {batch_count}, found {len(batch_pdf.pages)}"
                )

            processed = process_batch(
                batch_pdf, source, batch_root, start, end
            )

        # The PDF and its page objects are now closed and released.
        del batch_pdf
        gc.collect()

        processed_this_run += processed

        elapsed = time.time() - started
        print(
            f"Run progress: {processed_this_run:,}/"
            f"{MAX_PAGES_PER_RUN:,} pages | "
            f"elapsed={elapsed:.1f}s"
        )
        sys.stdout.flush()

        if processed_this_run >= MAX_PAGES_PER_RUN:
            break

    print("\\n========== EXECUTION SUMMARY ==========")
    print(f"New pages processed: {processed_this_run:,}")
    print(f"Execution limit: {MAX_PAGES_PER_RUN:,}")
    print(f"Elapsed: {time.time() - started:.1f}s")

    all_complete = True

    for start in range(1, source["pages"] + 1, BATCH_SIZE):
        end = min(start + BATCH_SIZE - 1, source["pages"])
        folder = batch_root / batch_name(start, end)

        if not folder.exists():
            all_complete = False
            break

        validate_batch(folder, source, start, end)

    if all_complete:
        build_final(source, batch_root)
    else:
        completed = 0

        for start in range(1, source["pages"] + 1, BATCH_SIZE):
            end = min(start + BATCH_SIZE - 1, source["pages"])
            folder = batch_root / batch_name(start, end)

            if folder.exists():
                completed += end - start + 1

        print(
            f"\\nPAUSED SAFELY: {completed:,}/"
            f"{source['pages']:,} pages completed."
        )
        print("Run the same command again to resume.")


if __name__ == "__main__":
    main()
