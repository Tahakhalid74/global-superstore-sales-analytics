import hashlib
import json
import logging
import os
import re

import functions_framework
from google.api_core.exceptions import Conflict, NotFound
from google.cloud import bigquery, storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("load_validated_sales")

# This function is intentionally restricted to the validated/ prefix and the
# test table. It never writes to orders_raw.
# Process validated CSV files and append records to BigQuery.
EXPECTED_BUCKET = os.environ["SOURCE_BUCKET"]
VALIDATED_PREFIX = os.getenv("VALIDATED_PREFIX", "validated/")
BQ_PROJECT = os.environ["BQ_PROJECT_ID"]
BQ_DATASET = os.getenv("BQ_DATASET", "superstore_analytics")
BQ_TABLE = os.getenv("BQ_TABLE", "orders_raw")
BQ_LOCATION = os.environ["BQ_LOCATION"]

storage_client = storage.Client()
bigquery_client = bigquery.Client(project=BQ_PROJECT)


def make_job_id(bucket_name: str, object_name: str, generation: str) -> str:
    """Create a stable BigQuery job ID for this exact object generation."""
    identity = f"gs://{bucket_name}/{object_name}#{generation}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:40]
    return f"load_validated_sales_{digest}"


def wait_for_existing_job(job_id: str):
    """Return the existing job result, allowing duplicate events to be harmless."""
    existing_job = bigquery_client.get_job(
        job_id,
        project=BQ_PROJECT,
        location=BQ_LOCATION,
    )
    existing_job.result()  # Wait for completion and surface any prior job error.
    logger.info(json.dumps({
        "event": "duplicate_load_skipped",
        "job_id": job_id,
        "job_state": existing_job.state,
        "destination": f"{BQ_PROJECT}.{BQ_DATASET}.{BQ_TABLE}",
    }))
    return existing_job


@functions_framework.cloud_event
def load_validated_sales(cloud_event):
    """Append one validated Cloud Storage CSV object to orders_raw."""
    event = cloud_event.data or {}
    bucket_name = event.get("bucket")
    object_name = event.get("name", "")
    generation = str(event.get("generation", ""))

    if not bucket_name or not object_name or not generation:
        logger.error("Event missing bucket, object name, or generation: %s", event)
        raise ValueError("Cloud Storage event is missing required object metadata.")

    # Ignore events from any other bucket or folder. This also prevents the
    # function from processing its own unrelated output or other uploads.
    if bucket_name != EXPECTED_BUCKET:
        logger.info("Ignoring event from unexpected bucket: %s", bucket_name)
        return
    if not object_name.startswith(VALIDATED_PREFIX) or object_name.endswith("/"):
        logger.info("Ignoring object outside validated prefix: %s", object_name)
        return
    if not object_name.lower().endswith(".csv"):
        logger.info("Ignoring non-CSV object in validated prefix: %s", object_name)
        return

    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(object_name, generation=int(generation))
    blob.reload()

    # The first function writes this metadata only after a file passes checks.
    metadata = blob.metadata or {}
    if metadata.get("validation_status") != "passed":
        logger.error(
            "Refusing to load object without validation_status=passed: gs://%s/%s",
            bucket_name,
            object_name,
        )
        raise ValueError("Object is in validated/ but is not marked as validation_status=passed.")

    source_uri = f"gs://{bucket_name}/{object_name}"
    destination = f"{BQ_PROJECT}.{BQ_DATASET}.{BQ_TABLE}"
    job_id = make_job_id(bucket_name, object_name, generation)

    # The destination table already exists with the expected schema. BigQuery
    # uses that schema; the CSV header is skipped. WRITE_APPEND preserves rows.
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        skip_leading_rows=1,
        autodetect=False,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        max_bad_records=0,
        allow_quoted_newlines=True,
        encoding="UTF-8",
    )

    logger.info(json.dumps({
        "event": "bigquery_load_started",
        "source": source_uri,
        "destination": destination,
        "job_id": job_id,
        "generation": generation,
        "write_disposition": "WRITE_APPEND",
    }))

    try:
        load_job = bigquery_client.load_table_from_uri(
            source_uri,
            destination,
            job_config=job_config,
            job_id=job_id,
            location=BQ_LOCATION,
        )
    except Conflict:
        # A retry for the same object generation reuses the original job ID.
        # If that job already exists, wait for it rather than appending twice.
        wait_for_existing_job(job_id)
        return

    try:
        load_job.result()  # Raises if BigQuery reports a load failure.
    except Exception:
        logger.exception(
            "BigQuery load failed for gs://%s/%s into %s (job %s)",
            bucket_name,
            object_name,
            destination,
            job_id,
        )
        raise

    loaded_rows = load_job.output_rows
    logger.info(json.dumps({
        "event": "bigquery_load_complete",
        "source": source_uri,
        "destination": destination,
        "job_id": job_id,
        "output_rows": loaded_rows,
        "write_disposition": "WRITE_APPEND",
        "status": "SUCCESS",
    }))

    logger.info(
        f"Data successfully loaded into {destination}. "
        f"Total rows appended: {loaded_rows}."
    ) 
