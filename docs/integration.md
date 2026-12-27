# Existing booking platform integration (proposal, not deployed)

```mermaid
flowchart TD
  B[Booking platform] -->|GET tomorrow visits| Q[Confirmation job]
  Q -->|mock or consented phone call| C[Calling agent]
  C -->|1 or 3 / free text| D[Detail agent]
  C -->|2, invalid or no answer| S[Decision agent]
  D --> R[Approved FAQ / price list]
  R --> D
  D -->|validated JSON| S
  S -->|safe transaction| P[(PostgreSQL schedule + audit outbox)]
  S -->|urgent / vague / failed / opt-out| H[Human review queue]
  P -->|idempotent worker| M[(MongoDB transcript + decision log)]
  S -->|decision event| B
  C & D & S --> L[LangSmith traces]
```

- **APIs (proposal):** GET /visits?date=tomorrow; POST /confirmation-runs with visit ID and idempotency key; POST /webhooks/call-response with signed provider event ID, DTMF/transcript and timestamp; GET /schedule?date=tomorrow; POST /human-cases/{id}/resolution with scoped staff authorization.
- **Data:** PostgreSQL customer (contact_allowed), technician, visit, waiting_list, call_response, schedule (unique technician/date/slot), audit_outbox; Mongo calls (event_id unique; sent_to_human indexed). LangSmith traces use mock data only.
- **Transactions:** validate structured input, recheck slots under lock, unique constraint prevents race; enqueue Mongo log in same SQL transaction; consumer upserts by event_id, retries safely and surfaces failures. Production should use event idempotency keys to prevent duplicated webhooks and replay.
- **Failures:** unknown key/no answer hold slot and human follow-up; ambiguous/full slot do not guess or double book; urgent electrical hazard and unknown FAQ hand off; opt-out blocks future calls; model timeout routes to human; outbox survives Mongo offline. Use authentication, webhook signature verification, rate limits, retention and redaction for a real deployment.
- **Scope:** all mock data; textual simulation accepted, no actual telephony or customer contact. No claim the proposed external endpoints are implemented.
