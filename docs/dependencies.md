# Dependency and data decisions (Step 1c)

## Runtime dependencies

| Need | Decision | Reason |
|---|---|---|
| Core | None required | Tests, registry, runner and providers use the standard library. |
| RDF | Optional extra `rdf`: `Jinja2`, `rdflib` | Used only by `bdq-generate` and `Registry.to_rdf()`; imported lazily. RDF parsing is never a runtime dependency of an installed implementation (Step 1d). |
| HTTP | Standard library `urllib` inside `HttpProvider`; the transport is injectable | No required HTTP client. A framework may supply its own `Provider` (for example one built on `requests` or `httpx`) without the library depending on it. |
| Date parsing | Standard library only (`datetime` plus the library's own ISO 8601 interval and day-of-year logic) | The Tests define their own grammar (ISO 8601 and the extra forms in the Java `DateUtils`); a general date parser would accept strings the Tests must reject. Revisit only if a Java-derived case needs it. |
| Spatial | Optional extra `geo`: `shapely>=2.1,<3` and `pyproj>=3.7,<4` | The prototype passes both cases (`tools/geospatial_spike.py`, `tests/test_geospatial_spike.py`). Non-spatial Tests import nothing from the extra. |

Importing `bdq_qc`, `bdq_qc.ffdq`, `bdq_qc.providers` and `bdq_qc.runner`
loads no optional dependency; `tests/test_versions.py` enforces this.

## What `geo_ref_qc` uses, and the Python equivalent

| Java | Used for | Python |
|---|---|---|
| GeoTools `gt-shapefile`, JTS | Read Natural Earth shapefiles; point in polygon; buffers | Shapely 2 (GEOS, `STRtree`, prepared geometries). The reader (`pyogrio`, `pyshp`, or a converted GeoPackage) is chosen in Step 16a. |
| GeoTools `gt-referencing`, `gt-epsg-hsql`, `NADCONTransform`, proj4j + EPSG | Datum and CRS transformation, including NAD27 | `pyproj` (PROJ). NAD27 to WGS84 needs NADCON/NTv2 grids, which PROJ fetches on demand; Step 16 must pin them or accept PROJ's ballpark transform and record the difference (open item). |
| `GeodeticCalculator` | Distances in metres | `pyproj.Geod`, or a local azimuthal equidistant projection as in the spike |
| `gt-cql` (ECQL) | Attribute filters on shapefile features | Plain Python filters |
| Getty TGN and other gazetteer services | Gazetteer lookups | Providers (Step 1b), recorded responses in CI |

## Datasets (from the `geo_ref_qc` resources, about 60 MB as shapefiles)

| Dataset | Version in Java | Licence | Decision |
|---|---|---|---|
| Natural Earth 10m land (`ne_10m_land`, 7 MB .shp) | 5.0.0 | Public domain | Download script, SHA-256 pinned, cached in a user data directory |
| Natural Earth 10m admin-0 countries (9 MB .shp) | 3.1.0 | Public domain | Same |
| Natural Earth 10m admin-1 states and provinces (22 MB .shp, 15 MB .dbf) | not recorded | Public domain | Same |
| World EEZ v11 merged with countries (`merged_countries_and_eez`, 6.5 MB) | v11 | CC-BY 4.0; Marine Regions asks that the product not be made available for download elsewhere | **Not packaged.** Downloaded from marineregions.org by the script or user-supplied; attribution in the documentation |
| GBIF country centroids (2.3 MB .dbf) | not recorded | To be confirmed | Download script; licence confirmed in Step 16a |

Decision: no dataset goes in the wheel, so the wheel stays small and dataset
licences are not mixed with the Apache-2.0 code. A data-fetch command
(Step 16a) downloads each dataset to `BDQ_QC_DATA` (default: the user data
directory), verifies the pinned SHA-256, and records dataset versions in
response comments. Spatial providers load data lazily, once per process, and
build the spatial index on first use. A Test that needs absent data returns
`EXTERNAL_PREREQUISITES_NOT_MET`. CI and the recorded-response tests use small
fixture geometries kept in the repository.

Open items for the maintainers: whether the Natural Earth versions in the Java
jar are the intended baseline (the validation data decide), and how to obtain
the NADCON grids reproducibly.
