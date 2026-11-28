-- Run this once against a NEW database called "billsplit" on your existing
-- Postgres container - keep it separate from n8n's own internal database.
--
-- On the server:
--   docker exec -it billsplit-postgres-1 psql -U n8n -c "CREATE DATABASE billsplit;"
--   docker exec -i billsplit-postgres-1 psql -U n8n -d billsplit < billsplit-schema.sql

CREATE TABLE bills (
    id SERIAL PRIMARY KEY,
    utility TEXT NOT NULL,
    account_last4 TEXT,
    amount_due NUMERIC(10, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    fully_paid BOOLEAN NOT NULL DEFAULT false,
    paid_alert_sent BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE bill_shares (
    id SERIAL PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES bills(id),
    roommate_name TEXT NOT NULL,
    share_amount NUMERIC(10, 2) NOT NULL,
    paid BOOLEAN NOT NULL DEFAULT false,
    paid_at TIMESTAMPTZ,
    cashapp_txn_note TEXT
);

-- Speeds up the Cash App payment matcher's lookups
CREATE INDEX idx_bill_shares_unpaid ON bill_shares (roommate_name, paid) WHERE paid = false;
CREATE INDEX idx_bills_unpaid ON bills (fully_paid) WHERE fully_paid = false;

-- Tracks Privacy.com single-use cards minted for auto-pay runs, so the
-- transaction webhook (which only gives us card_token, not our bill_id)
-- can be matched back to the right bill.
CREATE TABLE privacy_cards (
    id SERIAL PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES bills(id),
    card_token TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL, -- 'prep' (review only) or 'submit' (actually paid)
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmed_charged BOOLEAN NOT NULL DEFAULT false,
    confirmed_at TIMESTAMPTZ,
    confirmed_amount_cents INTEGER,
    confirmed_result TEXT
);

CREATE INDEX idx_privacy_cards_token ON privacy_cards (card_token);