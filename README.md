# RepairFlow — Voice AI Agent

A mock-only, bilingual appliance repair-booking simulator for the Shramii AI/ML internship assignment. The text simulation is the intended demo: **no real calls, customer data, paid telephony or payments**.

## What works

* Calling agent: keypad 1/2/3, wrong key and no answer; every response is logged.
* Detail agent: Hindi/English problem, landmark and exact preferred time as a validated Pydantic JSON object. LangChain prompt + Gemini structured output in model mode; transparent deterministic offline fallback for repeatable tests. No model is necessary for scheduling safety.
* Decision agent: LangGraph nodes share typed state; conditional edges route cancellation, confirmation, rescheduling, unknown answers, opt-out, ambiguous cases, urgent risks and failures. Freed slots use FIFO waiting list. All decisions include a reason.
* RAG: a curated mock FAQ/price list, indexed as LangChain Document objects, optional multilingual local embeddings with an in-memory cosine index and keyword fallback. Only approved FAQ text is returned, with source IDs and conservative refusal for unsupported quotes.
* PostgreSQL: authoritative customers, visits, technicians, waiting list, call response and schedule; transactional advisory lock and unique (technician, date, slot) constraint. A durable JSONB outbox makes Mongo writes retryable and idempotent.
* MongoDB: transcripts, extracted JSON and agent decisions with indexed human handoff query.
* LangSmith: decorated runs, local SDK trace exports and a script to produce real hosted successful/failed traces once a free account/key is configured. Only mock inputs are used.

## Run locally (Windows PowerShell)

Install Python 3.12 and Docker Desktop. Open the folder in a terminal.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m repair_agent.demo --db mock
.\.venv\Scripts\python.exe -m repair_agent.batch --db mock
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS/Linux use `source .venv/bin/activate` and `python` and copy `.env.example` using `cp`. In the browser, choose a scenario, press Run agent, view outcome, state and schedule. Reset between independent test cases.

## Real databases

Start the containers from this repository only (ports 5433 and 27018 bound to localhost). The containers use dedicated named demo volumes. Do not point this at a production database.

```powershell
docker compose -p repairflow up -d
docker compose -p repairflow ps
.\.venv\Scripts\python.exe -m repair_agent.demo --db live --out evidence/results-live.json
.\.venv\Scripts\python.exe -m repair_agent.batch --db live
$env:RUN_LIVE_DB_TESTS="1"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_LIVE_DB_TESTS
```

The demo command resets the dedicated mock tables/collection for each independent case. The batch command resets once, calls all ten mock visits, and then prints the final schedule and human-handoff document query. In the Streamlit app choose Storage=live and Reset mock scenario once before use.

### PostgreSQL scheduling query

```sql
SELECT s.technician_id, s.slot, s.visit_id, v.customer_id, v.status
FROM schedule s JOIN visit v USING(visit_id)
WHERE s.visit_date = CURRENT_DATE + 1
ORDER BY s.technician_id, s.slot;
```

Use `docker compose -p repairflow exec postgres psql -U repair -d repair` for interactive SQL. The schema is in `data/schema.sql`.

Relational data belongs in PostgreSQL because foreign keys protect referential integrity, transactions keep appointment and wait-list changes atomic, and the unique slot constraint independently prevents double booking. The advisory lock serializes the demo's scheduling changes; production should lock only relevant rows and slots, infer outside the transaction and revalidate before committing.

### MongoDB human queue query

```javascript
db.calls.find({sent_to_human:true}, {_id:0, event_id:1, visit_id:1, outcome:1, reason:1})
```

Open `docker compose -p repairflow exec mongo mongosh repair_agent` to query. Call transcripts and extracted fields can evolve and are naturally hierarchical, so MongoDB stores complete JSON documents. Unique event_id and an outbox handle retries. If Mongo is down, the authoritative schedule still commits with an outbox row; call `DatabaseStore.flush_outbox()` after recovery. A production worker would retry with bounded backoff and alert on age.

## LangChain model + LangSmith

The default is **offline mock mode**, which uses LangChain RunnableLambda and rule-based bilingual extraction, and does not claim to call a remote LLM. To exercise the actual LangChain model chain, set a free, eligible Google API key and choose an available structured-output Gemini model in `.env`, then run:

```powershell
.\.venv\Scripts\python.exe -m repair_agent.demo --model gemini --db live --out evidence/results-live-model.json
```

Never commit keys. Do not enable billing or use a paid model for this demo. If model access is unavailable, keep offline mode; distinguish it explicitly in the demo. Safety overrides (urgent, cancellation, opt-out and ambiguity) are deterministic. The routing and storage are identical.

