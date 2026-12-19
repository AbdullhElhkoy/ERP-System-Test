-- ---------------------------------------------------------------------------
-- Demo plants (the 12 plants of the original production database).
--
-- NOT part of the normal setup any more. A real installation builds its plants
-- in the UI, so setup_db only applies this file when SEED_DEMO_PLANTS=1.
-- Run AFTER `manage.py migrate`: `plants.product_type` only exists after
-- plants.0007.
--
-- Idempotent: rows that already exist are skipped.
-- ---------------------------------------------------------------------------

-- 12 plants (plant_code became product_type in plants.0007)
INSERT INTO plants (plant_id, product_type, plant_name) VALUES
    (1,  'DCP',  'DCP'),
    (2,  'GCC1', 'GCC1'),
    (3,  'GCC2', 'GCC2'),
    (4,  'PA',   'PA'),
    (5,  'SA200', 'SA 200'),
    (6,  'SA600', 'SA 600'),
    (7,  'SOPA', 'SOP A'),
    (8,  'SOPB', 'SOP B'),
    (9,  'SOPC', 'SOP C'),
    (10, 'SOPD', 'SOP D'),
    (11, 'SOPH', 'SOP H'),
    (12, 'GSOP', 'G SOP')
ON CONFLICT DO NOTHING;

SELECT setval(
    pg_get_serial_sequence('plants', 'plant_id'),
    COALESCE((SELECT MAX(plant_id) FROM plants), 1)
);
