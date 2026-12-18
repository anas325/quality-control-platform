"""Load weather (Open-Meteo archive, free, no key) and US/NY holidays into Postgres ref.*.
The date range follows serving.zone_demand_history, so run after the batch backfill.

    docker compose run --rm tools python /app/scripts/load_context.py
"""
import json
import os
import urllib.parse
import urllib.request

import holidays
import psycopg2
from psycopg2.extras import execute_values

NYC = (40.7128, -74.0060)
VARS = ["temperature_2m", "precipitation", "snowfall", "wind_speed_10m", "weather_code"]


def main() -> None:
    conn = psycopg2.connect(host=os.getenv("PG_HOST", "postgres"), dbname=os.getenv("PG_DB", "urbanflow"),
                            user=os.getenv("PG_USER", "urbanflow"), password=os.getenv("PG_PASSWORD", "urbanflow_dev"))
    with conn, conn.cursor() as cur:
        cur.execute("SELECT min(hour_start)::date, max(hour_start)::date FROM serving.zone_demand_history")
        start, end = cur.fetchone()
        if start is None:
            raise SystemExit("zone_demand_history is empty: run batch_history first")

        q = urllib.parse.urlencode({"latitude": NYC[0], "longitude": NYC[1], "start_date": start, "end_date": end,
                                    "hourly": ",".join(VARS), "timezone": "America/New_York"})
        with urllib.request.urlopen(f"https://archive-api.open-meteo.com/v1/archive?{q}", timeout=60) as r:
            h = json.load(r)["hourly"]
        rows = list(zip(h["time"], h["temperature_2m"], h["precipitation"], h["snowfall"],
                        h["wind_speed_10m"], h["weather_code"]))
        execute_values(cur, """INSERT INTO ref.weather_hourly VALUES %s ON CONFLICT (hour_start) DO UPDATE SET
            temperature_c=EXCLUDED.temperature_c, precipitation_mm=EXCLUDED.precipitation_mm,
            snowfall_cm=EXCLUDED.snowfall_cm, wind_kmh=EXCLUDED.wind_kmh, weather_code=EXCLUDED.weather_code""", rows)
        print(f"weather: {len(rows)} hourly rows {start}..{end}")

        hol = holidays.country_holidays("US", subdiv="NY", years=range(start.year, end.year + 1))
        hrows = [(d, n) for d, n in sorted(hol.items()) if start <= d <= end]
        execute_values(cur, "INSERT INTO ref.holidays VALUES %s ON CONFLICT (holiday_date) DO UPDATE SET name=EXCLUDED.name", hrows)
        print(f"holidays: {len(hrows)} in range: {[n for _, n in hrows]}")


if __name__ == "__main__":
    main()
