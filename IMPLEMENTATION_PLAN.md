# BDQ Test implementation plan

Status: proposed, 2026-12-28. The framework is in place, but none of the 254
standard Tests (110 SingleRecord and 144 MultiRecord) is implemented yet.

## Executive overview

Build a reusable, standard-versioned Python library, not a line-by-line Java
translation and not a single-purpose validation application. A consumer should
be able to install the wheel, discover or select a Test by its BDQ label, pass
string-valued Darwin Core data or typed response collections with explicit
parameters, and receive a typed FFDQ response. The consumer should not need
Java, Maven, the sibling source
repositories, the validation CSV, or knowledge of Python module names.

The architecture has three layers with a one-way dependency direction:

1. **BDQ definitions and pinned fixtures** describe the contract and provide
   development-time verification data.
2. **`py_bdq_qc` (this library)** implements that contract, with deterministic
   domain logic and explicit, replaceable authority/data providers.
3. **Applications**, including a separate Python workbench, supply records,
   policies, orchestration, persistence, and presentation through the public
   API.

The Java libraries, `bdqtestrunner`, and Java workbench are development and
acceptance references, not runtime dependencies. Validation rows establish
conformance on standardized cases; the much larger Java-derived unit suite
protects edge behavior; real Darwin Core runs demonstrate that the library is
usable outside that synthetic harness. These are complementary kinds of
evidence, and no one of them substitutes for the others.

## 1. Goal and boundaries

Implement every Test in the current `bdqtest` term list in this repository,
with the same labels, GUIDs, version IRIs, resource types, arguments, defaults,
and responses as the standard. The SingleRecord starting inventory is:

| Domain | Java implementation used as a reference | Validations | Amendments | Issues | Measures | Tests | Validation rows |
|---|---|---:|---:|---:|---:|---:|---:|
| TIME | `event_date_qc` | 14 | 8 | 0 | 1 | 23 | 323 |
| NAME | `sci_name_qc` | 19 | 3 | 0 | 0 | 22 | 258 |
| SPACE | `geo_ref_qc` | 25 | 8 | 1 | 0 | 34 | 351 |
| OTHER | `rec_occur_qc` | 14 | 10 | 3 | 4 | 31 | 219 |
| **Total** | | **72** | **29** | **4** | **5** | **110** | **1151** |

The inventories in this section describe the current pinned inputs, not a
promise to freeze the standard forever. A later BDQ release requires an explicit baseline-update
step, not silent regeneration over hand-written code.

The RDF also contains 144 MultiRecord Measures, one QA and one QC Measure for
each of the 72 SingleRecord Validations. They are in scope, but are mechanical
applications of three rules rather than 144 independent algorithms:

| Pattern | Count | Result |
|---|---:|---|
| QA, all source responses `COMPLIANT` | 44 | `COMPLETE`, otherwise `NOT_COMPLETE` |
| QA, every source response `COMPLIANT` or status `INTERNAL_PREREQUISITES_NOT_MET` | 28 | `COMPLETE`, otherwise `NOT_COMPLETE` |
| QC, count source responses whose result is `COMPLIANT` | 72 | Integer count |

Thus the full inventory is 254 Tests: 72 Validations, 29 Amendments, 4 Issues,
and 149 Measures (5 SingleRecord and 144 MultiRecord).

Java-only supplementary Tests outside this 254-Test inventory are outside the
initial scope. Their utility and edge-case tests are still useful when they
exercise shared code. A graphical application, use-case editing, and a general
Darwin Core data-quality workbench are outside this repository.

**Workbench boundary:** a separate project, tentatively `py_bdq_workbench`,
should consume `py-bdq-qc` through its public registry and execution APIs. It
should own Darwin Core archive/data-package ingestion, relational views,
use-case policies, amendment phases, scheduling, and reports. This repository
should not grow those features. The existing Java `bdq_workbench` is the
real-world execution and reporting reference for that downstream project.

This is an architectural judgment, not just a repository-layout preference.
A Test library has a narrow contract: string record values and explicit
parameters in, one specified response out. A workbench has broader and less
stable contracts: file formats, relational joins, policy interpretation,
execution ordering, retries/concurrency, presentation, and potentially a UI.
Combining them would couple releases and make geospatial, archive, spreadsheet,
and UI dependencies look like requirements of the Tests themselves. Keeping
one-Test execution here and policy orchestration downstream also makes it
possible to verify a Test without first debugging a data pipeline.

The alternative is reasonable only if the immediate goal is a single
application rather than a reusable implementation library. In that case a
monorepo could still preserve separate distributions and dependency
boundaries. Regardless of repository layout, `py_bdq_workbench` must depend on
`py_bdq_qc`, never the reverse, and real Test behavior must not be reimplemented
in the workbench.

The QA and QC MultiRecord Measures therefore belong in this library. Like the
response-counting Measures in `rec_occur_qc`, they consume Test response objects,
not raw Darwin Core records. A small generic aggregation engine and 144
RDF-derived metadata registrations are sufficient; do not write 144 separate
algorithms. The calling application remains responsible for running the source
Validations, grouping their responses by source Test, reducing any expanded
relational evaluations to one record-level response per record, and choosing
pre- or post-amendment responses. The library evaluates that supplied response
collection and does not need dataset ingestion or policy orchestration.

### 1.1 Public library contract

Step 1 must turn the current framework into a deliberately small public API
before domain implementations accumulate. The target contract has six parts:

- **Discovery:** domain registries for predictable imports and `bdq.tests`
  entry-point discovery for applications that want all installed providers.
  Third-party distributions can publish additional registries without editing
  this project. Duplicate labels must fail clearly rather than select an
  implementation by import order.
- **Metadata:** public access to each Test's label, GUID, version IRI, kind,
  resource type, specification, information elements, Arguments, and defaults.
  Frameworks should not inspect decorators, private dictionaries, or generated
  source files.
- **Execution:** a documented operation conceptually equivalent to
  `run_test(label, record, parameters=..., context=...) -> DQResponse` for a
  SingleRecord Test and a resource-type-aware equivalent accepting a typed
  response collection for a MultiRecord Measure. It selects the registered
  implementation, binds only the terms or aggregated responses declared in the
  RDF, leaves its input unchanged, and returns the specified response.
  Directly decorated functions remain useful for focused unit tests, but the
  facade is the stable integration point for other libraries.
- **Response aggregation:** MultiRecord Measures accept an iterable of typed
  record-level `DQResponse` objects for the one upstream Validation identified
  by `bdqffdq:aggregatesResponsesFrom`. The API defines how that association
  and record identity are represented and validates mismatched input; a caller
  supplying mixed responses must use a typed envelope carrying source Test and
  record identity rather than relying on list position. QA Measures return
  `DQResponse[CompletenessValue]`; QC Measures return an integer numerical
  response. The four SingleRecord response-counting Measures likewise consume
  response objects identified by Test GUID, not their string serialization.
