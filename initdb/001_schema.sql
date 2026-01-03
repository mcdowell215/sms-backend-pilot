CREATE TABLE IF NOT EXISTS seats (
  seat_id TEXT PRIMARY KEY,
  section_id TEXT NOT NULL,
  row TEXT NOT NULL,
  number TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('ONLINE','OFFLINE','WARNING','MAINTENANCE')),
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_event_at TIMESTAMPTZ NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS events (
  event_id TEXT PRIMARY KEY,
  ts TIMESTAMPTZ NOT NULL,
  category TEXT NOT NULL,
  severity INT NOT NULL CHECK (severity BETWEEN 1 AND 10),
  seat_id TEXT NOT NULL REFERENCES seats(seat_id) ON DELETE CASCADE,
  section_id TEXT NOT NULL,
  summary TEXT NULL,
  confidence DOUBLE PRECISION NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts DESC);
CREATE INDEX IF NOT EXISTS idx_events_section ON events (section_id);
CREATE INDEX IF NOT EXISTS idx_events_seat ON events (seat_id);
CREATE INDEX IF NOT EXISTS idx_seats_section ON seats (section_id);
