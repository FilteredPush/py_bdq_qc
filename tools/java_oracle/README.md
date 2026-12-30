# Java oracle for the NAME Tests (Step 10)

`NameOracle.java` runs the Java reference implementation (sci_name_qc, with the
shaded GBIF name parser) on JSON lines read from stdin and prints the recorded
outcome. It generated `tests/data/sciname_*_java_parity.jsonl`.

```sh
JAR=/path/to/sci_name_qc-<version>-executable.jar
mkdir -p out && javac -proc:none -cp "$JAR" -d out tools/java_oracle/NameOracle.java
echo '{"op": "ID", "args": ["urn:lsid:ipni.org:names:68749-2"]}' |
  java -cp "$JAR:out" NameOracle
```

Operations: `ID` (VALIDATION_SCIENTIFICNAMEID_COMPLETE, one argument), `POLY`
(VALIDATION_POLYNOMIAL_CONSISTENT, four arguments) and `PARSE` (the name-parser
fields the Polynomial Test consults: genus, specificEpithet, infraspecificEpithet,
uninomial, rank, or `UNPARSABLE`). Output rows are `{"op", "args", "java"}`.

`DumpParserPatterns.java` and `DumpParserTables.java` dump the name parser's regexes
and tables by reflection; `tools/gen_gbif_data.py` turns the dumps into
`src/bdq_qc/sciname/_gbif_data.py`. Run both dumpers with the same classpath as above and
see the docstring of the generator for the file arguments.

## SPACE Tests (Step 13a)

`SpaceOracle.java` runs the 16 `geo_ref_qc` SPACE Tests: one JSON object per line
`{"op": LABEL, "args": [...]}`, arguments in the Java signature order with parameters last.
Compile with `javac -proc:none -cp <geo_ref_qc executable jar> -d OUT SpaceOracle.java`, then
`python tools/gen_space_parity.py JAR OUT` rewrites `tests/data/space_java_parity.jsonl`.

## Country code and datum Tests (Step 13b)

`DatumOracle.java` runs the four Step 13b Tests in the same JSON-lines form as `SpaceOracle`
(for `AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT` the Java order is uncertainty, datum, latitude,
longitude, default datum). Compile it like `SpaceOracle`, then `python tools/gen_datum_parity.py
JAR OUT` rewrites `tests/data/datum_java_parity.jsonl` (the library logs to stdout; non-JSON
lines are ignored). `java -cp JAR:OUT DatumOracle dump` writes the `GEOUtil` EPSG tables, and
`python tools/gen_datum_data.py JAR OUT UnknownToWGS84Error.java` turns that and the datum-error grid into
`src/bdq_qc/data/*.json`.

## Country and state Tests (Step 15)

`CountryOracle.java` runs `AMENDMENT_COUNTRYCODE_STANDARDIZED` and the local lookups of Java's
`CountryLookup` (`NAMEFROMCODE`, `CODE2`, `DATAHUB`, `CODE2MATCHED`) and `NECOUNTRY` (the
Natural Earth admin-0 name filter). Compile it against the jar with `-proc:none`, then
`python tools/gen_country_parity.py JAR OUT` rewrites `tests/data/country_java_parity.jsonl`.
`python tools/gen_country_data.py` regenerates `src/bdq_qc/data/country_codes.json` and
`ne_admin0_names.json` from the Java sources and the jar's shapefile. The Getty TGN logic is not
run against Java (the service is remote); it is tested with a fake transport and a recorded
fixture.

## Verbatim Amendments (Step 14)

`VerbatimOracle.java` runs the three verbatim Amendments (arguments in the Java signature
order: depth and elevation take verbatim, maximum, minimum) and two `GEOUtil` helpers, `PARSE`
(`parseVerbatimLatLongToDecimalDegree`) and `SIMPLIFY` (`simplifyVerbatimCoordinate`). Run it
with `-Duser.language=en -Duser.country=US`: Java's `NumberFormat` groups thousands by
locale. `python tools/gen_verbatim_amendment_parity.py JAR OUT` rewrites
`tests/data/verbatim_amendment_java_parity.jsonl` (about 10 s; the Java regexes backtrack
badly on very long digit strings, so the cases keep them short).

## Spatial Tests (Step 16a)

`SpatialOracle.java` runs `VALIDATION_COORDINATESCOUNTRYCODE_CONSISTENT` (`COUNTRYCODE`),
`VALIDATION_COORDINATESSTATEPROVINCE_CONSISTENT` (`STATE`), `ISSUE_COORDINATES_CENTEROFCOUNTRY`
(`CENTER`), the land check (`NEARLAND`: longitude, latitude, invert, buffer) and
`GEOUtil.isPrimaryAloneKnown` (`KNOWNPRIMARY`), plus `TM` (the whole terrestrial/marine Test,
which asks the live WoRMS service and so is not in the stored data). Run it with
`-Duser.language=en`. Compile it against the jar with `-proc:none`, fetch the datasets with
`bdq-qc-data fetch`, then `python tools/gen_spatial_parity.py JAR OUT [DATA_DIR]` rewrites
`tests/data/spatial_java_parity.jsonl` (about 4 minutes).

## Coordinate Amendments (Step 16b)

`SpatialOracle.java` also runs `FROMCOORDINATES` (`AMENDMENT_COUNTRYCODE_FROM_COORDINATES`:
latitude, longitude, countryCode, sourceAuthority) and `TRANSPOSED`
(`AMENDMENT_COORDINATES_TRANSPOSED`), and the helpers `COUNTRYFORPOINT` (the alpha-3 code, `XZ` for the high seas, or null) and
`NEARCOUNTRY` (code, latitude, longitude, kilometres). `python tools/gen_coordinate_amendment_parity.py
JAR OUT [DATA_DIR]` rewrites `tests/data/coordinate_amendment_java_parity.jsonl` (24,791 rows,
about 22 minutes).

## Annotation Test (Step 17)

`AnnotationOracle.java` runs the helpers of `ISSUE_ANNOTATION_NOTEMPTY` (`ANNOSYS`, `QUERYABLE`, `TRIPLETS`,
`RECORD`, `COLLECT`) and `WEB`, the whole Test against an in-process HTTP server (routes, `{base}` placeholder).
Get the classpath with `mvn -o dependency:build-classpath -Dmdep.outputFile=CP.txt` in `rec_occur_qc`, compile with
`javac -proc:none -cp rec_occur_qc-JAR:$(cat CP.txt) -d ORACLE_DIR AnnotationOracle.java`, then
`python tools/gen_annotation_parity.py CLASSPATH ORACLE_DIR` rewrites `tests/data/annotation_java_parity.jsonl`
(196 cases; 12 are Java exceptions).
