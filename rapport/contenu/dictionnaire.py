T="ops.drivers";Z="ref.zones";W="ref.weather_hourly";H="ref.holidays";D="serving.zone_demand_hourly";I="serving.zone_demand_history";S="serving.driver_state"
# colonne, type, taille, obligatoire, défaut, valeurs autorisées, clé primaire, clé étrangère logique, table
DICO=[
("driver_id","integer","4 octets","Oui","","","Oui","",T),("full_name","text","Variable","Oui","","","","",T),("phone","text","Variable","Oui","","","","",T),
("status","text","Variable","Oui","","available, busy, offline","","",T),("zone_id","integer","4 octets","Oui","","1 à 265","","ref.zones",T),("updated_at","timestamptz","8 octets","Oui","now()","","","",T),
("location_id","integer","4 octets","Oui","","","Oui","",Z),("borough","text","Variable","Non","","","","",Z),("zone","text","Variable","Non","","","","",Z),("service_zone","text","Variable","Non","","","","",Z),
("hour_start","timestamp","8 octets","Oui","","","Oui","",W),("temperature_c","double","8 octets","Non","","","","",W),("precipitation_mm","double","8 octets","Non","","","","",W),("snowfall_cm","double","8 octets","Non","","","","",W),("wind_kmh","double","8 octets","Non","","","","",W),("weather_code","integer","4 octets","Non","","","","",W),
("holiday_date","date","4 octets","Oui","","","Oui","",H),("name","text","Variable","Oui","","","","",H),
("zone_scheme","text","Variable","Oui","","taxi_zone, borough (*)","Oui","",D),("zone_key","text","Variable","Oui","","","Oui","",D),("window_start","timestamp","8 octets","Oui","","","Oui","",D),("rides","bigint","8 octets","Oui","","","","",D),("revenue","double","8 octets","Oui","","","","",D),("avg_fare","double","8 octets","Non","","","","",D),("updated_at","timestamptz","8 octets","Oui","now()","","","",D),
("zone_id","integer","4 octets","Oui","","","Oui","ref.zones",I),("hour_start","timestamp","8 octets","Oui","","","Oui","",I),("rides","bigint","8 octets","Oui","","","","",I),("revenue","double","8 octets","Non","","","","",I),("avg_fare","double","8 octets","Non","","","","",I),("avg_distance","double","8 octets","Non","","","","",I),
("driver_key","text","64 car.","Oui","","SHA-256","Oui","",S),("status","text","Variable","Oui","","","","",S),("zone_id","integer","4 octets","Oui","","","","ref.zones",S),("updated_at","timestamptz","8 octets","Non","","","","",S),("ingested_at","timestamptz","8 octets","Oui","now()","","","",S),
]