- **Execution context:** an explicit, reusable object owning authority
  clients, local vocabularies/geometries, HTTP policy, and caches. Tests must
  not construct clients, read global configuration, or load large datasets on
  every record. Context propagation must not rely on mutable module singletons
  or ambient context variables; the exact mechanism is an API design task in
  Step 1 and needs an external-consumer test.
- **Introspection and export:** typed signatures and RDF metadata export remain
  available to frameworks, but neither Jinja generation nor rdflib processing
  is required just to execute an already installed Test.

Expected data problems produce BDQ prerequisite or result states, not Python
exceptions. Service outages produce the specified external-prerequisite
state. Exceptions remain appropriate for programmer errors, invalid library
configuration, and defects; batch runners may isolate those exceptions, but
must not turn them into plausible scientific results.

### 1.2 Compatibility, dependencies, and operational behavior

Compatibility has two independent versions:

- the **package/API version**, semantic-versioned, covering Python API and
  behavior; and
- the **BDQ baseline version**, exposed in machine-readable provenance and in
  every Test's GUID/version metadata.

A dependency upgrade must not silently move a Test to a newer BDQ definition.
Baseline changes follow Section 7 and are called out in release notes. Public
API additions should be backward compatible within a major package version;
removals or signature changes require a deprecation and migration path.

Keep the installation core small. Large GIS libraries and redistributable
spatial datasets should be behind a documented extra such as `geo`, with lazy
imports and actionable errors when an optional component is absent. Provider
interfaces should let consumers substitute an organization-local service or
dataset without monkey-patching Test code. Package data needs explicit
licenses and versions just like code dependencies.

Given the same record or response collection, parameters, BDQ baseline, and
provider responses, a Test is deterministic. Aggregation results do not depend
on response iteration order. Locale, host timezone, wall-clock time, global
caches, and thread scheduling must not change its answer. Provider clients and caches may
be shared across calls only through the execution context and must document
their thread-safety. Concurrency and amendment ordering belong to the calling
application; individual Tests must be safe to embed in either synchronous or
concurrent runners.

Documentation needs a minimal third-party example, a service-configuration
guide, an authority/data-version matrix, and a clear statement of which Tests
need network or optional data. Logs must not leak complete occurrence records
or credentials. Only the terms required by an authority query should leave the
process, and consumers must be able to choose offline/local providers.

## 2. Authorities and interpretation rules

Use the following order of authority when implementing a Test:

1. Its current bdqffdq RDF term, expected response, information elements,
   Arguments, defaults, and resource type in `bdqtest.ttl`.
2. The expected status and result in `TG2_test_validation_data.csv`.
3. Java implementation behavior and Java unit tests, as a compatibility and
   edge-case reference.
4. General Python library behavior or convenience, which must never override
   the first three.

Do not copy a Java bug merely to make outputs agree. If RDF, validation data,
and Java disagree, stop that Test at a documented discrepancy, identify the
BDQ issue and term version involved, and obtain a decision before marking it
complete. Never change a validation-data expectation to match an
implementation.

Additional invariants:

