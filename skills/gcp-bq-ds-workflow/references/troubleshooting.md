# BigQuery Studio & Data Science Agent — Troubleshooting Reference

Read this file only when encountering an error during setup or execution.

1. **`gcloud projects add-iam-policy-binding` fails in non-interactive mode (conditional IAM policy):**
   - **Cause:** Project already contains conditional IAM bindings.
   - **Fix:** Pass `--condition=None` on every `add-iam-policy-binding` call (already handled by `scripts/check_bq_dsa_prereqs.sh --apply`).
2. **Cannot open `.ipynb` uploaded into the left Files pane in BigQuery Studio:**
   - **Cause:** The runtime **Files** pane (`/content/`) only holds ephemeral data files (CSVs, JSON, temp artifacts).
   - **Fix:** Upload notebooks via **BigQuery Explorer → `<project>` → Notebooks → `⋮` (View actions) → Upload notebook**, then open from **Explorer → Notebooks**.
3. **"Custom Instructions" Configure gear missing in BigQuery Studio Gemini pane:**
   - **Cause:** Embedded BigQuery Studio Colab UI may not surface the standalone Colab Configure modal.
   - **Fix:** Paste the Custom Instructions block into a top Markdown cell; Gemini reads notebook cells automatically as session context.
4. **First Data Science Agent prompt takes 5–10 minutes:**
   - **Cause:** Normal one-time per-project DSA backend cold-start initialization. Subsequent prompts return quickly.
5. **`@mention` cannot find a BigQuery table in another GCP project:**
   - **Cause:** `@mention` searches the current active project only.
   - **Fix:** Use **Add to Gemini → BigQuery tables** for cross-project table discovery.
6. **BigFrames 2.0 response size error on `.to_pandas()`:**
   - **Cause:** BigQuery DataFrames 2.0 defaults `allow_large_results = False`.
   - **Fix:** Aggregate or filter in BigQuery first, call `.head()`, or explicitly pass `.to_pandas(allow_large_results=True)` when justified.
7. **Spark Connect `PERMISSION_DENIED`:**
   - **Cause:** Caller is missing `roles/dataproc.editor` or `roles/iam.serviceAccountUser` on the Dataproc Serverless session service account.
   - **Fix:** Run `scripts/check_bq_dsa_prereqs.sh --project "${PROJECT_ID}" --principal "user:YOU@DOMAIN.COM"` and apply missing roles, then wait ~60s for propagation.
8. **Colab Enterprise asks for a runtime template (or `gcloud colab` CLI fails with missing template):**
   - **Cause:** Fresh GCP projects do not have custom runtime templates, or an org policy disables auto-provisioned defaults.
   - **Fix:** In BigQuery Studio UI, click **Connect** to use the auto-provisioned **Default runtime** (`e2-standard-4`). Never assume or reuse an unrelated pre-existing custom template. If executing via CLI or required by org policy, create a clean standard template explicitly after confirming with the user:
     ```bash
     gcloud colab runtime-templates create \
       --runtime-template-id="bq-ds-default-template" \
       --display-name="BigQuery DS Default Runtime" \
       --region="${REGION:-us-central1}" \
       --machine-type="e2-standard-4" \
       --project="${PROJECT_ID}"
     ```