For real hosted traces, sign into [LangSmith](https://smith.langchain.com/), choose the free Developer plan, create a personal API key, and enter it in local `.env` (never send it in chat). Set `LANGSMITH_TRACING=true` and `LANGSMITH_PROJECT=shramii-repair-agent`. Run:
```powershell
.\.venv\Scripts\python.exe -m repair_agent.demo --db live --publish-traces
```
The CLI prints private successful and failed trace URLs after reading back the runs. The failure deliberately injects a model timeout, verifies human handoff and unchanged schedule, then raises a controlled error. In LangSmith inspect both traces and use Share to create recruiter-readable URLs **only for the mock-data traces**. Prefer read-only shares; confirm the sharing before publishing. Local trace files in evidence were generated through the LangSmith SDK and show the run tree, but they are not hosted share links. Their IDs are not public URLs.

## Verification and evidence

`pytest` runs eight required cases plus bilingual examples, known/unknown FAQ, confirmed/rescheduled booking, no double-booking, timeout fallback, opt-out and ten-call batch. `tests/test_live_db.py` is opt-in; requires containers. Evidence:
- `evidence/results.json`: actual eight case results, state, decisions and documents from offline engine + Mongo mock.
- `evidence/day-mock.json`: actual full-day batch, updated schedule, remaining waiting list.
- `evidence/langsmith-local-success.json` and `evidence/langsmith-local-failure.json`: actual SDK-local traces, not hosted.
- `data/training_examples.jsonl`: ten Hindi/English structured examples; no fine-tuning performed.
- `docs/integration.pdf`: one-page diagram + API/webhook/data/failure handling.
- `docs/review-guide.md`: how to explain the code and three-minute demo.

**Verified:** The public [GitHub Actions run](https://github.com/madhavsharma31/repairflow-voice-agent/actions/runs/52114042155) passed 20/20 tests at the first CI run, including three real PostgreSQL/MongoDB integration tests, all eight required cases with live services, and the complete ten-call batch. Actual outputs are included in evidence/results-live.json and evidence/day-live.json. The same 20 tests and all eight live cases also passed on Windows 11; a 21st safety regression test was added and passed with Docker Desktop; evidence/results-acer.json records that execution. Free local Qwen model mode was also verified on Acer: both bilingual extraction examples, a confirmed booking, and all eight assignment cases with real databases passed. See evidence/local-model-live.json and evidence/results-local-model.json. Both hosted LangSmith traces were generated and independently verified for public read-only access; Gemini is optional and untested. No fake traces or database results are included.

## Submission checklist

1. Review source and run live tests.
2. Publish repository to GitHub with no keys, real data, logs containing secrets or virtual environment.
3. Record your own three-minute demo using the guide.
4. Review the verified successful and failed shared LangSmith traces below.
5. Include repository, video, two trace links, diagram/integration page, eight actual results and JSONL file when replying to recruiter. No job offer is implied by this assignment.



## Free local Qwen model (no API key)

For genuine model calls without paid inference, download the official CPU build of llama.cpp from https://github.com/ggml-org/llama.cpp/releases and the official Qwen2.5-0.5B-Instruct Q4_K_M model from https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF. Verify hashes using the official asset metadata, then launch the server on loopback only:

```powershell
llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8086 -c 2048 -t 4 --n-gpu-layers 0
.\.venv\Scripts\python.exe -m repair_agent.demo --model local --db live --out evidence/results-local-model.json
```

Choose Model = local and Storage = live in Streamlit. The LangChain ChatPromptTemplate/RunnableLambda calls a real local model through llama.cpp with JSON-schema constraints. Pydantic validates the model response. Explicit text/keypad safety signals, source matching and slot validation protect bookings; model uncertainty is routed to a human. The small model's urgency prediction is not authoritative: observable hazard wording controls escalation. Offline rule mode remains a reproducible fallback. The model weights and executable are not included in this Git repo.

Create two LangSmith traces (only mock data) via `python -m repair_agent.publish_traces --model local --share` after configuring a valid key and explicitly approving read-only sharing. The script verifies a real confirmation and deliberate failure, then writes the two links. Never include a key in the repository.

## Verified hosted LangSmith traces

- [Successful run](https://aws.smith.langchain.com/public/e3f902ac-b33b-42d6-b878-e2e6c760158a/r) (actual local model, booking confirmed).
- [Failed run](https://aws.smith.langchain.com/public/2a843445-d724-402d-a4c2-4a58ddfef9d4/r) (controlled timeout and handoff; schedule unchanged).

Both shared API endpoints returned HTTP 200 without credentials and the success/error outcomes matched. See [trace evidence](docs/trace-status.md).

## Voice setup (optional)

The simulator still supports typed responses. In Custom, expand Record a customer reply. Use fictional data only. Review and correct the transcript before pressing Run agent. The keypad remains manual. No phone calls are placed. Windows speech synthesis reads the English decision with the installed system voice.

To enable English and Hindi transcription, run these commands once with network access in the activated project environment. The model download uses disk space and internet bandwidth.

```powershell
python -m pip install faster-whisper
python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-base', local_dir='models/whisper-base')"
```

Restart Streamlit from the repository root. Alternatively set REPAIRFLOW_WHISPER_DIR to an existing local faster-whisper multilingual model directory. Audio transcription runs on CPU. For a fully local simulation select offline or local and disable hosted tracing. The transcript enters the usual audit workflow when submitted.

### Windows voice quick start

From the checkout root, run `./setup-voice.ps1` in PowerShell with the Python 3.12 launcher available. This installs dependencies in a separate .venv-voice directory, downloads multilingual Whisper base, tests a synthetic English sentence using the Windows voice, then starts Streamlit on loopback port 8502. It uses the same project configuration as the original simulator. Keep storage on mock during testing. The synthetic test does not exercise the microphone or Hindi recognition. In Custom, record a fictional reply in each language and review the text before submission.

## Guided clarification workflow

On a missing-details result, the Call simulator now shows a clarification form for the same visit. Review the extracted repair problem, supply the missing landmark or exact slot, confirm the customer has verified all three fields, and select Retry booking with clarified details. This submits an additional simulated interaction through the same graph and database safeguards; it does not invent missing information or automatically edit the appointment. Only missing-details results from confirmation/rescheduling are eligible. Urgent, opt-out, uncertain cancellation and other handoffs still require review.

The new MongoDB document links to the previous event using follow_up_to and records the operator-reviewed slot. The earlier record remains unchanged. The Human review tab distinguishes pending handoffs from cases resolved by a linked confirmed/rescheduled retry. Stale follow-ups are rejected under the database transaction lock if the visit already has a newer recorded interaction. This is a guided operator continuation, not a fully autonomous multi-turn telephone conversation.

If a landmark is missing, select Ask for missing details aloud to hear the specific follow-up question using the installed Windows voice. The clarification form is still operator-reviewed and linked to the existing visit; customers are never contacted automatically.

## Optional semantic FAQ retrieval (CPU-only, no paid API)

The default application remains usable with keyword retrieval. To enable real semantic retrieval with English, Hindi and multilingual paraphrases, use the existing voice virtual environment from the updated checkout. ONNX Runtime, NumPy, tokenizers and huggingface_hub must be installed (the voice setup normally includes them):

```powershell
.\.venv-voice\Scripts\python.exe -m pip install onnxruntime tokenizers numpy huggingface-hub
.\.venv-voice\Scripts\python.exe -m repair_agent.setup_embeddings
```

The setup downloads a quantized multilingual E5 ONNX model and tokenizer (about 135 MB total) from https://huggingface.co/Xenova/multilingual-e5-small, verifies their SHA-256 hashes, builds embeddings and runs an actual local inference smoke test. It enables semantic retrieval only when the checked assets and smoke test pass. If already downloaded, use the same module with --verify-only. The files remain in models/e5-small and are not committed. Restart or rerun Streamlit. You can force keyword-only mode with REPAIRFLOW_RAG_MODE=keyword. Use REPAIRFLOW_EMBEDDINGS_DIR for a different local directory.

The retriever indexes question/answer passages and curated paraphrases of the four approved answers. It computes normalized mean-pooled multilingual vectors, ranks by cosine similarity, aggregates by source, and requires both an intent safety gate and minimum similarity/margin before accepting a semantic result. Similarity thresholds are conservative initial settings (0.84 score, 0.025 margin); they are not empirically calibrated across real customer traffic. A separate keyword fallback handles explicit matching queries; unknown quotes, unsupported requests and low-confidence paraphrases remain human handoffs. No new prices or warranty terms are generated. The UI and MongoDB record the retrieval method, approved source ID and semantic score/margin for accepted semantic matches.

Verified locally: keyword retrieval, bilingual paraphrases, scope/refusal rules, ranking and pooling with controlled test vectors. Real ONNX inference requires running the setup above; the download was blocked in the development sandbox. The optional real-model test runs when the assets are available.
