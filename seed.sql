-- Sample data (made up, not real customers).
-- Dates are relative to now(), so the queries in queries.sql always have something to show.

INSERT INTO customers (full_name, email, phone) VALUES
    ('Tendai Moyo',     'tendai.moyo@example.com',     '+263771000001'),  -- id 1
    ('Rudo Chikore',    'rudo.chikore@example.com',    '+263772000002'),  -- id 2
    ('Farai Ndlovu',    'farai.ndlovu@example.com',    '+263773000003'),  -- id 3
    ('Nyasha Mutasa',   'nyasha.mutasa@example.com',   '+263774000004');  -- id 4, never sends

INSERT INTO recipients (customer_id, full_name, phone, country) VALUES
    (1, 'Grace Moyo',      '+263775000011', 'ZW'),  -- id 1
    (1, 'Peter Moyo',      '+27820000012',  'ZA'),  -- id 2
    (2, 'Blessing Chikore','+263776000013', 'ZW'),  -- id 3
    (3, 'Chipo Ndlovu',    '+263777000014', 'ZW'),  -- id 4
    (4, 'Tafadzwa Mutasa', '+263778000015', 'ZW');  -- id 5

-- fee = 3% of amount, minimum 2.00; total = amount + fee
INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
    (1, 1,   50.00,  2.00,   52.00, 'PAID',      now() - interval '20 minutes'),
    (1, 2,  200.00,  6.00,  206.00, 'PENDING',   now() - interval '3 hours'),
    (1, 1,  100.00,  3.00,  103.00, 'FAILED',    now() - interval '5 hours'),
    (1, 2, 1000.00, 30.00, 1030.00, 'PAID',      now() - interval '40 days'),
    (2, 3,   10.00,  2.00,   12.00, 'PENDING',   now() - interval '90 minutes'),
    (2, 3,  450.00, 13.50,  463.50, 'PAID',      now() - interval '2 hours'),
    (2, 3,   66.67,  2.00,   68.67, 'CANCELLED', now() - interval '6 hours'),
    (3, 4,  300.00,  9.00,  309.00, 'PENDING',   now() - interval '30 minutes'),
    (3, 4,  750.00, 22.50,  772.50, 'PAID',      now() - interval '4 hours'),
    (3, 4,   25.00,  2.00,   27.00, 'FAILED',    now() - interval '50 days'),
    (1, 1,  120.00,  3.60,  123.60, 'PENDING',   now() - interval '2 days');
