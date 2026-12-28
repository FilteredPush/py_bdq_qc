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
