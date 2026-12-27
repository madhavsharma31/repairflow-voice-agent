# Madhav's review guide

## Three-minute recording outline (use your own voice)

**0:00–0:25: Introduction.** “This is RepairFlow, a mock voice agent for tomorrow’s appliance repair visits. There are ten visits, three technicians and a four-person waiting list. I chose a text simulation to avoid real phone calls and make the behavior reproducible.”

**0:25–0:50: Graph.** Open the integration diagram. “LangGraph connects the calling, detail and decision agents. The first validates keypad responses, the detail agent validates Hindi or English free text with Pydantic. The decision agent applies deterministic booking rules. Human handoff is a conditional edge.”

**0:50–1:40: Live UI.** Run Case 3 after resetting: confirmation overridden by cancellation, waiting-list customer C11 gets the freed slot. Run Case 5 and Case 6 after resetting each: full slot is held and sent to human; burning smell is escalated. For Hindi example, choose Custom and enter `समस्या: फ्रिज ठंडा नहीं; लैंडमार्क: मंदिर; समय: दोपहर 2`. Show resulting JSON. Choose Model=local and Storage=live for the verified free model run. In a machine without the local model, choose offline and state that explicitly.

**1:40–2:15: Tests and FAQ.** Run the demo CLI or show actual results; all eight required scenarios passed in offline simulation. Show Case 7 rejects an unsupported quote. Show opt-out and expiry handling.

**2:15–2:40: Database.** If live tests have passed, show the PostgreSQL query and Mongo handoff query in terminal. Explain the SQL unique constraint and durable outbox. If not verified, say so; don't present mocks as live.

**2:40–3:00: Traces and close.** Show successful and failed real LangSmith traces once available; explain test-only injected model timeout preserves schedule and routes human. Mention ten labeled bilingual training examples and the integration plan.

## Common review questions

- Why LangGraph rather than one long prompt? Explicit state, conditional transitions, repeatable decision rules, and testable handoff.
- Why model output structured? Schema prevents invalid types and makes missing info visible; extraction is not authoritative scheduling.
- How do you prevent double booking? Unique SQL constraint + transaction lock; never overwrite another slot. Waiting list gets earliest entry.
- Why both databases? Consistency and relationships in PostgreSQL, nested transcript and decision documents in MongoDB; outbox bridges them safely.
- RAG vs fine-tuning? RAG retrieves approved information at runtime, not model training. Ten JSONL bilingual examples could train/exercise extraction later. Strict refusal when no FAQ match.
- Why no actual voice? Employer explicitly accepts text simulation, and real calls require consent. The keypad and free-text input simulate a webhook payload.
- Model timeout? Exception is caught, turns into human handoff; slot stays reserved. The failed trace demonstrates the controlled test.
- What happens on wrong key/no answer? Log it, hold appointment, queue human follow-up. No false confirmation.
- How is intent change handled? Cancellation overrides keypad 1; urgent gets escalated; opt-out prevents further calls.
- Limitations? Keyword retriever is small and lexical; LLM mode requires key; model confidence isn't used to approve bookings. Production needs authenticated webhook/event idempotency and consent handling.
- How would you scale? Use a job queue per visit; model inference outside SQL transaction; revalidate and lock specific slots; retry outbox, metrics and dead letter queue; redact PII from traces.

You should open the code and explain each node in your own words. Do not memorize sentences.
