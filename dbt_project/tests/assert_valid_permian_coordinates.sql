-- Singular test: every well coordinate must lie within the Permian Basin bounding box (TX/NM).
select
    api_10,
    county_name,
    latitude_nad83,
    longitude_nad83
from {{ ref('dim_wells') }}
where latitude_nad83 is null
   or longitude_nad83 is null
   or latitude_nad83 < 30.0
   or latitude_nad83 > 33.5
   or longitude_nad83 < -105.0
   or longitude_nad83 > -100.5