- Every Darwin Core input is a string, an empty string, or Python `None`
  (Python's null value). Parsing belongs inside Tests and helpers. Do not
  replace this public interface with typed Darwin Core inputs. Aggregated Test
  responses are a separate input kind and remain typed response objects, never
  string-encoded Darwin Core values.
- Exactly one shared predicate, with complementary `bdqval:Empty` and
  `bdqval:NotEmpty` operations, defines empty-value semantics across all
  domains. Under the BDQ contract, `None` and `""` are Empty and any other
  supplied string is NotEmpty. In particular, string literals such as
  `"none"`, `"null"`, `"None"`, and `"NULL"` are ordinary NotEmpty values;
  never convert them to Python `None`. Do not use Python truthiness or a
  domain-specific null-like-string list in place of this predicate.
- Preserve leading/trailing whitespace, case, non-printing characters, empty
  strings, and malformed values until the specification says to normalize
  them.
- `AMENDED` and `FILLED_IN` values are mappings of complete prefixed terms to
  string values. JSON object key order is not significant.
- Compare status and result, not free-text comments. Retain useful comments
  for diagnostics, but do not make Java comment wording a compatibility
  requirement.
- A service failure is not the same as a negative scientific result. Return
  `EXTERNAL_PREREQUISITES_NOT_MET` where the specification requires it.
- Generated stubs are scratch scaffolding. Implementations and their metadata
  live in reviewed, hand-written modules and are registered explicitly.

### 2.1 Layering: reusable algorithms and the BDQ API

Many Java implementations separate a generic evaluation layer from the
annotated BDQ Test layer. The lower layer often contains most of the algorithm
and the richest unit tests, while the annotated method mainly translates the
standard signature and constructs the FFDQ response. This division is not
consistent across the Java libraries, so Python should not reproduce it
mechanically.

Decide the layering for each small group of related Tests during implementation:

- Put parsing, normalization, comparison, and other genuinely reusable logic in
  focused helpers when more than one Test uses it or its behavior deserves
  independent unit tests.
- Keep Test-specific prerequisite checks, term bindings, defaults, response
  states, amendment payloads, and metadata in the decorated BDQ API layer.
- Do not introduce a generic framework or abstract service hierarchy merely to
  mirror Java class structure, and do not expose helper functions as additional
  public library API without a compatibility commitment.
- Record the chosen boundary and its rationale in the coverage manifest. Shared
  helper changes require the same regression gates as Test changes.

For every scoped group, inspect both Java layers and both sets of tests. Search
for calls from the annotated method into generic evaluation methods, then
follow those methods to their own test classes. The Java-case manifest must
identify whether a case targets a helper, the BDQ API, or both. Rich lower-layer
cases should be retained at the helper level and, where they expose important
term binding, prerequisite, response-state, or amendment behavior, adapted into
additional BDQ API tests. A thin annotated Java method is a reason to look
deeper, not a reason to conclude that a Test has little behavior to verify.

## 3. Complementary levels of verification

SingleRecord implementation steps use the first three levels. MultiRecord
Measures use the Java-derived unit cases and the dedicated internal response
collection tests in Section 3.5; they have no rows in the SingleRecord
validation CSV and do not require `bdqtestrunner` or Java execution. The fourth
level is a downstream acceptance track in the separate workbench project and is
not a prerequisite for proving the generic MultiRecord algorithms.

### 3.1 Broad Python unit tests derived from Java

The BDQ validation rows are necessary but not sufficient. Port the much wider
set of Java unit cases into deterministic pytest tests. A Java `@Test` often
contains many independent assertions; split those assertions into explicit
Python cases rather than counting one ported method as one case.

Create two traceability artifacts in Step 0:

- `tests/manifests/test_coverage.csv`: one row per BDQ Test, with label, BDQ
  issue, GUID, version IRI, resource type, upstream Test for a MultiRecord
  Measure, domain, plan step, Python module/function, Java implementation class
  or behavioral reference, validation-row count, and implementation status.
- `tests/manifests/java_case_manifest.csv`: one row per Java test case or
  assertion group, with Java file/method, case identifier, related BDQ label or
  helper, Python test node/case ID, and status `ported`, `adapted`, or
  `excluded`. Every adaptation or exclusion needs a reason. Live-service cases
  should normally be **adapted** to recorded responses, not excluded.

Use pytest case IDs such as
`DwCOtherDateDQTestDefinitions.testValidationDateidentifiedStandard.case-03`.
This makes coverage reviewable and prevents silently dropping awkward Java
cases. Add edge cases revealed by the RDF or validation data even when Java
has no corresponding test; the Java suite is not exhaustive.

Relevant Java test inventories are starting points, not coverage targets:

- TIME: 120 `@Test` methods across `DateUtilsTest`, `DwcEventDQTest`,
  `DwCEventDQTestDefinitions`, `DwCOtherDateDQTest`,
  `DwCOtherDateDQTestDefinitions`, `LocalDateIntervalTest`, and
  `NumberUtilsTest` under `event_date_qc/src/test/java/`. Resources include
  `DateReferenceSetCol1.txt`, `date_example_data.csv`, and `example_dates.csv`.
- NAME: `TestDwCSciNameDQ` (22 methods), `DwCSciNameDQ_IT` (18),
  `DwCSciNameDQ_COL_IT` (16), the `edu.harvard.mcz.nametools` comparator tests,
  and service tests under `sci_name_qc/src/test/java/`. Convert integration
  examples to offline fixtures; `TestServiceResilience` provides a useful
  local-server model.
- SPACE: `DwCGeoRefDQDefinitionsTest` (28), `DwCGeoRefDQDefinitionsIT` (13),
  geometry/CRS/shapefile tests, `RemoteServiceClientTest`, and Getty lookup
  tests under `geo_ref_qc/src/test/java/`. The definitions suite itself notes
  missing datum-standard coverage, so add cases from the specification.
- OTHER: `DwCMetadataDQTest` (49) under `rec_occur_qc/src/test/java/`, including
  extensive license forms, vocabulary alternatives, response-list Measures,
  and local annotation HTTP fixtures.
- MultiRecord aggregation: use Java workbench's `BuiltInMeasureSpec`,
  `ParallelPhaseExecutionServiceTest`, and `AmendmentAndMeasureRegressionTest`
  as sources of edge-case ideas and record-versus-evaluation semantics. Current
  `rec_occur_qc` provides the response-taking SingleRecord Measure analogue;
  the Java MultiRecord aggregation behavior itself is synthesized in
  `bdq_workbench`. Python correctness tests remain internal and need not run
  either Java component.

Default tests must not depend on live services. Use small recorded JSON,
XML, RDF, HTTP, vocabulary, and geometry fixtures. Put opt-in live tests behind
a marker such as `live` and never use their availability to hide a missing
offline case.

### 3.2 Python validation-data gate

Run the same pinned `TG2_test_validation_data.csv` through `bdq-run`. Each step
has a scoped row target and a cumulative target below. For all previously
implemented Tests, the expected outcome is `pass`; `fail`, `error`,
`unimplemented`, and `unsupported` are regressions. Rows for later steps may
remain `unimplemented` until the final step.

Step 1 adds repeatable label selection and file output, for example:

```sh
.venv/bin/bdq-run tests/data/TG2_test_validation_data.csv \
  --label VALIDATION_MONTH_STANDARD \
  --output /tmp/python-month.jsonl
```

Also run the complete CSV after every step to detect cross-domain and shared
helper regressions. Compare results by `dataID` and `Label` (with `LineNumber`
as a diagnostic), not by output order.

### 3.3 Java bdqtestrunner differential gate

`bdqtestrunner` supplies the reference execution of the Java implementations
against the validation data. Use the same CSV bytes, authority parameters, and
BDQ baseline for Java and Python. Its default classes are
`DwCMetadataDQDefaults`, `DwCGeoRefDQDefaults`, `DwCEventDQDefaults`,
`DwCOtherDateDQDefaults`, and `DwCSciNameDQDefaults`.

A full reference run has this form:

```sh
java -jar "$BDQTESTRUNNER_JAR" \
  -i "$BDQ_VALIDATION_CSV" -o /tmp/bdq-java-all.txt
```

For a step, pass its comma-separated BDQ issue numbers with `-g` and,
where useful, its domain classes with `-c`. Do not use the older
`generation/*_tests.csv` inventories as the validation-data source.

Step 0 establishes a baseline in which every reference row runs and the Java
results agree with the validation data. In each implementation step:

1. Run the scoped Java reference rows.
2. Run those same rows in Python.
3. Assert both against the CSV expectations.
4. Compare normalized Java and Python status/result pairs, parsing amendment
   JSON structurally and numbers according to the Test specification.
5. Treat a Java/Python disagreement as a defect or a documented upstream
   discrepancy, never as something to average away.

Keep Java output as a CI or release artifact. If its text output is cumbersome
to consume, add a small comparison tool in this repository; do not modify the
Java runner just to support Python.

### 3.4 Real Darwin Core records through a separate workbench

Validation rows are synthetic and do not exercise complete records, repeated
values, relational inputs, amendment ordering, or reporting. The downstream
`py_bdq_workbench` project should therefore compare itself with Java
`bdq_workbench` using real records. See Section 8. That acceptance work must
use the public API of this project; it must not require importing private Test
modules or duplicating Test logic. It is an application integration check, not
a required Java differential harness for the MultiRecord unit algorithms.

### 3.5 Small internal MultiRecord unit-test component

Test MultiRecord Measures entirely inside this repository with pytest and a
small response factory. No Darwin Core ingestion, network service, Java
runtime, `bdqtestrunner`, or workbench is involved.

For each generic rule, construct synthetic response collections covering empty
input, all compliant, mixed compliant/non-compliant, internal and external
prerequisites not met, null or malformed responses, and different iteration
orders. Assert `COMPLETE` versus `NOT_COMPLETE` and exact QC integer counts.
Add explicit cases for duplicate record responses, source-Test mismatches,
wrong resource types, and invalid mixed response collections. Define empty-set
behavior from the specification and review it explicitly rather than relying
accidentally on Python's `all([])` behavior.

A separate registration test reads the pinned RDF during development and
checks all 144 labels, GUIDs, versions, rule variants, and upstream links: 44
strict QA, 28 QA allowing internal prerequisites, and 72 QC, with one QA/QC pair
for each of the 72 source Validations. These registration checks complement,
rather than multiply, the focused tests of the three generic algorithms.

## 4. Reproducibility and external data

Step 0 pins the following in a provenance file:

- `bdqtest.ttl` source URL/release/commit and SHA-256.
- Validation CSV source URL/release/commit and SHA-256.
- `bdqtestrunner` jar version, commit, and SHA-256, plus Java version.
- The four Java implementation versions/commits used to build that jar.
- Authority and geographic dataset versions, endpoints, and retrieval dates.
- The real-world workbench datasets and use-case definitions used downstream.

Either vendor small fixtures with their provenance or provide a checked
download script that verifies the recorded hashes. Keep generated reports and
large downloaded data out of source control.

Use dependency-injected service interfaces for taxonomic authorities,
vocabularies, Getty TGN, annotations, and any remote gazetteer. Unit and
validation CI uses recorded or local providers. Production providers can use
HTTP, but must have explicit timeouts, bounded retries, caching rules, and
service-unavailable responses. Record request/response pairs rather than
unbounded live API snapshots. In particular, distinguish a moving authority
such as `CatalogOfLife:Latest` from a pinned ChecklistBank dataset; a changed
answer may require a new fixture baseline rather than a code fix.

Geographic comparisons need pinned Natural Earth/admin/land/EEZ/centroid data,
CRS definitions, and transformation versions. Record data licenses and package
only data that can be redistributed. Specify numeric and geometric tolerances
per case; do not introduce a global tolerance that hides boundary errors.

## 5. Required gate for every implementation step

A step is complete only when all of the following are true:

- [ ] Every scoped label is implemented once, registered in the correct domain
      registry, and reconciled with the RDF GUID, version, kind, arguments,
      defaults, and expected response.
- [ ] The coverage manifest accounts for every scoped Test and every relevant
      Java unit case. No unexplained `excluded` entries remain.
- [ ] The implementation records its helper/BDQ API layering decision. Both the
      annotated Java Test methods and their underlying evaluation methods and
      tests have been inspected. Important lower-layer cases are represented at
      the appropriate Python helper and/or BDQ API level.
- [ ] New unit tests cover successful results, empty/missing inputs, malformed
      inputs, internal and external prerequisites, parameter defaults and
      overrides, and amendment no-op behavior where applicable. All Darwin Core
      empty checks use the single shared predicate, including NotEmpty tests
      for null-like string literals.
- [ ] For scoped SingleRecord Tests, scoped and cumulative validation-data
      targets pass in Python.
- [ ] For scoped SingleRecord Tests, the Java reference run passes and
      normalized Java/Python results agree. Any external-data difference is
      resolved or documented as a baseline change.
- [ ] For scoped MultiRecord Measures, the internal synthetic-response matrix
      and all 144 RDF registration checks pass. No Java differential run is
      required.
- [ ] The full unit and applicable validation suites show no regression in
      earlier steps.
- [ ] Offline tests pass without network access; live tests, if any, are
      separately marked and are not the only coverage.
- [ ] `ruff check .`, `ruff format --check .`, `mypy`, `pytest`, and the wheel
      build pass locally and on the supported Python matrix.
- [ ] README and API documentation describe new dependencies, data
      requirements, service behavior, and public entry points.
- [ ] The step's manifest and verification evidence are reviewed together with
      the implementation. A step is not marked complete from test counts
      alone.

## 6. Stepwise implementation

Steps 2-17 partition all 110 SingleRecord Tests and all 1151 validation rows.
Step 18 adds the 144 MultiRecord Measures without inventing validation CSV rows.
These counts are acceptance checks for the manifest as well as progress
indicators; the full inventory after Step 18 is 254 Tests.

### Step 0 — Pin baselines and build the coverage ledger

**Work**

- Pin the RDF, validation CSV, Java runner, Java libraries, and service/data
  versions described in Section 4. Verify that the RDF contains exactly 110
  SingleRecord Tests and 144 MultiRecord Measures. Generate the 110 SingleRecord
  stubs and inventory the 144 MultiRecord metadata registrations directly from
  RDF; correct generation of their response-typed signatures is Step 1 work.
- Create both manifests and a consistency test asserting 254 unique labels
  (110 SingleRecord and 144 MultiRecord), 1151 SingleRecord validation rows,
  one domain and one plan step per Test, no duplicate GUIDs, no unassigned Test,
  and exactly one upstream Validation for each MultiRecord Measure.
- Inventory Java `@Test` methods and their assertion groups in both annotated
  BDQ classes and underlying generic evaluation/helper classes. Trace calls
  between those layers and record relevant helper tests even when they also
  support supplementary Java-only Tests. Do not inventory only the annotated
  class named by `bdqtestrunner`.
- Run Java `bdqtestrunner` over all 1151 rows and preserve its output. Resolve
  runner/environment failures before writing Python Tests.
- Add a normalized comparison utility for Java output, Python JSONL, and the
  CSV expectations.

**Gate:** all 254 Tests assigned, including all 144 upstream aggregation links;
1151 SingleRecord Java reference rows accounted for; zero unexplained Java
failures; no Python Tests implemented yet.

### Step 1 — Establish the supported library API and shared test infrastructure

**Work**

- Implement and document the discovery, metadata, execution, and execution
  context contract in Section 1.1. Publish a minimal example that imports only
  supported API names, invokes a Test with string data, injects a fake
  provider, and examines a typed response. Run that example against the
  installed wheel in a clean environment.
- Add label filtering, output files, scoped/cumulative summaries, and stable
  machine-readable diagnostics to `bdq-run`, retaining per-row failure
  isolation. Keep this CLI explicitly validation-oriented; it is not a
  general Darwin Core workbench.
- Add `CompletenessValue`, typed response-collection inputs, strict numeric
  helpers, and canonical response comparison used by tests. Implement the one
  shared `bdqval:Empty`/`bdqval:NotEmpty` predicate from Section 2 and use it in
  every domain; add no alternative null-like-string predicates. Add
  response-list parsing only as an adapter between validation-data text and the
  four SingleRecord counting Measures; it is not the public runtime model.
  Shared FFDQ code must remain independent of any one domain implementation.
- Extend metadata, stub generation, and RDF round-trip export to preserve
  `bdqffdq:aggregatesResponsesFrom` and MultiRecord response-typed signatures.
  Generate a pinned, reviewable registration table for the 144 mechanical
  Measures from RDF, with recognized rule identifiers and upstream GUIDs. Do
  not make RDF parsing a runtime dependency of the installed implementations.
- Add HTTP fixture support and authority-provider interfaces without selecting
  a global mutable service singleton. Specify configuration errors, service
  failures, cache ownership, and thread-safety in the API documentation.
- Decide and document dependencies for HTTP, date parsing, and spatial work.
  Keep optional heavyweight spatial dependencies isolated until Step 13, and
  test that importing and using non-spatial Tests does not require them.
- Expose package and BDQ baseline versions and write the initial public API,
  compatibility, and deprecation policy. Review this API before Step 2,
  because changing it after 254 implementations and downstream consumers
  exist would be substantially more expensive.

**Java-derived tests:** response-list parser tests from `bdqtestrunner`,
`NumberUtilsTest` cases that are domain-independent, empty/sentinel handling,
malformed CSV/response cases, and service timeout/retry/cache cases modeled on
Java local-server tests. Include a single predicate matrix asserting that
`None` and `""` are Empty and that `"none"`, `"null"`, `"None"`, `"NULL"`,
whitespace, `"0"`, and non-printing strings are NotEmpty unless the standard
specification explicitly distinguishes those values in a later Test operation.

**Gate:** the external-consumer SingleRecord and response-collection examples
work without Java or private imports; existing 21 framework tests plus new
infrastructure/API contract tests pass; 0/254 Tests and 0/1151 SingleRecord
validation rows claimed complete.

### Step 2 — OTHER: empty-value validations and simple Issues

**Tests (7; 51 rows; cumulative 7 Tests, 51 rows)**

- `ISSUE_DATAGENERALIZATIONS_NOTEMPTY`
- `ISSUE_ESTABLISHMENTMEANS_NOTEMPTY`
- `VALIDATION_OCCURRENCEID_NOTEMPTY`
- `VALIDATION_BASISOFRECORD_NOTEMPTY`
- `VALIDATION_LICENSE_NOTEMPTY`
- `VALIDATION_DCTYPE_NOTEMPTY`
- `VALIDATION_OCCURRENCESTATUS_NOTEMPTY`

**Implementation and Java-derived tests:** use the shared predicate from Step 1,
not Python truthiness or a metadata-local empty implementation. Port the
corresponding cases from `DwCMetadataDQTest`, including `None`, empty,
whitespace, non-printing, ordinary, and punctuation/numeric-looking strings.
Add the literal strings `"none"`, `"null"`, `"None"`, and `"NULL"` as NotEmpty
cases. Verify that Issues return `POTENTIAL_ISSUE`/`NOT_ISSUE`, not validation
compliance values.

### Step 3 — OTHER: controlled vocabularies and their Amendments

**Tests (18; 139 rows; cumulative 25 Tests, 190 rows)**

Implement these validation/amendment pairs:

- `VALIDATION_BASISOFRECORD_STANDARD` / `AMENDMENT_BASISOFRECORD_STANDARDIZED`
- `VALIDATION_DCTYPE_STANDARD` / `AMENDMENT_DCTYPE_STANDARDIZED`
- `VALIDATION_DEGREEOFESTABLISHMENT_STANDARD` /
  `AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED`
- `VALIDATION_ESTABLISHMENTMEANS_STANDARD` /
  `AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED`
- `VALIDATION_LICENSE_STANDARD` / `AMENDMENT_LICENSE_STANDARDIZED`
- `VALIDATION_OCCURRENCESTATUS_STANDARD` /
  `AMENDMENT_OCCURRENCESTATUS_STANDARDIZED`
- `VALIDATION_PATHWAY_STANDARD` / `AMENDMENT_PATHWAY_STANDARDIZED`
- `VALIDATION_SEX_STANDARD` / `AMENDMENT_SEX_STANDARDIZED`
- `VALIDATION_TYPESTATUS_STANDARD` / `AMENDMENT_TYPESTATUS_STANDARDIZED`

**Implementation and Java-derived tests:** build a common vocabulary resolver
with exact, alternate-label, case/whitespace, ambiguity, no-match, and
unavailable-authority behavior. Use local versioned vocabularies where the
standard defines them and a GBIF vocabulary provider where required. Port all
core cases from `DwCMetadataDQTest`, especially Creative Commons URL variants,
language/deed/legalcode paths, malformed URLs, local `dc:type` literals,
occurrence-status alternatives, and amendment `NOT_AMENDED` versus `AMENDED`
results. Test that each amendment changes only its specified terms.

### Step 4 — OTHER: conditional default and response-counting Measures

**Tests (5; 21 rows; cumulative 30 Tests, 211 rows)**

- `AMENDMENT_OCCURRENCESTATUS_ASSUMEDDEFAULT`
- `MEASURE_AMENDMENTS_PROPOSED`
- `MEASURE_VALIDATIONTESTS_COMPLIANT`
- `MEASURE_VALIDATIONTESTS_NOTCOMPLIANT`
- `MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET`

**Implementation and Java-derived tests:** port the conditional
`individualCount`/`organismQuantity` cases and all Measure cases in
`DwCMetadataDQTest`. Cover duplicate responses, repeated GUID rejection,
malformed response lists, no Tests run, empty results, every result state,
amendment JSON containing quotes, and exact integer outputs. The Measures act
on simulated responses identified by Test GUID, not on arbitrary strings.

**Downstream milestone:** in the separate workbench project, add offline OTHER
records exercising vocabulary amendments and post-amendment Measures, with
Java workbench output as reference. `ISSUE_ANNOTATION_NOTEMPTY` remains Step
17, so this is not yet full-domain completion.

### Step 5 — TIME: parsing kernel, presence, and atomic ranges

**Tests (9; 130 rows; cumulative 39 Tests, 341 rows)**

- `VALIDATION_EVENTDATE_NOTEMPTY`
- `VALIDATION_YEAR_NOTEMPTY`
- `VALIDATION_EVENTTEMPORAL_NOTEMPTY`
- `VALIDATION_DAY_INRANGE`
- `VALIDATION_DAY_STANDARD`
- `VALIDATION_MONTH_STANDARD`
- `VALIDATION_YEAR_INRANGE`
- `VALIDATION_STARTDAYOFYEAR_INRANGE`
- `VALIDATION_ENDDAYOFYEAR_INRANGE`

**Implementation and Java-derived tests:** establish strict numeric/date
primitives and interval representations before the Test methods. Port the
relevant `NumberUtilsTest`, `DateUtilsTest`, `LocalDateIntervalTest`,
`DwcEventDQTest`, and `DwCEventDQTestDefinitions` cases: integers versus
decimals/scientific notation, signs, whitespace, invalid calendar dates, leap
years, Roman/numeric months, day/month transposition inputs, day-of-year
bounds, `None`/empty/non-printing values, null-like string literals, and
multiple event temporal fields. Do not let permissive Python parsing silently
repair values the specification
rejects.

### Step 6 — TIME: day and month Amendments

**Tests (2; 12 rows; cumulative 41 Tests, 353 rows)**

- `AMENDMENT_DAY_STANDARDIZED`
- `AMENDMENT_MONTH_STANDARDIZED`

**Implementation and Java-derived tests:** port all corresponding definition
and implementation cases. Include ambiguous values, out-of-range values,
already standard values, valid transpositions, leap-day contexts, and empty
results. Assert the exact changed-term mapping and preservation of unrelated
input terms.

### Step 7 — TIME: eventDate interpretation, range, standardization, and duration

**Tests (4; 54 rows; cumulative 45 Tests, 407 rows)**

- `VALIDATION_EVENTDATE_STANDARD`
- `VALIDATION_EVENTDATE_INRANGE`
- `AMENDMENT_EVENTDATE_STANDARDIZED`
- `MEASURE_EVENTDATE_DURATIONINSECONDS`

**Implementation and Java-derived tests:** port the ISO date/time, partial
precision, interval, timezone, discontinuity, and duration cases from
`DateUtilsTest`, `LocalDateIntervalTest`, `DwcEventDQTest`, and
`DwCEventDQTestDefinitions`. Include open/closed interval behavior where the
RDF permits it, reversed intervals, leap days, timestamps, years, year-months,
and invalid dates. Match specified parameter defaults for earliest/latest
valid dates. Keep leap-second behavior explicit rather than inheriting an
unexamined library convention.

### Step 8 — TIME: construct eventDate and event fields

**Tests (4; 49 rows; cumulative 49 Tests, 456 rows)**

- `AMENDMENT_EVENTDATE_FROM_VERBATIM`
- `AMENDMENT_EVENTDATE_FROM_YEARMONTHDAY`
- `AMENDMENT_EVENTDATE_FROM_YEARSTARTDAYOFYEARENDDAYOFYEAR`
- `AMENDMENT_EVENT_FROM_EVENTDATE`

**Implementation and Java-derived tests:** port the verbatim-date pattern
resources and construction/consistency cases from `DateUtilsTest`,
`DwcEventDQTest`, and `DwCEventDQTestDefinitions`. Cover ambiguous versus
unambiguous dates, two-digit years, partial precision, inconsistent atomic
fields, existing target values, invalid/reversed intervals, leap-day
construction, and the exact `FILLED_IN`/`AMENDED`/`NOT_AMENDED` distinction.

### Step 9 — TIME: cross-field consistency and other dates

**Tests (4; 78 rows; cumulative 53 Tests, 534 rows)**

- `VALIDATION_EVENT_CONSISTENT`
- `VALIDATION_DATEIDENTIFIED_INRANGE`
- `VALIDATION_DATEIDENTIFIED_STANDARD`
- `AMENDMENT_DATEIDENTIFIED_STANDARDIZED`

**Implementation and Java-derived tests:** port the event consistency cases and
all `DwCOtherDateDQTest`/`DwCOtherDateDQTestDefinitions` cases, including the
defaulted range parameters and `includeEventDate`. Cover partial dates on both
sides of a comparison, interval overlap/order, future/latest bounds, malformed
dateIdentified values, and existing atomic event fields. Reuse the same
interval algebra rather than adding a second comparison implementation.

**Downstream milestone:** run a pinned Darwin Core dataset containing event
intervals, verbatim dates, and identification history through Java workbench
and the separate Python workbench consumer. Compare pre-/post-amendment
responses by record/Test/phase. This completes the 23 core SingleRecord TIME
Tests; their associated MultiRecord Measures are registered in Step 18.

### Step 10 — NAME: local presence, identifier, and polynomial logic

**Tests (9; 79 rows; cumulative 62 Tests, 613 rows)**

- `VALIDATION_SCIENTIFICNAME_NOTEMPTY`
- `VALIDATION_TAXON_NOTEMPTY`
- `VALIDATION_SCIENTIFICNAMEID_NOTEMPTY`
- `VALIDATION_TAXONRANK_NOTEMPTY`
- `VALIDATION_KINGDOM_NOTEMPTY`
- `VALIDATION_SCIENTIFICNAMEAUTHORSHIP_NOTEMPTY`
- `VALIDATION_NAMEPUBLISHEDINYEAR_NOTEMPTY`
- `VALIDATION_SCIENTIFICNAMEID_COMPLETE`
- `VALIDATION_POLYNOMIAL_CONSISTENT`

**Implementation and Java-derived tests:** port all corresponding
`TestDwCSciNameDQ` cases and relevant name-parser/comparator cases from
`edu.harvard.mcz.nametools`. Include LSID/URN/HTTP identifier forms, missing
components, whitespace and case, uninomials/binomials/trinomials, hybrid and
infraspecific markers, authorship placement, rank-specific expectations, and
parser failure. Keep authority calls out of this step except where the RDF
explicitly makes the name parser an external prerequisite.

### Step 11 — NAME: rank standardization and higher-taxon lookup

**Tests (8; 87 rows; cumulative 70 Tests, 700 rows)**

- `VALIDATION_TAXONRANK_STANDARD`
- `AMENDMENT_TAXONRANK_STANDARDIZED`
- `VALIDATION_KINGDOM_FOUND`
- `VALIDATION_PHYLUM_FOUND`
- `VALIDATION_CLASS_FOUND`
- `VALIDATION_ORDER_FOUND`
- `VALIDATION_FAMILY_FOUND`
- `VALIDATION_GENUS_FOUND`

**Implementation and Java-derived tests:** implement the authority client and
rank normalization together. Port local rank cases from `TestDwCSciNameDQ` and
adapt lookup examples from `DwCSciNameDQ_IT`, `DwCSciNameDQ_COL_IT`, and
service tests to versioned offline responses. Cover exact/alternate rank
labels, unknown ranks, synonyms, homonyms, duplicate results, wrong-rank
matches, empty higher taxa, source-authority overrides, timeouts, malformed
responses, and unavailable authorities. Do not extend the core scope to tribe,
subtribe, or superfamily merely because Java has supplementary methods.

### Step 12 — NAME: scientific-name resolution, classification, and Amendments

**Tests (5; 92 rows; cumulative 75 Tests, 792 rows)**

- `VALIDATION_SCIENTIFICNAME_FOUND`
- `VALIDATION_TAXON_UNAMBIGUOUS`
- `VALIDATION_CLASSIFICATION_CONSISTENT`
- `AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON`
- `AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID`

**Implementation and Java-derived tests:** port the difficult-name,
authorship-comparison, synonym, accepted-name, homonym, ambiguity,
classification-mismatch, and identifier-mapping examples from the NAME unit
and integration suites into offline cases. Exercise both classification
method overloads' semantics through the RDF-defined signature, replacement
policies, pre-existing identifiers, and partial taxon fields. Verify amendment
JSON exactly and distinguish no match, multiple matches, and service failure.

**Downstream milestone:** execute real records containing synonyms, ambiguous
names, higher classification, and existing identifiers in the separate
workbench project. Use a controlled authority fixture for the normal gate and
report live-authority parity separately. This completes the 22 core
SingleRecord NAME Tests; their associated MultiRecord Measures are registered
in Step 18.

### Step 13 — SPACE: scalar rules, country codes, and datum handling

**Tests (20; 193 rows; cumulative 95 Tests, 985 rows)**

- Presence: `VALIDATION_LOCATION_NOTEMPTY`, `VALIDATION_COUNTRY_NOTEMPTY`,
  `VALIDATION_COUNTRYCODE_NOTEMPTY`, `VALIDATION_GEODETICDATUM_NOTEMPTY`,
  `VALIDATION_DECIMALLATITUDE_NOTEMPTY`,
  `VALIDATION_DECIMALLONGITUDE_NOTEMPTY`.
- Numeric/coordinate rules: `VALIDATION_DECIMALLATITUDE_INRANGE`,
  `VALIDATION_DECIMALLONGITUDE_INRANGE`, `VALIDATION_COORDINATES_NOTZERO`,
  `VALIDATION_COORDINATEUNCERTAINTY_INRANGE`, `VALIDATION_MINDEPTH_INRANGE`,
  `VALIDATION_MAXDEPTH_INRANGE`, `VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH`,
  `VALIDATION_MINELEVATION_INRANGE`, `VALIDATION_MAXELEVATION_INRANGE`,
  `VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION`.
- Standards/defaulting: `VALIDATION_COUNTRYCODE_STANDARD`,
  `VALIDATION_GEODETICDATUM_STANDARD`,
  `AMENDMENT_GEODETICDATUM_STANDARDIZED`,
  `AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT`.

**Implementation and Java-derived tests:** port numeric, pairwise-order,
country-code, datum, and CRS cases from `DwCGeoRefDQDefinitionsTest`,
`GeoUtiltsTest`, and relevant integration tests. Include decimal comma versus
point, scientific notation, NaN/infinity, zero/zero, signed zero, out-of-range
coordinates, uncertainty bounds, min/max equality, unknown and equivalent CRS
labels, and user-defined `ZZ`/`XZ` country codes. Add datum-standard cases to
fill the gap explicitly noted in the Java definitions suite.

### Step 14 — SPACE: verbatim coordinate, depth, and elevation Amendments

**Tests (3; 43 rows; cumulative 98 Tests, 1028 rows)**

- `AMENDMENT_COORDINATES_FROM_VERBATIM`
- `AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM`
- `AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM`

**Implementation and Java-derived tests:** port all verbatim parsing cases from
`DwCGeoRefDQDefinitionsTest` and useful additional cases in
`DwCGeoRefDQTestTemporary`. Cover degrees/minutes/seconds, hemisphere signs,
directional suffixes, coordinate order, ranges and units, feet/metres,
below-sea-level wording, ambiguous or reversed ranges, existing outputs, and
unparseable values. Assert exact decimal string serialization rather than
binary-float artifacts.

### Step 15 — SPACE: country/state authorities and consistency

**Tests (5; 40 rows; cumulative 103 Tests, 1068 rows)**

- `VALIDATION_COUNTRY_FOUND`
- `VALIDATION_STATEPROVINCE_FOUND`
- `VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT`
- `VALIDATION_COUNTRYSTATEPROVINCE_UNAMBIGUOUS`
- `AMENDMENT_COUNTRYCODE_STANDARDIZED`

**Implementation and Java-derived tests:** implement local Natural Earth and
ISO lookup providers plus the Getty TGN provider behind one gazetteer
interface. Adapt `GettyLookupTest`, `RemoteServiceClientTest`, country/state
cases, and integration examples to local data and recorded responses. Cover
historical/alternative names, spelling variants, ambiguous states, countries
with repeated state names, unknown codes, source-authority selection, retries,
cache behavior, and authority outage.

### Step 16 — SPACE: spatial consistency, center-of-country, and coordinate Amendments

**Tests (6; 75 rows; cumulative 109 Tests, 1143 rows)**

- `VALIDATION_COORDINATESCOUNTRYCODE_CONSISTENT`
- `VALIDATION_COORDINATESSTATEPROVINCE_CONSISTENT`
- `VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT`
- `ISSUE_COORDINATES_CENTEROFCOUNTRY`
- `AMENDMENT_COUNTRYCODE_FROM_COORDINATES`
- `AMENDMENT_COORDINATES_TRANSPOSED`

**Implementation and Java-derived tests:** port geometry, point-in-polygon,
distance/buffer, EEZ/land, centroid, transposition, and coordinate/country
cases from the SPACE definition, geometry, shapefile, and integration suites.
Use pinned geometries and `pyproj`/Shapely-style explicit CRS handling if
those dependencies are selected in Step 1. Include points exactly on
boundaries, near-antimeridian and polar points, marine/terrestrial ambiguity,
invalid datum prerequisites, transposed hemispheres, and multiple candidate
countries/states. Compare geometries with documented case-specific tolerances.

**Downstream milestone:** run the modified real-world bird-tracking Darwin
Core dataset, or another pinned dataset with equivalent spatial coverage,
through Java workbench and the separate Python workbench. Apply the documented
132-record filter and relational-view choices when using that dataset. Compare
normalized responses and spatial amendments. This completes the 34 core
SingleRecord SPACE Tests; their associated MultiRecord Measures are registered
in Step 18.

### Step 17 — OTHER: annotation presence

**Test (1; 8 rows; cumulative 110 Tests, 1151 rows)**

- `ISSUE_ANNOTATION_NOTEMPTY`

**Implementation and Java-derived tests:** port local ephemeral-server cases
from `DwCMetadataDQTest`: Web Annotation JSON-LD, target matching and missing
targets, pagination, AnnoSys response parsing, occurrence resolution, empty
annotations, malformed JSON, and unavailable services. Keep the live
GBIF/AnnoSys check opt-in. Do not reduce this Test to a generic HTTP success
check.

**Completion gate:** all 110 registered SingleRecord Tests pass all 1151
validation rows, with zero `fail`, `error`, `unimplemented`, or `unsupported`
outcomes. Java reference results pass and agree after normalization. This
completes the 31 core SingleRecord OTHER Tests and the SingleRecord inventory;
the MultiRecord Measures follow in Step 18.

### Step 18 — MultiRecord: generic QA and QC Measures

**Tests (144; no SingleRecord validation rows; cumulative 254 Tests)**

Implement and register the 72 QA and 72 QC Measures described in Section 1.
They cover every one of the 72 SingleRecord Validations and use three generic
rules: 44 strict QA, 28 QA allowing `INTERNAL_PREREQUISITES_NOT_MET`, and 72 QC
counts of `COMPLIANT`.

**Implementation:** create one small aggregation engine, not 144 handwritten
algorithms. Each registration carries its own label, GUID, version IRI,
resource type, specification, recognized rule identifier, and upstream
Validation GUID from `bdqffdq:aggregatesResponsesFrom`. Generate the mechanical
registration table from the pinned RDF and review it into the library; do not
parse labels at runtime to discover behavior, and fail baseline generation on
an unrecognized specification rather than silently choosing a default rule.
The installed library needs no runtime RDF parsing to execute these Measures.

The execution facade accepts typed response objects for the upstream
Validation, with one record-level response per record. It validates the
resource type, upstream association, and response shape. QA returns
`RUN_HAS_RESULT` with `CompletenessValue.COMPLETE` or `NOT_COMPLETE`; QC returns
`RUN_HAS_RESULT` with an integer count. The caller, not the aggregation engine,
decides how expanded evaluations become record-level responses and whether the
collection is pre- or post-amendment.

**Internal unit-test gate:** use only the small pytest response factory in
Section 3.5. Cover every rule with empty input, all compliant, mixed results,
internal and external prerequisites, null/malformed responses, and shuffled
iteration order. Assert exact QA values and QC counts, explicit empty-set
semantics, duplicate-record and upstream-mismatch handling, and rejection of
invalid mixed inputs. Reconcile all 144 registrations with RDF and assert one
QA/QC pair per source Validation. No Java execution, `bdqtestrunner`, network,
Darwin Core ingestion, or workbench is required for this gate.

**Completion gate:** all 254 terms are implemented and registered. The 110
SingleRecord Tests still pass all 1151 validation rows; all 144 MultiRecord
Measures pass their internal unit and registration tests.

### Step 19 — Final compatibility, downstream smoke test, and release readiness

**Work and gate**

- Reconcile the registry directly with the pinned RDF: exactly 254 labels and
  GUIDs (110 SingleRecord and 144 MultiRecord), correct
  kinds/versions/signatures/defaults/upstream links, and no supplementary Test
  accidentally counted toward the total.
- Assert both manifests are complete. Every relevant Java case is ported or
  deliberately adapted; exclusions have reviewed, specification-based reasons.
- Run all offline unit tests, all 1151 SingleRecord validation rows, the full
  SingleRecord Java differential run, and the complete MultiRecord internal
  response-matrix suite. Run optional live integration separately and record
  the authority versions and date.
- Run the complete quality matrix and install the built wheel in a clean
  environment. Verify entry-point discovery and both SingleRecord and
  MultiRecord execution from that installed wheel, not only from a source
  checkout.
- Update the README to remove the "registries are empty" statement and document
  service configuration, offline fixtures, geographic data, optional extras,
  typed response aggregation, and downstream workbench integration.
- From a clean checkout of the separate workbench project, install the wheel
  and execute a small real Darwin Core smoke dataset through the public API.
  Confirm normalized Java/Python workbench responses match and no private
  `py_bdq_qc` implementation imports are needed. This is application
  integration evidence, not a replacement for or prerequisite to the internal
  MultiRecord unit gate.
- Attach the SingleRecord validation summary, its Java differential summary,
  MultiRecord unit summary, test counts, provenance manifest, and downstream
  real-record summary to the release candidate. Do not claim complete
  conformance from the 1151 SingleRecord rows alone.

## 7. Updating the baseline after a BDQ release

When the standard or validation data changes, treat it as a new maintenance
step rather than an ordinary implementation detail:

1. Record the old and new RDF/CSV hashes and Java runner/library versions.
2. Diff labels, GUIDs, versions, resource types, specifications, information
   elements, Arguments/defaults, aggregation links, and validation rows.
3. Update the coverage manifests and this plan's counts. Every added Test gets
   a domain, implementation step, and Java-case or generic-rule inventory.
4. Regenerate stubs and the MultiRecord registration table into a scratch
   directory and inspect the diff; never overwrite hand-written
   implementations. Fail on an unrecognized aggregation specification.
5. For SingleRecord Tests, run Java first, then Python, then the normalized
   differential comparison. For MultiRecord Measures, run the internal response
   matrix and RDF registration reconciliation; no Java run is required.
6. Review every changed expected result. Preserve a written explanation for
   changes caused by a new specification versus a moving external authority.

## 8. Separate `py_bdq_workbench` acceptance track

This section is guidance for a different repository and is deliberately not a
promise to add workbench functionality here.

### W1 — Pipeline parity with a stub Test

Start from Java workbench's checked-in `src/test/resources/integration/`
fixture (`dataset.zip`, `bdquc.xml`, and `bdqtest.ttl`) and
`WorkbenchFacadeIT`. Reproduce ingestion, use-case selection, execution, and
response output with one stub Test. This proves the downstream pipeline before
mixing pipeline defects with Test defects.

### W2 — Domain fixtures as `py_bdq_qc` steps complete

Add small, versioned Darwin Core records for OTHER, TIME, NAME, and SPACE at
the milestones above. Select Tests through use-case policies, not a private
list of Python functions. Configure one worker and disable distinct-value
deduplication for the initial deterministic comparison. Exercise
pre-amendment, amendment, and post-amendment phases and the four SingleRecord
counting Measures. MultiRecord response aggregation may also be exercised here
as an application integration check, but its correctness gate remains the
small internal unit component in this library.

### W3 — Real-world and relational data

Use the documented modified GBIF bird-tracking Darwin Core Data Package and
its 132-record filter, with an immutable download reference and hash. Preserve
the dataset view/join policy and identification history. Add malformed and
boundary records only as a separate derived fixture, leaving the original
real-world input intact.

### W4 — Authorities and reports

Run authority-backed policies against controlled endpoints or recorded
providers for the normal gate. Keep live GBIF, Catalogue of Life, Getty TGN,
and AnnoSys comparisons separate and record their versions and timestamps.
Compare response records keyed by record, Test, and phase, including status,
result, parameters, and amendment payload. Check RDF semantics and report
summaries separately; do not compare HTML, Markdown, XLSX, or Turtle bytes
without normalization.

Java workbench's execution regression tests, expanded-view tests, and RDF,
HTML, Markdown, XLSX, and summary exporter tests are the reference inventory
for that project's own broad unit suite. None of those reporting components
belongs in `py_bdq_qc`.

## 9. Definition of overall success

The library is ready for a stable implementation release when:

- all 254 current BDQ Tests are implemented and independently reviewable: 110
  SingleRecord Tests and 144 generically implemented MultiRecord Measures;
- all 1151 SingleRecord validation rows pass in Python and in Java on the same
  baseline, with normalized results in agreement;
- all 144 MultiRecord registrations reconcile with RDF and pass the internal
  synthetic-response tests for the three generic rules, without requiring a
  Java or workbench test harness;
- the Java-derived unit suite provides substantially broader edge coverage,
  with a complete traceability ledger and no silent omissions;
- authority, taxonomy, and geometry behavior is reproducible offline and live
  checks are explicitly separated;
- all supported Python versions, typing, linting, packaging, and installed
  entry-point checks pass;
- a separate workbench consumer can run real Darwin Core inputs through the
  public API and produce results consistent with Java workbench; and
- provenance and remaining discrepancies are explicit enough for a maintainer
  to reproduce every reported result.
