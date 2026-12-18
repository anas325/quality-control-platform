-- UrbanFlow schema: ops (source system, CDC'd), ref (reference), serving (Spark output)
CREATE SCHEMA ops;
CREATE SCHEMA ref;
CREATE SCHEMA serving;

-- ------------------------------------------------------------------ ops (OLTP)
-- full_name / phone are direct identifiers: they exist in the source system but
-- are excluded from the Debezium capture (column.exclude.list) and never reach Kafka.
CREATE TABLE ops.drivers (
    driver_id   integer PRIMARY KEY,
    full_name   text        NOT NULL,
    phone       text        NOT NULL,
    status      text        NOT NULL CHECK (status IN ('available','busy','offline')),
    zone_id     integer     NOT NULL CHECK (zone_id BETWEEN 1 AND 265),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

INSERT INTO ops.drivers (driver_id, full_name, phone, status, zone_id)
SELECT g,
       'Driver ' || g,
       '+1555' || lpad(g::text, 7, '0'),
       (ARRAY['available','available','busy','offline'])[1 + floor(random()*4)::int],
       1 + floor(random()*263)::int
FROM generate_series(1, 3000) g;

-- Explicit publication (Debezium user does not own the table).
CREATE PUBLICATION urbanflow_pub FOR TABLE ops.drivers;

-- ------------------------------------------------------------------------ ref
CREATE TABLE ref.zones (
    location_id  integer PRIMARY KEY,
    borough      text,
    zone         text,
    service_zone text
);

-- Context data (demand drivers). Times are NYC local, naive, like the TLC timestamps.
CREATE TABLE ref.weather_hourly (
    hour_start       timestamp PRIMARY KEY,
    temperature_c    double precision,
    precipitation_mm double precision,
    snowfall_cm      double precision,
    wind_kmh         double precision,
    weather_code     integer
);
CREATE TABLE ref.holidays (
    holiday_date date PRIMARY KEY,
    name         text NOT NULL
);

-- --------------------------------------------------------------------- serving
-- Streaming output (Kappa path). zone_scheme lets two zone definitions co-exist,
-- which is what the "change the zoning, replay Kafka" demo uses.
CREATE TABLE serving.zone_demand_hourly (
    zone_scheme  text             NOT NULL,   -- 'taxi_zone' | 'borough'
    zone_key     text             NOT NULL,
    window_start timestamp        NOT NULL,   -- event time (UTC-naive)
    rides        bigint           NOT NULL,
    revenue      double precision NOT NULL,
    avg_fare     double precision,
    updated_at   timestamptz      NOT NULL DEFAULT now(),  -- processing time (retention)
    PRIMARY KEY (zone_scheme, zone_key, window_start)
);

-- Historical aggregates from the batch backfill (training data for the ML step).
CREATE TABLE serving.zone_demand_history (
    zone_id      integer          NOT NULL,
    hour_start   timestamp        NOT NULL,
    rides        bigint           NOT NULL,
    revenue      double precision,
    avg_fare     double precision,
    avg_distance double precision,
    PRIMARY KEY (zone_id, hour_start)
);

-- Current driver state, keyed by a pseudonym (HMAC-style salted SHA-256), never the raw id.
CREATE TABLE serving.driver_state (
    driver_key  text        PRIMARY KEY,
    status      text        NOT NULL,
    zone_id     integer     NOT NULL,
    updated_at  timestamptz,
    ingested_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON serving.driver_state (zone_id, status);

CREATE VIEW serving.v_zone_supply AS
SELECT zone_id, count(*) AS available_drivers
FROM serving.driver_state
WHERE status = 'available'
GROUP BY zone_id;

-- Zones under tension: latest demand window vs. available drivers.
CREATE VIEW serving.v_zone_tension AS
WITH latest AS (
    SELECT max(window_start) AS ws FROM serving.zone_demand_hourly WHERE zone_scheme = 'taxi_zone'
), d AS (
    SELECT zone_key::int AS zone_id, rides, revenue, window_start
    FROM serving.zone_demand_hourly, latest
    WHERE zone_scheme = 'taxi_zone' AND window_start = latest.ws
)
SELECT z.location_id AS zone_id, z.zone, z.borough, d.window_start,
       d.rides,
       coalesce(s.available_drivers, 0) AS available_drivers,
       round(d.rides::numeric / greatest(coalesce(s.available_drivers, 0), 1), 2) AS rides_per_driver,
       (d.rides::numeric / greatest(coalesce(s.available_drivers, 0), 1)) > 3 AS in_tension
FROM d
JOIN ref.zones z ON z.location_id = d.zone_id
LEFT JOIN serving.v_zone_supply s ON s.zone_id = d.zone_id;

-- ML-ready base: hourly demand + calendar + weather (lags/rolling means are added in Spark MLlib).
CREATE VIEW serving.v_demand_features AS
SELECT h.zone_id, h.hour_start, h.rides,
       extract(hour FROM h.hour_start)::int AS hour_of_day,
       extract(isodow FROM h.hour_start)::int AS day_of_week,
       extract(isodow FROM h.hour_start) >= 6 AS is_weekend,
       (hd.holiday_date IS NOT NULL) AS is_holiday,
       w.temperature_c, w.precipitation_mm, w.snowfall_cm, w.wind_kmh, w.weather_code
FROM serving.zone_demand_history h
LEFT JOIN ref.weather_hourly w ON w.hour_start = h.hour_start
LEFT JOIN ref.holidays hd ON hd.holiday_date = h.hour_start::date;
