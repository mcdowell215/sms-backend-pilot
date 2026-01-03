INSERT INTO seats (seat_id, section_id, row, number, status, last_seen_at)
VALUES
('101-A-01','101','A','01','ONLINE', now()),
('101-A-02','101','A','02','ONLINE', now()),
('102-B-12','102','B','12','WARNING', now())
ON CONFLICT DO NOTHING;

INSERT INTO events (event_id, ts, category, severity, seat_id, section_id, summary, confidence)
VALUES
('evt_seed_1', now() - interval '2 minutes', 'CROWD_NOISE_SPIKE', 6, '101-A-01', '101', 'Elevated crowd noise detected.', 0.82)
ON CONFLICT DO NOTHING;
