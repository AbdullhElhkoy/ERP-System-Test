-- ---------------------------------------------------------------------------
-- Legacy schema for the managed=False models (plants + employees).
--
-- These tables are created by hand, not by Django: every model in the
-- plants and employees apps sets `managed = False`, so `plants.0001_initial`
-- creates no tables and `plants.0002_phase_and_org_updates` runs
-- `ALTER TABLE plants ...` against a table that does not exist yet.
--
-- This file must run BEFORE `manage.py migrate`. It recreates exactly the
-- state that the first migration of each app expects to find (the state
-- described by plants.0001_initial and employees.0001_initial), so the
-- migrations that follow can ALTER it step by step:
--
--   plants.0002  adds plants.phase (IF NOT EXISTS), seeds org data
--   plants.0005  drops plants.phase, adds departments.parent_department_id,
--                rebuilds department_plant_scope, creates
--                org_position_department_scope
--   plants.0007  renames plants.plant_code to plants.product_type
--   employees.0002  adds the surrogate `id` to shift_rotation_pattern and
--                   rotation_reference
--
-- After `migrate` the tables match the DDL in chemflow_org_structure.sql.
--
-- Every statement is idempotent, so this file is also safe to run against a
-- database that already has these tables (existing deployments): nothing is
-- dropped and no data is touched.
-- ---------------------------------------------------------------------------

-- =========================== plants ========================================

CREATE TABLE IF NOT EXISTS plants (
    plant_id   SERIAL PRIMARY KEY,
    plant_code VARCHAR(20) NOT NULL UNIQUE,
    plant_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS departments (
    department_id   SERIAL PRIMARY KEY,
    department_code VARCHAR(20) NOT NULL UNIQUE,
    department_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS roles (
    role_id   SERIAL PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS org_positions (
    position_id     SERIAL PRIMARY KEY,
    entity_type     VARCHAR(10) NOT NULL,
    plant_id        INTEGER REFERENCES plants (plant_id) ON DELETE CASCADE,
    department_id   INTEGER REFERENCES departments (department_id) ON DELETE CASCADE,
    role_id         INTEGER NOT NULL REFERENCES roles (role_id),
    hierarchy_level INTEGER NOT NULL,
    CONSTRAINT org_positions_entity_type_check
        CHECK (entity_type IN ('plant', 'department')),
    CONSTRAINT chk_entity_link CHECK (
        (entity_type = 'plant' AND plant_id IS NOT NULL AND department_id IS NULL)
        OR (entity_type = 'department' AND department_id IS NOT NULL AND plant_id IS NULL)
    ),
    CONSTRAINT org_positions_entity_type_plant_id_department_id_role_id_key
        UNIQUE (entity_type, plant_id, department_id, role_id)
);

CREATE INDEX IF NOT EXISTS idx_positions_plant ON org_positions (plant_id);
CREATE INDEX IF NOT EXISTS idx_positions_department ON org_positions (department_id);

-- plants.0005 replaces the (department_id, plant_id) primary key with a
-- surrogate `id` + a unique constraint, so the primary key must be named
-- department_plant_scope_pkey here.
CREATE TABLE IF NOT EXISTS department_plant_scope (
    department_id INTEGER NOT NULL REFERENCES departments (department_id) ON DELETE CASCADE,
    plant_id      INTEGER NOT NULL REFERENCES plants (plant_id) ON DELETE CASCADE,
    PRIMARY KEY (department_id, plant_id)
);

-- ========================== employees ======================================

CREATE TABLE IF NOT EXISTS shift_types (
    shift_type_id   SERIAL PRIMARY KEY,
    shift_type_name VARCHAR(20) NOT NULL UNIQUE,
    start_time      TIME,
    end_time        TIME
);

CREATE TABLE IF NOT EXISTS shift_groups (
    group_id   SERIAL PRIMARY KEY,
    group_name VARCHAR(5) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS shift_rotation_pattern (
    group_id      INTEGER NOT NULL REFERENCES shift_groups (group_id) ON DELETE CASCADE,
    day_offset    INTEGER NOT NULL CHECK (day_offset BETWEEN 0 AND 7),
    shift_type_id INTEGER NOT NULL REFERENCES shift_types (shift_type_id),
    PRIMARY KEY (group_id, day_offset)
);

CREATE TABLE IF NOT EXISTS rotation_reference (
    reference_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS employees (
    employee_id SERIAL PRIMARY KEY,
    full_name   VARCHAR(100) NOT NULL,
    national_id VARCHAR(20) UNIQUE,
    phone       VARCHAR(20),
    hire_date   DATE,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS employee_assignments (
    assignment_id       SERIAL PRIMARY KEY,
    employee_id         INTEGER NOT NULL REFERENCES employees (employee_id) ON DELETE CASCADE,
    position_id         INTEGER NOT NULL REFERENCES org_positions (position_id) ON DELETE CASCADE,
    shift_mode          VARCHAR(10) NOT NULL,
    group_id            INTEGER REFERENCES shift_groups (group_id),
    fixed_shift_type_id INTEGER REFERENCES shift_types (shift_type_id),
    start_date          DATE NOT NULL DEFAULT CURRENT_DATE,
    end_date            DATE,
    is_current          BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT employee_assignments_shift_mode_check
        CHECK (shift_mode IN ('rotating', 'fixed')),
    CONSTRAINT chk_shift_mode_link CHECK (
        (shift_mode = 'rotating' AND group_id IS NOT NULL AND fixed_shift_type_id IS NULL)
        OR (shift_mode = 'fixed' AND fixed_shift_type_id IS NOT NULL AND group_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_assignments_employee ON employee_assignments (employee_id);
CREATE INDEX IF NOT EXISTS idx_assignments_position ON employee_assignments (position_id);
