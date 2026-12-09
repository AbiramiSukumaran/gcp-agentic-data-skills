# Troubleshooting: Google ADK, MCP Toolbox & Cloud Run

## 1. Predefined SQL Tools Missing After Starting MCP Toolbox
* **Symptom:** Agent reports a `postgres-sql` or `bigquery-sql` tool is unavailable even though it is declared in `tools.yaml`.
* **Cause:** Sources with `readOnly: true` (or BigQuery `writeMode: blocked`) suppress SQL tools whose `annotations.readOnlyHint` defaults to `false`.
* **Fix:** Add `annotations: { readOnlyHint: true }` to every read-only `postgres-sql` and `bigquery-sql` tool, and verify with `python3 scripts/validate_tools_yaml.py --config tools.yaml`.

## 2. `RuntimeError: Event loop is closed` in Streamlit / Sync Web Apps
* **Symptom:** First chat turn succeeds, second turn crashes with `Event loop is closed`.
* **Cause:** `ToolboxToolset` binds internal async HTTP connections to the event loop created during the first `asyncio.run()` call.
* **Fix:** Maintain a single cached daemon thread running `asyncio.new_event_loop().run_forever()` and invoke `Runner.run_async()` using `asyncio.run_coroutine_threadsafe(...)`.

## 3. AlloyDB Go Connector Fails to Dial from MCP Toolbox
* **Symptom:** `failed to dial alloydb` or `403` when starting `toolbox` with `type: alloydb-postgres`.
* **Fix:**
  1. Ensure ADC is configured (`gcloud auth application-default login` locally, or dedicated runtime SA on Cloud Run).
  2. Grant `roles/alloydb.client` and `roles/serviceusage.serviceUsageConsumer` (`--condition=None`).
  3. Match `ipType: public` (requires inbound public IP enabled on the AlloyDB instance) or `ipType: private` (requires VPC egress from Cloud Run).

## 4. Gemini Enterprise Agent Platform `404 NOT_FOUND` or Auth Error in ADK
* **Symptom:** `404 NOT_FOUND` for `gemini-3.8-flash` in a regional path (`locations/us-central1/...`), missing API key, or `403 Permission Denied`.
* **Fix:** Set `GOOGLE_CLOUD_LOCATION="global"` for Gemini 3.x models (while keeping `REGION` regional for AlloyDB/Cloud Run), enable `aiplatform.googleapis.com`, grant `roles/aiplatform.user`, and set `GOOGLE_GENAI_USE_VERTEXAI=TRUE` and `GOOGLE_CLOUD_PROJECT=<PROJECT_ID>`.

## 5. `streamlit: command not found` (Cloud Shell) or `use_container_width` Warning
* **Symptom:** Local launch scripts fail with `streamlit: command not found` after `pip install`, or Streamlit 1.50+ logs `Please replace use_container_width with width`.
* **Fix:** Launch via `python3 -m streamlit run ...` instead of bare `streamlit` (handles user-site installs in `~/.local/bin`), and replace `use_container_width=True` with `width="stretch"`.
