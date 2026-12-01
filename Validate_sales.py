import csv
import io
import json
import logging
import os
from datetime import datetime
from pathlib import PurePosixPath

import functions_framework
from google.cloud import storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("csv_validator")

# Only objects uploaded beneath this folder are processed.
INCOMING_PREFIX = os.getenv("INCOMING_PREFIX", "incoming/")
VALIDATED_PREFIX = os.getenv("VALIDATED_PREFIX", "validated/")
REJECTED_PREFIX = os.getenv("REJECTED_PREFIX", "rejected/")

REQUIRED_COLUMNS = {
    "Row ID",
    "Order ID",
    "Order Date",
    "Ship Date",
    "Ship Mode",
    "Customer ID",
    "Customer Name",
    "Segment",
    "City",
    "State",
    "Country",
    "Postal Code",
    "Market",
    "Region",
    "Product ID",
    "Category",
    "Sub-Category",
    "Product Name",
    "Sales",
    "Quantity",
    "Discount",
    "Profit",
    "Shipping Cost",
    "Order Priority"
}


storage_client = storage.Client()


def parse_date(value: str) -> bool:
    """Accept common Global Superstore date formats."""
    value = (value or "").strip()
    if not value:
        return False
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%m-%d-%Y"):
        try:
            datetime.strptime(value, fmt)
            return True
        except ValueError:
            pass
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def numeric(value: str) -> bool:
    try:
        float((value or "").strip().replace(",", ""))
        return True
    except (TypeError, ValueError):
        return False


def destination_name(prefix: str, source_name: str, generation: str) -> str:
    path = PurePosixPath(source_name)
    return f"{prefix}{path.stem}__gen{generation}{path.suffix or '.csv'}"


def copy_with_metadata(bucket, source_blob, destination_name, metadata):
    """Copy a source object to an output folder; leave the original untouched."""
    destination = bucket.blob(destination_name)
    destination.reload() if destination.exists() else None
    if destination.exists() and (destination.metadata or {}).get("source_generation") == str(source_blob.generation):
        logger.info("Already processed; skipping duplicate event: %s", source_blob.name)
        return False
    bucket.copy_blob(source_blob, bucket, destination_name)
    destination = bucket.get_blob(destination_name)
    destination.metadata = {
        **(destination.metadata or {}),
        **metadata,
        "source_object": source_blob.name,
        "source_generation": str(source_blob.generation),
    }
    destination.patch()
    return True


def inspect_csv(content: bytes):
    """Return validation summary. A file is valid only when headers and all rows pass."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {"valid": False, "reason": "File is not valid UTF-8 text.", "row_count": 0, "errors": []}

    reader = csv.DictReader(io.StringIO(text))
    headers = reader.fieldnames or []
    missing_columns = sorted(REQUIRED_COLUMNS - set(headers))
    if not headers:
        return {"valid": False, "reason": "CSV is empty or has no header row.", "row_count": 0, "errors": []}
    if missing_columns:
        return {
            "valid": False,
            "reason": "Required columns are missing: " + ", ".join(missing_columns),
            "row_count": 0,
            "errors": [],
        }

    row_count = 0
    errors = []
    for row_number, row in enumerate(reader, start=2):
        row_count += 1
        if None in row:
            errors.append({"row": row_number, "issue": "Row has more fields than the header."})
        if not (row.get("Order ID") or "").strip():
            errors.append({"row": row_number, "issue": "Missing Order ID."})
        if not parse_date(row.get("Order Date", "")):
            errors.append({"row": row_number, "issue": "Missing or invalid Order Date."})
        if not numeric(row.get("Sales", "")):
            errors.append({"row": row_number, "issue": "Missing or non-numeric Sales."})
        if not numeric(row.get("Profit", "")):
            errors.append({"row": row_number, "issue": "Missing or non-numeric Profit."})
        if len(errors) >= 100:
            errors.append({"row": None, "issue": "Further errors omitted after 100 findings."})
            break

    if row_count == 0:
        errors.append({"row": None, "issue": "CSV contains headers but no data rows."})

    return {
        "valid": len(errors) == 0,
        "reason": "Validation passed." if not errors else "One or more row-level checks failed.",
        "row_count": row_count,
        "columns": headers,
        "errors": errors,
    }


@functions_framework.cloud_event
def validate_sales_csv(cloud_event):
    """Triggered by a Cloud Storage object-finalized event."""
    event = cloud_event.data
    bucket_name = event.get("bucket")
    object_name = event.get("name", "")
    generation = str(event.get("generation", "unknown"))

    if not bucket_name or not object_name:
        logger.error("Event is missing bucket or object name: %s", event)
        return
    if not object_name.startswith(INCOMING_PREFIX):
        logger.info("Ignoring object outside incoming prefix: %s", object_name)
        return
    if object_name.endswith("/"):
        return
    if not object_name.lower().endswith(".csv"):
        logger.warning("Rejected non-CSV upload: gs://%s/%s", bucket_name, object_name)
        return

    bucket = storage_client.bucket(bucket_name)
    source = bucket.get_blob(object_name, generation=int(generation) if generation.isdigit() else None)
    if source is None:
        logger.error("Source object not found: gs://%s/%s", bucket_name, object_name)
        return

    logger.info("Validating gs://%s/%s generation=%s", bucket_name, object_name, generation)
    result = inspect_csv(source.download_as_bytes())
    output_prefix = VALIDATED_PREFIX if result["valid"] else REJECTED_PREFIX
    output_name = destination_name(output_prefix, object_name[len(INCOMING_PREFIX):], generation)
    metadata = {
        "validation_status": "passed" if result["valid"] else "failed",
        "row_count": str(result["row_count"]),
    }
    copied = copy_with_metadata(bucket, source, output_name, metadata)

    # Store a compact validation report alongside rejected files (no warehouse writes).
    if not result["valid"]:
        report_name = output_name + ".validation.json"
        report_blob = bucket.blob(report_name)
        if not report_blob.exists():
            report_blob.upload_from_string(json.dumps(result, indent=2), content_type="application/json")

    logger.info(json.dumps({
        "event": "csv_validation_complete",
        "bucket": bucket_name,
        "source": object_name,
        "output": output_name,
        "valid": result["valid"],
        "rows": result["row_count"],
        "error_count": len(result["errors"]),
        "copied": copied,
    }))
