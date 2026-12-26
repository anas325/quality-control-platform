-- Données agrégées utilisées par graphiques.py (lecture seule)
SELECT zone_id, hour_start, rides FROM serving.zone_demand_history;
SELECT window_start, sum(rides) AS rides FROM serving.zone_demand_hourly WHERE zone_scheme='taxi_zone' GROUP BY 1 ORDER BY 1;
