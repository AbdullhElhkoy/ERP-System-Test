-- ---------------------------------------------------------------------------
-- Reference data the app needs to function, independent of any plant: the
-- shift types, the A-D rotation groups, the 8-day rotation calendar and its
-- day zero. Run AFTER `manage.py migrate`, because these tables get their
-- surrogate ids from employees.0002.
--
-- The 12 demo plants live in 20_seed_demo_plants.sql and are only loaded when
-- SEED_DEMO_PLANTS=1; a real installation creates its own plants.
--
-- Idempotent: every insert skips rows that already exist, so re-running this
-- against a database with real data changes nothing.
-- ---------------------------------------------------------------------------
-- Shift types (names are kept in Arabic, as in the production data)
INSERT INTO shift_types (shift_type_id, shift_type_name, start_time, end_time) VALUES
    (1, 'نهاري', '08:00:00', '16:00:00'),
    (2, 'أولى',  '08:00:00', '16:00:00'),
    (3, 'ثانية', '16:00:00', '00:00:00'),
    (4, 'ثالثة', '00:00:00', '08:00:00'),
    (5, 'إجازة', NULL, NULL)
ON CONFLICT DO NOTHING;

SELECT setval(
    pg_get_serial_sequence('shift_types', 'shift_type_id'),
    COALESCE((SELECT MAX(shift_type_id) FROM shift_types), 1)
);

-- Rotation groups A-D
INSERT INTO shift_groups (group_id, group_name) VALUES
    (1, 'A'),
    (2, 'B'),
    (3, 'C'),
    (4, 'D')
ON CONFLICT DO NOTHING;

SELECT setval(
    pg_get_serial_sequence('shift_groups', 'group_id'),
    COALESCE((SELECT MAX(group_id) FROM shift_groups), 1)
);

-- 8-day rotation calendar per group
INSERT INTO shift_rotation_pattern (group_id, day_offset, shift_type_id) VALUES
    (1, 4, 5), (1, 5, 5), (1, 2, 4), (1, 3, 4), (1, 0, 3), (1, 1, 3), (1, 6, 2), (1, 7, 2),
    (2, 2, 5), (2, 3, 5), (2, 0, 4), (2, 1, 4), (2, 6, 3), (2, 7, 3), (2, 4, 2), (2, 5, 2),
    (3, 6, 5), (3, 7, 5), (3, 4, 4), (3, 5, 4), (3, 2, 3), (3, 3, 3), (3, 0, 2), (3, 1, 2),
    (4, 0, 5), (4, 1, 5), (4, 6, 4), (4, 7, 4), (4, 4, 3), (4, 5, 3), (4, 2, 2), (4, 3, 2)
ON CONFLICT DO NOTHING;

-- Day zero of the rotation (only when the table is still empty)
INSERT INTO rotation_reference (reference_date)
SELECT DATE '2026-07-20'
WHERE NOT EXISTS (SELECT 1 FROM rotation_reference);
