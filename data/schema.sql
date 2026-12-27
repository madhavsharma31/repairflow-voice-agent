CREATE TABLE IF NOT EXISTS customer (
  customer_id TEXT PRIMARY KEY, name TEXT NOT NULL, contact_allowed BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS technician (
  technician_id TEXT PRIMARY KEY, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS visit (
  visit_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customer,
  visit_date DATE NOT NULL, status TEXT NOT NULL, appliance TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS waiting_list (
  customer_id TEXT PRIMARY KEY REFERENCES customer, position INTEGER NOT NULL UNIQUE, appliance TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS call_response (
  event_id UUID PRIMARY KEY, visit_id TEXT NOT NULL REFERENCES visit, keypad TEXT NOT NULL,
  reply TEXT, outcome TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS schedule (
  visit_id TEXT PRIMARY KEY REFERENCES visit, technician_id TEXT NOT NULL REFERENCES technician,
  visit_date DATE NOT NULL, slot TEXT NOT NULL CHECK(slot IN ('09:00','11:00','14:00','16:00')),
  UNIQUE(technician_id,visit_date,slot)
);
CREATE TABLE IF NOT EXISTS audit_outbox (
  event_id UUID PRIMARY KEY REFERENCES call_response, document JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
