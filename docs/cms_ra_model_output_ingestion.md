# CMS Part C RA Model Output Ingestion

This ingestion path supports the inbound CMS Part C Risk Adjustment Model Output data file received from Reveleer via SFTP.

## Architecture

- CoreAPI owns the database schema in `cms_ra_model_output_files` and `cms_ra_model_output_details`.
- data-pipelines owns the SFTP download, fixed-width parsing, validation, normalization, and direct DB inserts.
- Only PY2025+ active detail record types are supported:
  - `B`
  - `J`
  - `K`
  - `L`
  - `M`

## Code Locations

- Parser layouts: `app/parsers/cms_ra_model_output_layouts.py`
- Parser/validation: `app/parsers/cms_ra_model_output.py`
- SFTP ingestion/orchestration: `app/jobs/cms_ra_model_output_ingestion.py`

## Processing Flow

1. Read the file from the Reveleer `CMS_RA_MODEL_OUTPUT` SFTP directory.
2. Compute the raw file SHA256.
3. Archive the raw inbound file to S3 under `cms/ra-model-output/raw/{sha256}/{filename}`.
4. Skip the file when the same SHA256 is already marked `processed` and already has an S3 archive reference.
5. Insert a `cms_ra_model_output_files` row with `status='processing'`, including the S3 bucket/key reference.
6. Parse header, detail rows, and trailer.
7. Validate record length, required header/trailer presence, trailer count, and header/trailer contract consistency.
8. Bulk insert normalized detail rows into `cms_ra_model_output_details`.
9. Mark the file row `processed` or `failed`.

## SFTP Paths and Scheduling

- Current ingestion targets the CMS data file path:
  - `/VOYAGER_MA/Prod/File_Transfer/From_CMS/Part C Risk Adjustment Model Output Data File [HCCMODD]`
- The companion CMS report path is captured here for future use but is not ingested by this job:
  - `/VOYAGER_MA/Prod/File_Transfer/From_CMS/Part C Risk Adjustment Model Output Report [HCCMODR]`
- EventBridge scheduling is intentionally `prod`-only because the inbound file is delivered to the production Reveleer path.
- The production scheduler entry runs monthly on day 1 at `08:50 UTC`.
- The raw source file is archived to S3 so the database record can always point back to the original inbound artifact.

## Running Locally

Make sure `DATABASE_URL` points at the CoreAPI database and the Reveleer SFTP credentials are available through the existing secret configuration.

Example:

```bash
pytest tests/test_cms_ra_model_output_parser.py tests/test_cms_ra_model_output_ingestion.py
python -c "from app.jobs.cms_ra_model_output_ingestion import run_cms_ra_model_output_ingestion; print(run_cms_ra_model_output_ingestion())"
```

## Extending for Future CMS Changes

- Update `DETAIL_LAYOUTS` when a record type is retired or a new active type is introduced.
- Keep the top-level normalized shape stable and add new detail-specific flags to `parsed_payload_json`.
- For payment years where a record type becomes ambiguous for PACE/non-PACE classification, preserve the parsed row and note the ambiguity in `parsed_payload_json`.
