-- Replace "energy" if you use a different catalog.
CREATE TABLE IF NOT EXISTS energy.gold.dim_zone (
  zone        STRING NOT NULL COMMENT 'Price zone, NO1 to NO5',
  zone_name   STRING NOT NULL COMMENT 'Descriptive name for dashboards',
  eic_code    STRING NOT NULL COMMENT 'ENTSO-E area code used in API calls',
  nve_area_id INT    NOT NULL COMMENT 'NVE electricity area number (omrnr)',
  CONSTRAINT dim_zone_pk PRIMARY KEY (zone)
)
COMMENT 'Norwegian price zones, loaded from config/zones.csv. Key: zone.';
