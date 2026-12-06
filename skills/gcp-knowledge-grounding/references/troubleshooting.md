# Knowledge Catalog Grounding — Troubleshooting Reference

Read this file only when encountering an error.

1. **`PERMISSION_DENIED` creating or reading a Context Set even with `roles/dataplex.catalogAdmin`:**
   - **Cause:** Context Set permissions (`dataplex.entryGroups.*ContextSet`, `dataplex.entries.*Context`) are **not** included in `roles/dataplex.catalogAdmin`.
   - **Fix:** Bind `roles/dataplex.contentCreator` + `roles/dataplex.contentAdmin` (or `roles/dataplex.contentUser` for readers) via `scripts/check_kc_3identity_iam.sh --apply`.
2. **Cross-location entry link error attaching BigQuery tables to a Context Set:**
   - **Cause:** Context Set location does not match the BigQuery dataset location (e.g., `us-central1` vs multi-region `US`).
   - **Fix:** Match the dataset location in lowercase (`us` for `US`, `eu` for `EU`).
3. **`kcmd push` fails because the entry group already exists with the wrong type:**
   - **Cause:** Pre-creating an entry group via `gcloud dataplex entry-groups create` creates a standard entry group whose type cannot be converted to `context-set`.
   - **Fix:** Delete the plain entry group (or pick a new Context Set ID) and let `kcmd push` or Knowledge Studio create the `type="context-set"` container automatically.
4. **Installed the wrong `kcmd` package:**
   - **Fix:** Uninstall unscoped `kcmd` and install **only** `npm install -g @google-cloud/kcmd` (requires Node.js `22.12+`).
5. **Knowledge Studio Enrichment Task logs stay blank right after clicking Run:**
   - **Cause:** Normal async initialization behavior—enrichment tasks typically take 20–60 minutes, and initial logs can take 20–30 minutes to appear.
6. **`LookupContext` returns an empty response:**
   - **Cause:** Caller lacks `roles/dataplex.catalogViewer` (or `roles/dataplex.contentUser`) or BigQuery read permissions on the requested resource, or location casing is uppercase (`US` instead of `us`).
   - **Fix:** Use lowercase `--location` (`scripts/lookup_context.py` lowercases automatically) and verify IAM roles.
7. **BigQuery `ML.GENERATE_TEXT` over an Object Table fails with connection permission error:**
   - **Cause:** The BigQuery Cloud Resource Connection service account is missing `roles/storage.objectViewer` on the GCS bucket or `roles/aiplatform.user` on the project.
   - **Fix:** Grant both roles with `--condition=None` and wait ~60s for IAM propagation.
8. **Knowledge Studio Enrichment Task fails with `RequestBatchMetadataChange failed (HTTP 400)` / `Entry Group ...-curate-tmp-... does not exist`:**
   - **Cause:** Known Knowledge Studio Preview backend bug when an **Evaluation set** (`.jsonl`) is attached during Change Request staging—the temporary `-curate-tmp-*` entry group is cleaned up before staging finishes.
   - **Fix:** Edit the Enrichment Task to leave **Improve → Evaluation set** blank and re-run (finishes cleanly in `Needs review` status). Keep `.jsonl` golden SQL files for offline evaluation, or use local OKF v0.2 + `@google-cloud/kcmd`.
9. **Remote MCP tool call fails with `403` even though `tools/list` succeeded:**
   - **Cause:** `tools/list` on `https://dataplex.googleapis.com/mcp` works unauthenticated, while invoking tools requires a valid OAuth2 bearer token, `x-goog-user-project`, and `roles/mcp.toolUser`.
   - **Fix:** Ensure `dataplex.googleapis.com` is enabled, grant `roles/mcp.toolUser` + `roles/serviceusage.serviceUsageConsumer`, and include `Authorization: Bearer $(gcloud auth print-access-token)` and `x-goog-user-project`.
