# BDQ Test implementation plan

Status: Step 19 complete (2026-12-30); version 1.0.0 is ready to tag. Steps 0, 1a-1d, 2,
3a, 3b, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13a, 13b, 14, 15, 16a, 16b, 17 and 18
are implemented: all 110 SingleRecord Tests and all 144 MultiRecord Measures
are registered (254 of the full 254-Test inventory). The companion workbench
has completed W0-W11b and met WB-B; its W12 parity and release-readiness work
is in progress. Step 19 currently includes documentation and public
spatial-data preflight support prompted by the first complete live validation
run.

## Repository write boundary (hard constraint)

Work under this plan may modify only `FilteredPush/py_bdq_qc` and
`FilteredPush/py_bdq_workbench`. Every other repository is reference-only,
including `tdwg/bdq`, `rs.tdwg.org`, the Java `_qc` libraries, `kurator-ffdq`,
`bdqtestrunner`, and Java `bdq_workbench`. Reference-only means no file edits,
generated output, branches, commits, tags, pushes, pull requests, issue edits,
or issue comments. Never change source RDF, validation CSVs, Java code, or
Java expected output to make Python agree.

Read, copy with provenance, or execute reference material where needed. Keep
scratch output outside reference checkouts. Record discrepancies and baseline
decisions in this repository or the companion workbench. Hand any required
external correction to the user as a finding; do not make it under this plan.

## Provider policy

Development tests use small, targeted, versioned recordings of the exact
source-authority requests exercised when validating implementations,
especially against the Test validation CSVs. Replay is offline and strict,
with no live fallback. These recordings are development-only validation
fixtures, not a supported offline mode for evaluating arbitrary datasets and
not dataset-run provenance. Other focused unit tests may use fake providers.

Evaluation of arbitrary datasets uses live source authorities with bounded,
thread-safe, single-flight response caching. Duplicate lookups coalesce;
successful answers remain cached within the configured bounds; failures follow
the short backoff semantics and never become scientific negatives. Dataset
caches are ephemeral per context/process, not persistent cross-run authority
snapshots. Do not add a production response-recording mode or replayable
dataset-run artifact.

The library exposes an explicit standard-context factory for its known
cached live providers. Construction and discovery perform no network I/O.
Provider-dependent registrations expose required provider names through
public metadata so frameworks can preflight configuration without invoking a
Test. `discover()` remains suitable for metadata and explicit embedding; the
execution framework chooses and binds the context. `bdq-run` remains
conformance-oriented and uses targeted recordings for routine verification.

Revision summary (2026-12-28): corrected the `bdqval:Empty` rule to the
normative definition (U+0000-U+0020 only strings are Empty) and added the
second conformance file of non-printing-character rows; adopted the BDQ
implementers guide's division of responsibility (Tests never raise to the
framework; the execution framework owns binding, ordering, parallelism and
distinct-value aggregation); made the Python workbench a companion track
with its own milestones; defaulted all gates to recorded service responses
with Java as the live-service canary; moved geospatial decisions into Step 1;
split Steps 1, 3, 13 and 16; added interim 0.x releases and a scale/parallel
section; and removed ALA/APNI from scope.

Step 17 revision (2026-12-28): `ISSUE_ANNOTATION_NOTEMPTY` is implemented (`bdq_qc.metadata.annotation`)
with the providers `annosys`, `gbif-occurrences` and `web-annotation` (lazy cached-live by default; a bound
context is a strict override; `bdq-run --replay-dir` maps `annosys.json`, `gbif_occurrences.json` and
`web_annotation.json`). The 10 TG2 rows pass by strict replay. `gbif_occurrences.json` is recorded live;
`annosys.json` is **reconstructed, not recorded**, because annosys.bgbm.fu-berlin.de was unreachable (TCP connect
timeout) on 2026-12-14 and 2026-12-28; it must be re-recorded with `tools/record_annotation_systems.py` when the
service returns. Java parity (196 cases, `tools/java_oracle/AnnotationOracle.java`) and ephemeral-server tests
cover the Web Annotation and AnnoSys logic. Deliberate differences are in the ledger: non-http(s) page IRIs are
unreadable, triplets keep their codes apart, a non-default alertIf is noted but not applied, version date.
Open question for the maintainers: Java and Python check service availability (EXTERNAL) before Empty
(INTERNAL), so with AnnoSys down the INTERNAL rows (dataIDs 73, 74 and nonprinting 75, 78) are EXTERNAL.

Step 16b revision (2026-12-28): the two coordinate Amendments are implemented; the spatial
data licence text is corrected (Natural Earth public domain; EEZ v11 CC BY 4.0, whose provisions
prevail, with only a kind request from Marine Regions; centroid licence unconfirmed; download-only
for size and provenance).

Step 16a revision (2026-12-28): the spatial Tests use optional Shapely and downloaded,
checksummed datasets rather than datasets in the wheel; the merged countries-and-EEZ source
is the pinned Java resource, not marineregions.org.

Integration-plan revision (2026-12-28): restricted writes to the two Python
repositories; distinguished development-only targeted response recordings
from cached-live evaluation of arbitrary datasets; made Step 18 the next
implementation step as its dependencies already required; kept WB-B open
pending real-Measure integration; and added provider-requirements metadata
and preflight to the public API work.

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

The conformance data has two files with identical columns: the 1151-row
`TG2_test_validation_data.csv` and the 199-row
`TG2_test_validation_data_nonprintingchars.csv` (103 Tests), which exercises
the `bdqval:Empty` definition with `0x00` and `0x0E0x0F` input values. Both
are in scope for every gate. The second file contains raw NUL bytes, which the
`csv` module of Python 3.10 rejects, so the runner and test loaders must read
it in a NUL-safe way on the full supported Python matrix.

ALA/APNI authority support is out of scope. No validation row uses it, and the
Java code paths and tests that reach APNI through an ALA API are recorded in
the Java-case manifest as `excluded: out of scope`.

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
consumes `py-bdq-qc` through its public registry and execution APIs. It is a
planned companion, planned in its own repository, that must be available
alongside this library at the markers in Section 8, because it is the first execution framework (others
are expected) and the place where parallel execution, distinct-value
aggregation and real Darwin Core data are exercised. It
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
- **Execution:** the Test API is the standard's own: Darwin Core string inputs
  and Parameters in, one `Response` out, with the method signature **generated
  from the RDF** (and later checkable against it) rather than hand-designed.
  An execution framework binds data to the signature, chooses ordering,
  parallelism and aggregation, and locates the Test by label, GUID or
  version IRI. The library therefore exposes (a) lookup by all three
  identifiers, (b) the declared Acted Upon, Consulted and Parameter terms for
  binding, and (c) a thin convenience operation conceptually equivalent to
  `run_test(label, record, parameters=...) -> DQResponse` for a SingleRecord
  Test and a typed-response equivalent for a MultiRecord Measure. None of
  these may add workflow behaviour (no phases, no ordering, no dataset
  handling). The convenience operation leaves its input unchanged and binds
  only the declared terms, which also guarantees that a Test cannot read
  record fields outside its declared tuple.
- **Response aggregation:** MultiRecord Measures accept an iterable of typed
  record-level `DQResponse` objects for the one upstream Validation identified
  by `bdqffdq:aggregatesResponsesFrom`. The API defines how that association
  and record identity are represented and validates mismatched input; a caller
  supplying mixed responses must use a typed envelope carrying source Test and
  record identity rather than relying on list position. QA Measures return
  `DQResponse[CompletenessValue]`; QC Measures return an integer numerical
  response (a single value only; guide §4 and §5.1.4). Per guide §4 a Measure
  may also carry a `Response.qualifier` with the total number of records
  evaluated and counts per status and result; the library should provide
  this as an optional structured extension so pre- and post-amendment
  comparisons (guide §6.6.1) need no second pass. The four SingleRecord
  response-counting Measures likewise consume
  response objects identified by Test GUID, not their string serialization.
- **Execution context (provider binding):** the standard's Test signature
  carries only Information Elements and Parameters, so authority clients,
  local vocabularies/geometries, HTTP policy and caches cannot be extra
  arguments. Provider-dependent Tests are implemented on small objects
  constructed with an explicit context, and the registry hands frameworks
  callables **bound** to a context whose signatures are exactly the
  RDF-generated ones. An explicit standard context uses cached live standard
  authorities and local data for arbitrary-dataset evaluation; a Test with no
  bound context resolves that live provider itself (issue #43: source authority
  is internal to the Test, a bound context only a strict override). Development
  validation substitutes targeted recorded or local providers by building
  another bound registry; replay is not an arbitrary-dataset evaluation mode.
  Provider-dependent registrations expose required provider names in public
  metadata, and the context exposes a preflight check for missing names.
  Construction and discovery perform no network I/O. No mutable module
  singleton, ambient context variable or per-call client construction.
- **Responsibilities, following sections 6.5.1 and 6.6 of the implementers
  guide.** The library owns the decision rules, the structured `Response`,
  the `bdqval:Empty` evaluation at the point of Test evaluation, and caching
  of remote answers (section 6.3). The execution framework owns data loading,
  binding, phases and ordering, parallelism, distinct-tuple aggregation and
  disaggregation, selection by Use Case, and reporting. The library must make
  each of those framework choices safe (Section 1.3) but must not implement
  them.
- **Introspection and export:** typed signatures and RDF metadata export remain
  available to frameworks, but neither Jinja generation nor rdflib processing
  is required just to execute an already installed Test.

Per sections 6.5.1 and 6.6 of the implementers guide, a Test never raises to
its caller for data or service conditions. It catches exceptions and returns
a structured `Response`: `EXTERNAL_PREREQUISITES_NOT_MET` with a comment when
an external resource is unavailable, `INTERNAL_PREREQUISITES_NOT_MET` when
the inputs do not meet the specification's prerequisites. Unexpected
internal failures (defects) are also converted to a non-result status with a
diagnostic comment and logged, never to a plausible scientific result. Only
invalid library configuration and registration errors, detected before a Test
runs, raise exceptions. Batch runners still isolate any exception that
escapes, and treat it as a defect to be reported.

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
caches, and thread scheduling must not change its answer. Concurrency and
amendment ordering belong to the calling application, so Tests must be safe
under the parallel execution models described in section 6.2 of the guide;
Section 1.3 states the requirements.

### 1.3 Scale, parallel execution, and caching

Scale expectations: tests and CI run on the order of 1,000 records;
production use is millions of records with heavy value repetition (higher
geography, scientific names). Frameworks may run Tests in threads or
processes, on single records, on streams per Information Element, or on
distinct input tuples with results exploded back to records.

Requirements on the library:

- **Purity in the tuple.** A Test's response depends only on its declared
  Acted Upon and Consulted values, its Parameters, the BDQ baseline, and
  provider state. This is what makes distinct-tuple aggregation by a framework
  correct, so the declared elements exported in metadata must be exact, and a
  property test must show that varying undeclared record fields never changes
  a response.
- **Thread safety.** Registered Tests and bound registries are stateless and
  re-entrant. Providers document and test their thread safety. Caches are
  owned by a provider or context, thread-safe, bounded (LRU), and coalesce
  concurrent identical lookups (single flight) so a parallel run does not
  multiply requests for the same value.
- **Process safety.** Contexts can be constructed independently in each
  worker process under both `fork` and `spawn`; nothing requires pickling live
  clients. Large local datasets and spatial indexes are loaded lazily once per
  process, never per call, and may be memory-mapped.
- **Cache semantics.** Successful authority answers are cached per section 6.3
  of the guide. Failures are not cached as scientific negatives; a service
  failure is cached only briefly (backoff) and still returns
  `EXTERNAL_PREREQUISITES_NOT_MET`. Cache keys include the source authority
  and its version or dataset key (for example the ChecklistBank key).
- **Optional batching.** Providers may offer a bulk lookup for a set of
  distinct values so that a framework can warm a cache. This is an optional
  provider capability, never a change to the Test signature.
- **Performance evidence.** Step 1c adds a benchmark with 1,000,000 synthetic
  records at realistic repetition, run threaded and multi-process against a
  recorded provider. The step records throughput and memory as a baseline, and
  later steps must not regress it without an explanation.

Documentation needs a minimal third-party example, a service-configuration
guide, an authority/data-version matrix, and a clear statement of which Tests
need network or optional data. Logs must not leak complete occurrence records
or credentials. Only the terms required by an authority query should leave the
process, and consumers must be able to choose offline/local providers.

## 2. Authorities and interpretation rules

Use the following order of authority when implementing a Test. The BDQ
implementers guide ("the guide", cited below as `guide §N`) is
`https://bdq.tdwg.org/draft/docs/guide/implementers/index.html` (source:
`tg2/_review/docs/guide/implementers/index.md` in tdwg/bdq; the section
anchors are indexed in Section 2.0). Step 0 pins its commit with the other
baselines. Its normative sections bind
every Test; its non-normative sections (6.5, 6.6) frame the division of
responsibility between this library and execution frameworks.

1. Its current bdqffdq RDF term, expected response, information elements,
   Arguments, defaults, and resource type in `bdqtest.ttl`.
2. The guide's normative rules that apply across Tests: the concept of Empty
   (guide §2.2), "interpreted as" (§2.3.3), whitespace handling (§2.3.4),
   exact controlled-vocabulary matching (§2.4), Response structure and Measure
   results (§3.4, 5.1, 5.1.4), Parameters (§3.6, 6.1), and conformance (§8.5).
3. The expected status and result in the two conformance files described in
   guide §8.1-8.5, which the guide requires every compliant implementation
   to reproduce, except where a non-default `bdqval:sourceAuthority` is used
   (§8.5).
4. Java implementation behavior and Java unit tests, as a compatibility and
   edge-case reference.
5. General Python library behavior or convenience, which must never override
   the first four.

### 2.0 Guide reference index

Citations of the form `guide §N` resolve against the deployed draft guide at
`https://bdq.tdwg.org/draft/docs/guide/implementers/index.html`, by appending
the anchor below. Step 0 verifies these anchors against the pinned guide
commit, since the draft may be renumbered.

| § | Topic | Anchor |
|---|---|---|
| 2.1 | Independence | `#21-independence-normative` |
| 2.2.1 | The concept of Empty | `#221-the-concept-of-empty-normative` |
| 2.2.2 | Example Empty function | `#222-example-implementation-of-a-function-to-assess-empty-non-normative` |
| 2.3.2.4 | Default value strings in Parameters | `#2324-default-value-strings-in-parameters-normative` |
| 2.3.3 | "interpreted as" | `#233-the-concept-of-interpreted-as-normative` |
| 2.3.4 | Leading and trailing whitespace | `#234-handling-leading-and-trailing-whitespace-normative` |
| 2.4 | Matching to controlled vocabularies | `#24-matching-to-controlled-vocabularies-normative` |
| 3.2 | Minimum Test suite composition | `#32-minimum-test-suite-composition-normative` |
| 3.4 | Required outputs for every Test execution | `#34-required-outputs-for-every-test-execution-normative` |
| 3.4.1 | Amendment Response/result ordering | `#341-amendment-responseresult-ordering-normative` |
| 3.6 | Parameterized Tests, defaults, unsupported values | `#36-parameterized-tests-default-behavior-and-unsupported-values-normative` |
| 3.7 | Bulk, non-framework execution | `#37-bulk-non-framework-execution-normative` |
| 4 | Extension points | `#4-extension-points-normative` |
| 5.1.1 | Amendment Test responses | `#511-amendment-test-responses-normative` |
| 5.1.4 | Results from Measures | `#514-results-from-measures-normative` |
| 5.2 | Framework elements not in Test descriptions | `#52-framework-elements-not-included-in-bdq-test-descriptions-normative` |
| 6.1.2 | Non-default Parameters in `Response.comment` | `#612-identifying-non-default-parameter-values-in-responsecomment-normative` |
| 6.1.3 | Expectations for Tests with Parameters | `#613-expectations-for-tests-with-parameters-normative` |
| 6.1.4 | Departures from specifications | `#614-test-departures-from-specifications-normative` |
| 6.2 | Execution-process agnostic | `#62-execution-process-agnostic-non-normative` |
| 6.3 | Considerations for Test execution (caching) | `#63-considerations-for-test-execution-normative` |
| 6.4.1 | Phases | `#641-phases-pre-amendment-amendment-post-amendment-normative` |
| 6.4.2 | Test dependencies (Amendment order) | `#642-test-dependencies-normative` |
| 6.4.3 | Implementing a complete Test | `#643-implementing-a-complete-test-normative` |
| 6.4.4 | Presenting Darwin Core data to a method | `#644-presenting-darwin-core-data-to-a-method-that-implements-a-test-non-normative` |
| 6.5.1 | Responsibilities of a Test | `#651-responsibilities-of-a-test-non-normative` |
| 6.5.2, 6.5.3 | Validation and Amendment checklists | `#652-checklist-for-a-validation-test-non-normative`, `#653-checklist-for-implementing-an-amendment-test-non-normative` |
| 6.6 | Responsibilities of a Test execution framework | `#66-responsibilities-of-a-test-execution-framework-non-normative` |
| 6.6.1 | Linking raw input, Tests and outputs in a workflow | `#661-linking-raw-input-terms-tests-and-outputs-in-a-workflow-non-normative` |
| 7.1 | Data quality reports | `#71-data-quality-reports-normative` |
| 7.2 | Annotations | `#72-annotations-normative` |
| 8.1.1 | `dataID` | `#811-dataid-as-a-conformance-testing-data-record-identifier-normative` |
| 8.2 | Structure of the conformance data | `#82-structure-of-the-test-conformance-testing-data-non-normative` |
| 8.4 | Where to get the conformance data | `#84-where-to-get-the-test-conformance-testing-data-non-normative` |
| 8.5 | Implementation and the conformance data | `#85-implementation-and-the-conformance-testing-data-normative` |
| 8.6.1 | Tools for validating implementations | `#861-tools-for-validating-test-implementations-with-the-conformance-testing-data-non-normative` |

Do not copy a Java bug merely to make outputs agree. If RDF, validation data,
and Java disagree, stop that Test at a documented discrepancy, identify the
BDQ issue and term version involved, and obtain a decision before marking it
complete. Never change a validation-data expectation to match an
implementation.

Additional invariants:

- Every Darwin Core input is a string, an empty string, or Python `None`
  (Python's null value), and an Information Element that is absent from the
  supplied record is treated as `None`. Parsing belongs inside Tests and
  helpers. Do not replace this public interface with typed Darwin Core inputs.
  Aggregated Test responses are a separate input kind and remain typed
  response objects, never string-encoded Darwin Core values.
- Exactly one shared predicate, with complementary `bdqval:Empty` and
  `bdqval:NotEmpty` operations, defines empty-value semantics across all
  domains, per section 2.2 of the implementers guide (normative). A value is
  Empty if it is `None` or a string containing no character other than those
  in U+0000 to U+0020; it is NotEmpty otherwise. So `None`, `""`, `" "`,
  tabs, newlines, `"\x00"` and `"\x0e\x0f"` are Empty, and `"0"`,
  `"none"`, `"null"`, `"None"`, `"NULL"`, `"\\N"`, `"unknown"` and
  `"a\x00"` are NotEmpty. String serializations of null are never converted
  to `None`; only the calling framework may do that before the Test runs.
  Characters outside the range, such as U+007F or U+00A0, are not Empty:
  the definition is closed ("does not contain any characters or values other
  than those in the range U+0000 to U+0020"), and the guide clarifies the
  Java implementations' behavior rather than adding requirements. A
  conformance row or Java result that disagrees with the definition is
  recorded as a discrepancy (Step 0), not used to widen the predicate. Do not use Python truthiness,
  `str.strip()` (which strips more than the range) or a domain-specific
  null-like list in place of this predicate. Empty is evaluated at the point
  of Test evaluation, not assumed from the framework.
- Beyond the Empty check, preserve leading/trailing whitespace, case,
  non-printing characters, and malformed values until the specification says
  to normalize them. A `*_STANDARD` Test matches exactly and returns
  `NOT_COMPLIANT` for leading or trailing whitespace or non-printing
  characters (guide section on controlled vocabularies).
- `AMENDED` and `FILLED_IN` values are mappings of complete prefixed terms to
  string values; an Amendment result is a proposal, never an applied change
  (guide §5.1.1). JSON object key order is not significant (guide §3.4.1).
- Compare status and result, not free-text comments. Retain useful comments
  for diagnostics, but do not make Java comment wording a compatibility
  requirement. The one required comment content is that a Test run with a
  non-default Parameter value names the Parameter and value (guide §6.1.2).
- Parameters (guide §3.6, 6.1.3, 6.1.4): every Test supports its default
  Parameter values and reproduces the conformance rows for them. Non-default
  values change behavior only as the specification's `hasExpectedResponse`
  allows. An unsupported Parameter value is a configuration/argument error
  reported by the Test, but never `EXTERNAL_PREREQUISITES_NOT_MET` unless the
  specification says so. An implementation that supports only a non-default
  value (for example a license Test without the default Creative Commons
  authority) must use different identifiers than the BDQ Test.
- A service failure is not the same as a negative scientific result. Return
  `EXTERNAL_PREREQUISITES_NOT_MET` where the specification requires it
  (guide §6.6.1).
- Method signatures, Argument/Parameter names and defaults, and Annotated
  metadata are **generated from the RDF** and then checked against it by a
  reconciliation test, so they cannot drift. Hand-written code supplies the
  bodies and helpers. The generator never overwrites a reviewed module; a
  changed RDF yields a reviewable diff (Section 7).
- Measure results are a single value (guide §5.1.4): `COMPLETE`/`NOT_COMPLETE`,
  or one number. Numbers must be serialized without precision loss or
  non-finite values (guide §5.1.4).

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

Use separate development environments for the two Python repositories, or
install each repository's complete `.[dev]` extra before running its suite.
The workbench does not need the library's `rdf` extra at runtime; a workbench
environment that cannot run the library's RDF tests is an environment setup
issue, not a product integration defect.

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

Create two traceability artifacts in Step 0, **generated by scripts** that
are kept in the repository and re-runnable, so the ledgers are extracted and
reviewed rather than hand-typed:

- `tests/manifests/test_coverage.csv`: one row per BDQ Test, generated from
  the pinned RDF and validation CSVs, with label, BDQ
  issue, GUID, version IRI, resource type, upstream Test for a MultiRecord
  Measure, domain, plan step, Python module/function, Java implementation class
  or behavioral reference, validation-row counts (both CSVs), and
  implementation status. This file is the source of truth for the per-step
  counts in Section 6; a check fails if the plan's step tables disagree.
- `tests/manifests/java_case_manifest.csv`: one row per Java test case or
  assertion group. A script parses the Java test sources and enumerates
  `@Test` methods (including parameterized and helper-called assertions), and
  it follows calls from annotated BDQ methods into the underlying generic
  layer to propose the related label or helper. People then review and
  complete: Python test node/case ID, or the Python test module(s) for a
  data-driven behavioral suite, and status `ported`, `adapted`, or `excluded`.
  Every adaptation or exclusion needs a reason. The reviewed class-level
  mappings live in `tests/manifests/java_case_review.csv`;
  `tools/java_case_inventory.py` merges them into every regenerated manifest,
  so a baseline update cannot silently erase the review. Python suites are
  organized by behavior rather than Java method, so class-to-module
  traceability is used instead of inventing false one-to-one method mappings.
  Live-service cases should normally be **adapted** to recorded responses, not
  excluded; ALA/APNI cases are `excluded: out of scope`.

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
  and service tests under `sci_name_qc/src/test/java/`, excluding anything
  that reaches ALA/APNI. Convert integration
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
XML, RDF, HTTP, vocabulary, and geometry fixtures with their provenance. Put
opt-in live tests behind a marker such as `live`, run them on a schedule or on
request rather than in the default gate, and never use their availability to
hide a missing offline case.

### 3.2 Python validation-data gate

Run the same pinned `TG2_test_validation_data.csv` and
`TG2_test_validation_data_nonprintingchars.csv` through `bdq-run` (the runner
accepts both, reads them NUL-safely on every supported Python version, and
reports them separately). Each step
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

### 3.3 Java bdqtestrunner differential gate and the live-service canary

`bdqtestrunner` supplies the reference execution of the Java implementations
against the validation data. Use the same CSV bytes, authority parameters, and
BDQ baseline for Java and Python. Its default classes are
`DwCMetadataDQDefaults`, `DwCGeoRefDQDefaults`, `DwCEventDQDefaults`,
`DwCOtherDateDQDefaults`, and `DwCSciNameDQDefaults`.

Provider modes, in this priority for development verification:

- **Targeted recorded responses (default for tests).** All routine Python
  gates run against small recordings of the authority requests exercised by
  the validation cases, checked in with their provenance. This is what CI and
  the step gates use, because it is fast, offline and deterministic. These
  fixtures support development validation only and are not an offline mode for
  arbitrary datasets.
- **Live (opt-in for tests; normal for datasets).** The same suite can be
  pointed at live services. A live test run detects that an authority has
  changed, but it is slower and can also fail from service outages, so a live
  failure is a triage signal and never by itself a code defect or a gate
  failure. Arbitrary-dataset evaluation through the workbench instead uses
  cached live providers normally, with ephemeral per-context/process caches.
- **Java as the canary.** The Java implementation run live against the
  validation data is the early warning that source-authority data have
  changed. When the Java run diverges from the recorded baseline, the
  recorded fixtures are re-recorded and re-reviewed as a baseline change
  (Section 7), not patched around in Python.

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
`bdq_workbench` using real records (its own plan is in its repository; markers are in Section 8). Real
arbitrary-dataset runs use cached live authorities; targeted recorded
responses remain confined to development validation. That acceptance work must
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

**Empty-set semantics (QA Measures):** a definition of the form "COMPLETE if
every Validation Response is COMPLIANT…" is a universal statement, and a
universal statement over an empty set is vacuously true. The specifications
as written therefore give `COMPLETE` for an empty response collection, which
is also what Python's `all([])` returns. An empty collection most likely
means the Measure's source Validation was never run over the data, because
the framework selected the MultiRecord Measure but not its corresponding
SingleRecord Validation (for example
`MULTIRECORD_MEASURE_QA_ENDDAYOFYEAR_INRANGE` without
`VALIDATION_ENDDAYOFYEAR_INRANGE`), so a vacuous `COMPLETE` would be
misleading.

The BDQ TG2 task group is discussing adding `INTERNAL_PREREQUISITES_NOT_MET`
to these definitions, for an empty input set and possibly for a set in which
no Response carries a result. Until that is decided, implement the
definitions as written, with the behavior isolated in the one shared
generic implementation so it can change in a single place, test the empty
set explicitly, and record the vacuous-truth result and the pending
decision in the discrepancy ledger. The QC Measure returns a count of 0 on
an empty set. A framework should warn when a Measure is selected without its
source Validation (an execution-framework responsibility, guide §6.6).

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
validation CI uses recorded or local providers by default; a live provider is
selectable with the same interface (Section 3.3). Production providers can use
HTTP, but must have explicit timeouts, bounded retries, caching rules, and
service-unavailable responses. Provide a small development recording tool that
captures the targeted request/response pairs needed by validation cases into
versioned fixtures, and a replay provider that fails loudly on an unrecorded
request rather than falling back to the network. These fixtures and tools are
for development validation only, not persistent artifacts of arbitrary-dataset
runs. Record request/response pairs rather than unbounded live API snapshots. In particular, distinguish a moving authority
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
      targets pass in Python, for both the main and the non-printing
      conformance files.
- [ ] No Test raises for a data or service condition: fault-injection tests
      (provider timeout, malformed answer, internal error) return a structured
      non-result `Response`. Provider-dependent registrations expose their
      required provider names publicly, and a consumer can preflight missing
      providers without invoking a Test. Threaded and process-parallel runs over
      the scoped Tests give the same responses as a sequential run, and varying
      undeclared record fields does not change a response.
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

Steps 2-17 (with the sub-steps 3a/3b, 13a/13b and 16a/16b) partition all 110
SingleRecord Tests, all 1151 main validation rows, and all 199 non-printing
rows. Step 18 adds the 144 MultiRecord Measures without inventing validation
CSV rows. These counts are acceptance checks for the manifest as well as
progress indicators; after Steps 2-17 and Step 18, the full implemented
inventory is 254 Tests.

Ordering notes:

- After Step 1 the four domains are independent and can proceed in parallel
  (OTHER, TIME, NAME, SPACE), subject to the shared-helper regression gates.
  The step order below is a sequential default, not a dependency chain.
- **Step 18 is implemented before Steps 4-17.** It depends only on Step 1,
  not on any domain Test, because Measures consume `Response` objects. Step 1d
  prepared its metadata, so the companion workbench can have complete QA/QC
  aggregation as soon as any Validation exists. Its number was kept to avoid
  renumbering. WB-B stays open until those real registrations pass through the
  workbench's separate W5b integration.
- Row targets are written "main + non-printing". A step's non-printing rows
  are those in the second file for that step's Tests.

Interim releases (0.x) are expected and desirable, with unimplemented Tests
clearly discoverable (Step 1a), so consumers can adopt early:

| Release | After | Content |
|---|---|---|
| 0.1 | Steps 1 and 18 | API alpha, Empty predicate, MultiRecord Measures (144), plus any SingleRecord Tests already implemented |
| 0.2 | Steps 2-4 | OTHER minus `ISSUE_ANNOTATION_NOTEMPTY` |
| 0.3 | Steps 5-9 | TIME |
| 0.4 | Steps 10-12 | NAME |
| 0.5 | Steps 13a-16b, 17 | SPACE and remaining OTHER: all 110 SingleRecord Tests |
| 1.0 | Step 19 | Stable API, full conformance evidence |

Releases before 1.0 may change the API with release notes; the compatibility
promise of Section 1.2 starts at 1.0. A release needs only the gates of the
steps it contains, plus the packaging checks. Package version 0.1.0 already
exists while Step 18 remains open; do not rewrite that history. Before the next
requested release, reconcile the version, actual content, companion minimum
dependency, and release notes. Publishing is a separate explicit action.

### Step 0 — Pin baselines and build the coverage ledger

**Work**

- Pin the RDF, both validation CSVs, Java runner, Java libraries, and
  service/data versions described in Section 4. Verify that the RDF contains
  exactly 110
  SingleRecord Tests and 144 MultiRecord Measures. Generate the 110 SingleRecord
  stubs and inventory the 144 MultiRecord metadata registrations directly from
  RDF; correct generation of their response-typed signatures is Step 1 work.
- Create both manifests with scripts (Section 3.1) and a consistency test
  asserting 254 unique labels
  (110 SingleRecord and 144 MultiRecord), 1151 main and 199 non-printing
  validation rows,
  one domain and one plan step per Test, no duplicate GUIDs, no unassigned Test,
  and exactly one upstream Validation for each MultiRecord Measure.
- Script the inventory of Java `@Test` methods and assertion groups in both
  annotated BDQ classes and underlying generic evaluation/helper classes, with
  call tracing between the layers; review the proposal rather than hand-typing
  it. Record relevant helper tests even when they also
  support supplementary Java-only Tests. Do not inventory only the annotated
  class named by `bdqtestrunner`.
- Run Java `bdqtestrunner` live over all 1151 + 199 rows and preserve its
  output. Maintain a **known-discrepancy ledger** for rows where Java
  disagrees with the CSV or is blocked by a service or environment problem;
  each entry has a cause and a decision, and nothing is fixed by editing the
  CSV. Resolve environment failures before writing Python Tests.
- Check that the non-printing file's rows agree with the closed definition of
  Empty (U+0000-U+0020 only; Section 2). Any row that does not is a
  discrepancy for the ledger, to be raised with the BDQ maintainers.
- Add a normalized comparison utility for Java output, Python JSONL, and the
  CSV expectations.

**Gate:** all 254 Tests assigned, including all 144 upstream aggregation links;
all 1151 + 199 SingleRecord Java reference rows accounted for, with every Java
failure or disagreement either resolved or in the discrepancy ledger; no
Python Tests implemented yet.

**Status (2026-12-28, branch `step-0-baselines`):** done except the open
ledger entries below.

- Tools: `tools/build_manifests.py`, `tools/pin_baselines.py`,
  `tools/java_case_inventory.py`, `tools/java_results.py` (each has `--check`
  or a test). Outputs: `baselines/provenance.json`, `tests/manifests/`
  (`test_coverage.csv`, `java_case_manifest.csv`, `java_baseline_results.csv`,
  `discrepancy_ledger.csv`), checked by `tests/test_manifest.py`.
- Java baseline (bundled sci_name_qc 1.3.1, rec_occur_qc 1.2.1, geo_ref_qc
  2.2.0, event_date_qc 3.2.0): 1341 of 1350 rows pass. The 9 failures are all
  `ISSUE_ANNOTATION_NOTEMPTY`, because AnnoSys is unreachable; they are open in
  the ledger and need a Java rerun when the service is back.
- **Step 17 question (answered in the implementation, still open for the maintainers):** Java checks service availability before Empty, so rows
  expecting `INTERNAL_PREREQUISITES_NOT_MET` return
  `EXTERNAL_PREREQUISITES_NOT_MET`. The specification's precedence needs
  confirming with the maintainers.
- Java case inventory: 480 `@Test` methods, 7650 assertions. Java implements
  39 Tests that are not in the current 254 (labelled `unlisted:<guid>`).
  `VALIDATION_YEAR_NOTEMPTY` has no traced Java test. The `python_test` and
  `disposition` columns are filled in by the domain steps.

### Step 1a — Public API, Empty predicate, and runner

**Work**

- Implement and document the discovery and metadata contract in Section 1.1:
  lookup by label, GUID and version IRI, declared Acted Upon / Consulted /
  Parameter terms, and a listing of the standard's Tests that have no
  implementation yet (from a packaged, generated inventory of the 254 labels
  and GUIDs, so this needs no rdflib at runtime).
- Implement the one shared `bdqval:Empty`/`bdqval:NotEmpty` predicate
  (Section 2) in a shared module and use it in every domain. Add no
  alternative null-like-string predicates.
- Add to `bdq-run` repeatable label selection, output files, scoped and
  cumulative summaries, stable machine-readable diagnostics, both conformance
  files, and NUL-safe CSV reading on Python 3.10-3.13, retaining per-row
  failure isolation. Keep this CLI validation-oriented; it is not a general
  Darwin Core workbench.
- Add strict numeric helpers and canonical response comparison used by tests.
  Add response-list parsing only as an adapter between validation-data text and
  the four SingleRecord counting Measures; it is not the public runtime model.
  Shared FFDQ code must remain independent of any one domain implementation.
- Enforce the no-raise contract of Section 1.1 in the framework: a
  registration wrapper converts an escaping exception into a structured
  non-result `Response` with a diagnostic comment, and logs it.

**Java-derived tests:** response-list parser tests from `bdqtestrunner`,
`NumberUtilsTest` cases that are domain-independent, empty/sentinel handling,
and malformed CSV/response cases. The predicate matrix asserts, per Section 2,
that `None`, `""`, `" "`, tab/newline, `"\x00"` and `"\x0e\x0f"` are Empty and
that `"none"`, `"null"`, `"None"`, `"NULL"`, `"\\N"`, `"0"`, `"a\x00"` and
other strings with a character outside U+0000-U+0020 are NotEmpty. The
non-printing conformance file is also used as a fixture.

**Gate:** examples run from the installed wheel in a clean environment using
only supported imports; the existing 21 framework tests plus new API,
no-raise and predicate tests pass on Python 3.10-3.13; 0/254 Tests and 0/1350
SingleRecord rows claimed complete.

**Status (2026-12-28, branch `step-1a-api-empty-runner`):** implemented; the
Python 3.10-3.12 runs are done by CI (only 3.13 was run locally).

- `bdq_qc.ffdq`: `is_empty`/`is_not_empty` (`empty.py`), `parse_int`/`parse_float`
  and `_or_none` variants (`numeric.py`), `response_matches`/`same_result`
  (`compare.py`), `parse_response_list`/`SourcedResponse` (`response_list.py`),
  `standard_tests()` over the packaged `data/standard_tests.csv` (generated by
  `tools/build_manifests.py`, which also checks it), and on `Registry`:
  `find`, `lookup`, `info` (`TestInfo`, `ArgumentInfo`), `run_test` and
  `unimplemented`.
- No-raise: `Registry.register` returns a guarded callable; an unexpected
  exception is logged and returned as `INTERNAL_PREREQUISITES_NOT_MET` with a
  comment starting `DEFECT_COMMENT`. `NotImplementedError` (a stub) and a call
  that does not fit the signature still raise. The status choice is a decision
  for the maintainers' review.
- `bdq-run`: several CSV files, repeatable `--label`, `-o`, `--summary`,
  NUL-safe reading (`runner/data.py`), stable error `code`s.
- Changes from earlier behaviour: the `[null]` and `[non-printing characters]`
  sentinel mapping is removed (no validation row uses them; they would now be
  NotEmpty strings); version IRIs must be unique within a registry; Amendment
  JSON still compares independent of key order, which is more lenient than the
  Java runner's string comparison.
- Java-derived tests: `NumberUtilsTest`, `ResponseListParserTest` and
  `ResponseComparisonTest` cases, the Empty matrix, and the non-printing file
  as a fixture (`tests/test_api.py`).

### Step 1b — Execution context, providers, and a framework consumer

**Work**

- Design and implement the provider binding of Section 1.1: context object,
  bound registry whose callables keep the RDF-generated signatures, an explicit
  cached-live standard context for arbitrary datasets, and substitute providers
  for development validation. Specify configuration errors, service failures,
  cache ownership, and thread safety in the API documentation.
- Add the recorded-response provider, the development recording tool, and the
  replay provider that fails on an unrecorded request (Section 4), plus HTTP
  fixture support, timeouts, bounded retries, and the thread-safe LRU cache
  with single flight (Section 1.3). Expose required provider names publicly
  and support preflight of missing providers.
- Prove the design with one external consumer: the first cut of the companion
  `py_bdq_workbench` (Section 8, marker WB-A), or a minimal in-repo example if it is not
  yet available, executing a stub Test through a bound registry sequentially,
  in threads, and in worker processes under `fork` and `spawn`, with and
  without distinct-tuple aggregation. Fix the API before any domain Test relies
  on it.

**Java-derived tests:** service timeout, retry and cache cases modeled on the
Java local-server tests (`TestServiceResilience`, `RemoteServiceClientTest`).

**Gate:** consumer examples work without Java or private imports; cache and
single-flight tests pass under concurrency; parallel responses equal
sequential responses; fault injection yields structured responses.

**Status (2026-12-28, branch `step-1b-context-providers`):** implemented.
The in-repo example (`examples/mini_runner.py`,
`examples/stub_provider_tests.py`) was the initial consumer. The companion
workbench's W2 binding/executor now satisfies WB-A. The explicit standard
cached-live context and public provider-requirements preflight described above
remain integration-hardening work; current provider-dependent runs still need
an explicitly bound context.

- `bdq_qc.ffdq.context`: `Context`, `Provider`, `Request`, `Response`,
  `ConfigurationError`, `ServiceUnavailable`, `UnrecordedRequest`.
  `Registry.register_factory`, `bind` and `update` (used by `discover`) give
  bound callables with the unbound signatures.
- `bdq_qc.providers`: `LRUCache` (single flight, brief failure caching, fork
  reset), `HttpProvider`, `RecordingProvider`, `ReplayProvider`,
  `CachedProvider`. API rules are in `docs/providers.md`.
- Tests: concurrency and single flight, retry/backoff, replay failing loudly,
  sequential equal to threads, `fork` and `spawn`, with and without
  distinct tuples, fault injection, and undeclared fields not changing a
  response.
- Not done here: bulk lookup (no provider needs it yet); an HTTP fixture
  server, since transports are injectable and the recorded path is the CI
  path; a CLI for the recorder (library API only).

### Step 1c — Dependency decisions, geospatial spike, and baseline benchmark

**Work**

- Decide and document dependencies for HTTP, date parsing, and spatial work.
  Test that importing and using non-spatial Tests does not require optional
  dependencies.
- **Geospatial decision (moved here from Steps 13 and 16).** Inventory what
  `geo_ref_qc` actually uses: GeoTools shapefile/referencing, proj4j/EPSG
  data, and the remote gazetteer and Getty services. Prototype the Python
  equivalent (for example Shapely and pyproj, or a lighter option) on one
  boundary and one CRS case. For every dataset the Java code or the
  validation data need (country/state boundaries, land and marine areas,
  centroids), decide source, version, size, licence and redistribution
  (package, download script with hash, or user-supplied), and define the `geo`
  extra. Record the decision and any dataset that cannot be redistributed,
  since this fixes wheel size and the shape of the spatial providers.
- Add the 1,000,000-record benchmark of Section 1.3 against a recorded stub
  provider and record the baseline.
- Expose package and BDQ baseline versions and write the initial public API,
  compatibility and deprecation policy for 1.0 (experimental until then).
  Review the API as a whole before Step 2.

**Gate:** dependency and data decisions recorded and reviewed; spatial
prototype passes its two cases; benchmark baseline recorded; API review done.

**Status (2026-12-28, branch `step-1c-dependencies-geospatial-benchmark`):**
implemented.

- Dependencies and datasets: `docs/dependencies.md`. HTTP and date parsing use
  the standard library; spatial work is the optional `geo` extra (Shapely,
  pyproj). No dataset goes in the wheel; Natural Earth data is fetched by a
  pinned-hash script, and World EEZ v11 (CC BY 4.0; Marine Regions kindly asks
  that it not be made available elsewhere) is downloaded, by choice of size and
  provenance. Step 16a builds the fetch command and the
  spatial providers. Open: NADCON grids for NAD27, GBIF centroid licence (unconfirmed),
  Natural Earth baseline versions.
- Spike: `tools/geospatial_spike.py` and `tests/test_geospatial_spike.py`
  (boundary plus buffer in metres, including at 70N, and a UTM to WGS84
  transform). Both cases pass; skipped without the `geo` extra.
- Benchmark: `tools/benchmark.py`, baseline in `benchmarks/baseline-1m.json`
  (1,000,000 records, 20,000 distinct names with skewed repetition, recorded
  stub provider, 4 workers, 4 cores, Python 3.13). Per record: sequential
  about 14,600 records/s (69 s); threads about 9,900/s (the GIL; no gain);
  processes (fork) about 25,900/s. With distinct-tuple aggregation: 250,000
  to 350,000 records/s in every mode (3 to 4 s), so aggregation is the large
  lever, as Section 1.3 expects. Peak memory about 0.4 GB sequential; the
  2.4 GB peak is the example runner holding 1,000,000 futures, not the library.
  Later steps must not regress these without an explanation.
- Versions and policy: `bdq_qc.__version__` and `bdq_qc.BDQ_BASELINE` (checked
  against `baselines/provenance.json`); `docs/api-policy.md` (experimental
  until 1.0). API reviewed as a whole; carried items are listed there.

### Step 1d — MultiRecord metadata and typed responses

**Work:** add `CompletenessValue` and typed response-collection inputs, extend
metadata, stub generation and RDF round-trip export to preserve
`bdqffdq:aggregatesResponsesFrom` and MultiRecord response-typed signatures,
and generate the pinned, reviewable registration table for the 144 mechanical
Measures from RDF, with recognized rule identifiers and upstream GUIDs. Do not
make RDF parsing a runtime dependency of the installed implementations. The
generic engine and its full gate are Step 18.

**Gate:** registration table reviewed; round-trip export tests pass.

**Status (2026-12-28, branch `step-1d-multirecord-metadata`):** implemented.

- `CompletenessValue` (`COMPLETE`, `NOT_COMPLETE`) added. `ActedUpon` takes
  `aggregates=<GUID>` (`bdqffdq:aggregatesResponsesFrom`), exposed in
  `ArgumentInfo.aggregates` and rejected on SingleRecord Tests. `to_rdf()`
  writes it, and `bdq-generate` reads it, so the round trip preserves it.
- The generator types MultiRecord inputs as
  `Sequence[DQResponse[<value type of the aggregated Test>]]` and returns
  `DQResponse[CompletenessValue]` or `DQResponse[int]` from the Specification
  wording; it generates all 144 stubs from the pinned `bdqtest.ttl`.
- Registration table: `src/bdq_qc/data/multirecord_measures.csv`, from
  `tools/build_multirecord_table.py`, with `multirecord_measures()`. 72 count
  Measures (`count_compliant`), 44 `complete_if_all_compliant`, and 28
  `complete_if_all_compliant_or_internal_prerequisites_not_met` (26 Specifications
  use a comma before "otherwise", two a semicolon). Each of 72 SingleRecord Tests has exactly one QA and one count
  Measure. An unrecognized Specification fails the build. For review: the
  QA rules and the vacuous empty-set result remain a Step 18 decision.
- rdflib and Jinja2 moved to the optional `rdf` extra and are imported lazily,
  so an installed implementation does not load RDF code (CI checks the wheel).

### Step 2 — OTHER: empty-value validations and simple Issues

**Tests (7; 51 + 14 non-printing rows; cumulative 7 Tests, 51 + 14 rows)**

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
whitespace-only, control-character-only (including `"\x00"` and
`"\x0e\x0f"`, all Empty) and ordinary strings, and punctuation/numeric-looking
strings.
Add the literal strings `"none"`, `"null"`, `"None"`, and `"NULL"` as NotEmpty
cases. Verify that Issues return `POTENTIAL_ISSUE`/`NOT_ISSUE`, not validation
compliance values.

**Status (2026-12-28, branch `step-2-empty-value-validations`):** implemented.

- `src/bdq_qc/metadata/notempty.py` implements the seven Tests; all are
  registered in `bdq_qc.metadata.registry`. Layering decision: the logic is
  two small helpers (`validate_not_empty`, `issue_if_not_empty`) over the single
  `bdq_qc.ffdq.is_empty`, and each Test is a thin decorated function that names
  its term. Java has no richer generic layer for these Tests, so no more is
  needed. The literals `"none"`/`"null"` are NotEmpty.
- `tests/test_metadata_notempty.py` covers Empty and NotEmpty inputs, Issue
  versus Validation result types, the dataGeneralizations note, and
  reconciliation of GUID, version IRI, Specification and ActedUpon term against
  the pinned RDF.
- Validation data: 51 main + 14 non-printing rows pass (`bdq-run`); the Java
  baseline passes the same 65 rows, so the two agree with no ledger entries.
- `tools/build_manifests.py` now fills `python_module`, `java_reference` and
  `status` from the installed registries and `java_case_manifest.csv`.

**Status (2026-12-28, branch `step-3a-vocabularies`): done.**

- Ten Tests implemented in `bdq_qc.metadata`: `local.py` (dc:type ×2,
  basisOfRecord ×2, occurrenceStatus validation; no service), `gbif.py`
  (establishmentMeans ×2, degreeOfEstablishment ×2, occurrenceStatus
  amendment; provider-dependent factories).
- Layering: `matching.py` holds the shared literal ladder (exact, trimmed,
  punctuation removed, case/space-insensitive, IRI, unique Soundex, one edit,
  unique substring) with the commons-codec simplified Soundex and Levenshtein;
  `authority.py` parses `bdqval:sourceAuthority`; `vocabulary.py` is the
  resolver (`Match` EXACT/ALTERNATE/AMBIGUOUS/NONE) and the per-context
  `VocabularySource` over the `gbif-vocabularies` provider.
- Decisions: an alias claimed by several terms is AMBIGUOUS (Java: last wins in
  a HashMap, nondeterministic) and a fragment fitting several terms is not an
  amendment (Java compared references); `SampleAttribute` (no space) in both
  basisOfRecord Tests (Java's validation list has "Sample Attribute"); an
  authority that does not apply to the Test's term is EXTERNAL; Empty is
  checked before the authority; the Java misspelt `EstabllishmentMeans` address
  stays accepted; the GBIF vocabulary must load for the occurrenceStatus
  amendment, as in Java.
- Recorded answers: `tests/fixtures/gbif_vocabularies.json`, made by
  `tools/record_gbif_vocabularies.py`. `bdq-run --replay NAME=FILE` binds a
  recorded provider and `--live NAME` the live service.
- Validation data: 77 main + 21 non-printing rows pass with the fixture; the Java
  baseline passes the same 98 rows (no ledger entries).
- `tests/test_metadata_vocabularies.py` (126 cases): Java-derived literal,
  trim, IRI, Soundex and edit cases, resolver ambiguity, unavailable
  service, authority applicability, parallel equals sequential, and
  reconciliation with the pinned RDF.

### Step 3a — OTHER: controlled vocabularies, part 1 (shared resolver)

**Tests (10; 77 + 21 rows; cumulative 17 Tests, 128 + 35 rows)**

Implement these validation/amendment pairs:

- `VALIDATION_BASISOFRECORD_STANDARD` / `AMENDMENT_BASISOFRECORD_STANDARDIZED`
- `VALIDATION_DCTYPE_STANDARD` / `AMENDMENT_DCTYPE_STANDARDIZED`
- `VALIDATION_DEGREEOFESTABLISHMENT_STANDARD` /
  `AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED`
- `VALIDATION_ESTABLISHMENTMEANS_STANDARD` /
  `AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED`
- `VALIDATION_OCCURRENCESTATUS_STANDARD` /
  `AMENDMENT_OCCURRENCESTATUS_STANDARDIZED`

**Implementation and Java-derived tests:** build the common vocabulary
resolver with exact, alternate-label, case/whitespace, ambiguity, no-match,
and unavailable-authority behavior. Use local versioned vocabularies where the
standard defines them and a GBIF vocabulary provider where required (recorded
by default). Port the corresponding cases from `DwCMetadataDQTest`, including
local `dc:type` literals, occurrence-status alternatives, and amendment
`NOT_AMENDED` versus `AMENDED` results. Test that each amendment changes only
its specified terms.

**Status (2026-12-28, branch `step-3b-vocabularies`): done.** All 8 Tests are
implemented and all 78 validation rows (62 main, 16 non-printing) pass; the Java
baseline agrees. Decisions:

- Licence Tests need no service: `metadata/license.py` holds the Specification's
  regular expression (full match; the optional `deed`/`legalcode` and language
  suffixes; the CC0 language list has no `mi`) and the informal-name map. Java's
  map is preserved as is, including its odd `CCBYNCD` key (`CCBYNCND` also
  accepted). `AMENDMENT_LICENSE_STANDARDIZED` has no INTERNAL clause, so an empty
  value is `NOT_AMENDED`; amended values end in `/legalcode`.
- Pathway, sex and type status share one validation and one amendment ladder
  (`metadata/gbif_lists.py`) over the 3a `Vocabulary`; the BDQ layer is a thin
  factory per Test. `Vocabulary.fragment` gained `prefix=True` (sex and type
  status match term-name prefixes; pathway keeps the abbreviation and
  longer-than-four-character fragment rule, after a match ignoring case, spaces,
  hyphens and underscores).
- Type status is matched on the first word of each `|` element; amended
  elements keep the rest of the text and are rejoined with ` | `.
- Compliance is by exact, case-sensitive term name. Empty is checked before the
  authority; an unsupported authority or unavailable vocabulary is EXTERNAL.
- `authority.py` gained the Java names "Darwin Core pathway/sex/TypeStatus" and
  the Pathway default "Pathway Controlled Vocabulary List of Terms".
- Tests: `tests/test_metadata_vocabularies_2.py` (Java licence cases and more).

### Step 3b — OTHER: controlled vocabularies, part 2 (license and others)

**Tests (8; 62 + 16 rows; cumulative 25 Tests, 190 + 51 rows)**

- `VALIDATION_LICENSE_STANDARD` / `AMENDMENT_LICENSE_STANDARDIZED`
- `VALIDATION_PATHWAY_STANDARD` / `AMENDMENT_PATHWAY_STANDARDIZED`
- `VALIDATION_SEX_STANDARD` / `AMENDMENT_SEX_STANDARDIZED`
- `VALIDATION_TYPESTATUS_STANDARD` / `AMENDMENT_TYPESTATUS_STANDARDIZED`

**Implementation and Java-derived tests:** reuse the Step 3a resolver without
changing its behavior except through a reviewed shared-helper change. Port the
remaining `DwCMetadataDQTest` cases, especially Creative Commons URL variants,
language/deed/legalcode paths, and malformed URLs, plus pathway, sex and type
status alternatives. Test that each amendment changes only its specified
terms.

### Integration hardening — standard provider context and preflight

**Status: done (2026-12-28).** Public API: `bdq_qc.providers.standard_context`,
`replay_context`, `register_standard_provider`, `standard_provider_names`;
`Registry.register_factory(..., requires=)`, `required_providers`,
`missing_providers`, `check_providers`; `TestInfo.providers`.

**Sequencing:** after Step 18 and before workbench W5a. This is new integration
work, not part of the completed Step 1b status.

**Work**

- Add an explicit standard-context factory for known cached live providers,
  initially `gbif-vocabularies`; later domain steps extend the same factory
  registry. Construction and discovery perform no network I/O, and each worker
  process constructs its own context.
- Expose required provider names on public Test/registry metadata without
  changing RDF-generated Darwin Core signatures. Add a context/preflight helper
  that reports missing provider names before execution.
- Preserve unbound discovery and strict `ConfigurationError` semantics. Normal
  arbitrary-dataset execution uses cached live providers; strict replay remains
  development-only validation tooling with no network fallback.
- Avoid redundant `CachedProvider(HttpProvider(...))` wrapping because
  `HttpProvider` already owns a cache.
- Test construction with fake transports, missing-provider diagnostics,
  duplicate-request coalescing, replay isolation, and installed-wheel imports.

**Gate:** a consumer can configure cached-live arbitrary-dataset execution and
preflight provider requirements entirely through public APIs; development
validation can configure strict replay without network fallback.

### Default source authorities run live (issue #43, PR #44)

**Status: done (2026-12-28).** Maintainer requirement: the source authority is
internal to each Test. It is driven by the Test's own `bdqval:sourceAuthority`
parameter, or by the Test's default when the value is absent or empty; no
caller (`bdq-run`, workbench, GUI) chooses or configures authorities, and a
bare `bdq-run FILE` reports no `unconfigured` rows.

**Design (revises the Execution context paragraph of Section 1.1 and the
integration-hardening work above):**

- *Source authority* (a parameter value, parsed inside the Test) is separate
  from *transport* (how requests are made).
- A Test with no bound `Context` (`Context.unbound()`, the context of
  `discover()`) resolves its own provider through
  `bdq_qc.providers.default_provider(name)`: a process-wide, lazily built,
  cached live `HttpProvider` per name. No network at import or discovery.
- A bound `Context` (recorded replay, fake transport, workbench pooling) is a
  strict development override with no fallback to the live services.
- `requires=` stays informational. `Registry.missing_providers()` on an unbound
  registry reports only names the library has no client for.
- `bdq-run` needs no provider flags; `--replay`, `--replay-dir` and `--live`
  are strict development tooling. `unconfigured` means a genuinely missing
  client, or a name an override context did not supply.

**Audit** (`tests/test_source_authorities.py`, offline, derived from a snapshot
of the TG2 rows that name an authority, `tests/data/authority_audit_rows.csv`,
and from the registry; it cross-checks the snapshot against the real CSVs when
the tdwg/bdq checkout exists):

| Authority | Client, inside the Test |
|---|---|
| `CatalogOfLife:Latest` (default of the 11 name Tests) | ChecklistBank dataset `3LR`, `catalogue-of-life` |
| `CatalogOfLife:317037` (pinned) | ChecklistBank dataset `317037` |
| `marinespecies.org`, `irmng.org` | Aphia REST, `worms`, `irmng` |
| `https://invalid/invalidservice` | `UnsupportedAuthority`, no request, `EXTERNAL_PREREQUISITES_NOT_MET` |
| default of the vocabulary Tests (GBIF vocabularies, license, basisOfRecord...) | `gbif-vocabularies` or local lists |
| `GBIF Vocabulary: Taxonomic Rank` | `gbif-rank-vocabulary` |
| Getty TGN (country/state Tests) | `getty-tgn` |
| WoRMS (terrestrial/marine Test) | `worms`; ISO 3166, EPSG and Natural Earth are local data |

Every Test that has a default authority and is implemented reaches a client.
**Gap (ledger, closed in Step 16b):** `AMENDMENT_COUNTRYCODE_FROM_COORDINATES` (default: 10m-admin-1
boundaries) had no implementation, so its `invalidservice` row was unsupported;
Step 16b implemented it and the audit test's `GAPS` entry is removed (resolved; dataID 549 passes as EXTERNAL_PREREQUISITES_NOT_MET from the Test itself, with no request).
A live check of a bare `bdq-run` (33 rows covering CoL Latest and its pin,
WoRMS, IRMNG, GBIF vocabularies, the rank vocabulary, Getty and the
WoRMS-based terrestrial/marine Test) passed with no flags; strict replay of both
TG2 CSVs is unchanged (1312 pass, 38 unsupported).

**Companion workbench:** the `py_bdq_workbench` plan's provider section
assumes the caller builds and passes a context (and says unbound Tests raise
`ConfigurationError`). It needs revision: the workbench should run Tests
unbound for normal runs and bind a context only as a development override.
That repository is not changed from here.

### Step 4 — OTHER: conditional default and response-counting Measures

**Status (2026-12-28, branch `step-4-conditional-default-counting`): done.**
All 5 Tests are implemented and all 23 validation rows (21 main, 2
non-printing) pass; the Java baseline agrees. With the earlier steps, the
validation data gives 211 + 53 passing rows. Decisions:

- `metadata/conditional.py`: `FILLED_IN` with the `bdqval:defaultOccurrenceStatus`
  Parameter (default `present`, an Empty value means the default, a given value
  is used as is) only when `dwc:occurrenceStatus`, `dwc:individualCount` and
  `dwc:organismQuantity` are all `bdqval:Empty`; otherwise `NOT_AMENDED`.
- `metadata/counting.py`: the four Measures take `Sequence[SourcedResponse] | None`
  (Response plus its Test GUID), never strings or bare Responses. `None` or an
  empty sequence counts 0. A caller error raises `ResponseCollectionError`
  (not a count): a non-sequence, a bare or null entry, a GUID that is not a
  SingleRecord Validation (the three validation Measures) or Amendment Test,
  a GUID given twice (case-insensitive), or a status/result that does not fit
  the Test type (Validation: RUN_HAS_RESULT with a `ComplianceValue` or a
  prerequisites-not-met status; Amendment: AMENDED/FILLED_IN with a term-to-string
  dict, or NOT_AMENDED/prerequisites with no result). `NOT_RUN` Responses are
  accepted and not counted. The result is an exact `int`; the comment follows
  Java (`N of M Tests run on the record had ...`).
- `bdq-run` parses the data's ` | `-separated text into `SourcedResponse`s for
  any argument typed so, and reports unparsable text as outcome `error`, code
  `malformed_input`.
- Discrepancies, for the maintainers (none changed here): (1) the
  Specification and Expected Response say `INTERNAL_PREREQUISITES_NOT_MET if
  dwc:occurrenceStatus is bdqval:NotEmpty`, but Java and every data row (566-568,
  1346) return `NOT_AMENDED`; the data is followed. (2) The Java Measures take
  bare, possibly null Responses and skip nulls and `NOT_RUN`, and cannot detect
  repeated Tests or wrong-kind Responses; Python identifies Responses by Test GUID
  and rejects these. (3) The Examples in the Test table show
  `Response.result=dwc:occurrenceStatus="present"`, the data uses JSON.
- `tests/test_metadata_counting.py` (58 cases): Java cases ported (default
  Amendment, counts of 2/1/2 of 5, `2 of 4` amendments, no Tests run), plus
  duplicate and foreign GUIDs, malformed lists, every result state, quoted JSON
  and runner parsing.

**Tests (5; 21 + 2 rows; cumulative 30 Tests, 211 + 53 rows)**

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

**Downstream milestone:** in the separate workbench project, add OTHER
validation-data cases exercising vocabulary amendments and post-amendment
Measures with targeted development recordings, using Java workbench output as
a reference. `ISSUE_ANNOTATION_NOTEMPTY` was implemented in Step 17.

### Step 5 — TIME: parsing kernel, presence, and atomic ranges

**Status (2026-12-28, branch `step-5-time-kernel`): done.** All 9 Tests are
implemented and all 147 validation rows (130 main, 17 non-printing) pass; with
the earlier steps the validation data gives 341 + 70 passing rows, and no row
that passed before changed. Decisions:

- `date/integers.py`: `parse_int32` wraps the strict `ffdq.parse_int` (optional
  sign, whitespace up to U+0020, integer-valued decimal or scientific notation
  such as `29.0` and `1E2`) and limits values to 32 bits as Java does.
- `date/civil.py`: `CivilDate`, a proleptic Gregorian day with astronomical
  years (year 0 is 1 BCE, up to 999,999,999 as in Java), leap years and
  ordinals; `datetime.date` is not used because it cannot hold these years.
- `date/interval.py`: `DateInterval.parse` reads an `eventDate` into an
  inclusive day range (ISO dates, `yyyy-mm`, `yyyy`, ordinal `yyyy-ddd`, basic
  `yyyymmdd`, signed long years, `NNN BCE` and `-NNN`, time of day and offset
  validated and discarded, ranges with `/` including `yyyy-mm-dd/dd`,
  `/mm-dd` and `yyyy-mm/mm`). It raises `EmptyDateError`, `DateParseError` or
  `DateOrderError`. The intervals also give `contains`, `overlaps`,
  `duration_days` and `to_string`; Step 7 builds on them.
- `date/temporal.py`: the nine Tests. A day, month or year that is not an
  integer is NOT_COMPLIANT for `*_STANDARD` and `STARTDAYOFYEAR`/`ENDDAYOFYEAR`
  (but IPNM when empty), IPNM for `DAY_INRANGE` and `YEAR_INRANGE`, as the
  specification and the data say. `bdqval:latestValidDate` defaults to the
  current year (injectable clock for tests). `NULL`, `none` etc. are data.
  Roman and name months are Step 6 concerns; here they are just not integers.
- Tests: `test_date_numeric.py`, `test_date_interval.py`,
  `test_date_temporal.py` port the Java cases (NumberUtilsTest,
  LocalDateIntervalTest, DwcEventDQTest) and replay two recorded Java 3.2.1
  tables (`tests/data/time_java_parity.jsonl`, 3,130 rows of the nine Tests;
  `event_date_java_parity.jsonl`, 1,136 event date texts). In each table a
  row marked `python` records an intentional difference with its reason; the
  Python tests do not need Java.
- Discrepancies, for the maintainers (none changed here): (1) `DAY_INRANGE`:
  the specification gives IPNM for day 29 to 31 with a month that is not an
  integer from 1 to 12, but Java returns NOT_COMPLIANT for an integer such as 13
  or 0; the specification is followed (no data row covers it). (2)
  `STARTDAYOFYEAR_INRANGE`/`ENDDAYOFYEAR_INRANGE` with 366: Java builds a
  four-digit year string, so a leap year before 1000, after 9999 or
  non-positive (`0800`, `-0004`, `2000 BCE`) is NOT_COMPLIANT; the
  specification (leap year gives COMPLIANT) is followed. (3) Java accepts a
  trailing `/` in a range (`2020/2021/`), time zone names (`UTC`, `GMT`),
  lower-case `z`, hour 24 with minutes, a fraction separator without digits
  (`T10:30:15.`) and a date offset beyond 18:00; Python rejects them. (4) Java's
  number parsing goes through `Double` and accepts forms such as `1.0d`,
  hexadecimal floats and non-ASCII digits (`٣`); Python accepts ASCII
  notation only. (5) Java's `LocalDateInterval.toString` prints BCE years off by
  one (`2001` for -2000) and `2020/2021` for whole-year ranges; `to_string`
  uses signed ISO years and full dates.

**Tests (9; 130 + 17 rows; cumulative 39 Tests, 341 + 70 rows)**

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

**Tests (2; 12 + 4 rows; cumulative 41 Tests, 353 + 74 rows)**

- `AMENDMENT_DAY_STANDARDIZED`
- `AMENDMENT_MONTH_STANDARDIZED`

**Implementation and Java-derived tests:** port all corresponding definition
and implementation cases. Include ambiguous values, out-of-range values,
already standard values, valid transpositions, leap-day contexts, and empty
results. Assert the exact changed-term mapping and preservation of unrelated
input terms.

**Status (2026-12-28, branch `step-6-day-month-amendments`): done.** Both
Tests are implemented in `date/amendments.py`; all 16 validation rows (12
main, 4 non-printing) pass, giving 353 + 74 passing rows with both TG2
validation CSVs, and no row that passed before changed. Decisions:

- Each Test takes only its own term, so there is no day/month transposition and
  no leap-day context in either (the plan text above anticipated them; the
  specifications and Java do not have them). The result holds only the acted-upon
  term, so unrelated input terms cannot change. An Amendment that changes
  nothing is NOT_AMENDED, with no result, as Java.
- Day: English number words and ordinals (`one`, `twenty one`, `first`), an
  integer with sign, padding, whitespace or decimal/scientific form (`05`,
  `29.0`), and an integer followed by text (`23rd`, `5)`) are AMENDED when the
  result is 1 to 31; `3rd Wednesday` (ordinal then a word) is ambiguous. Roman
  numerals are not days (`IV`, `X` are NOT_AMENDED, as the data say).
- Month: padded or decimal integers, Roman numerals I to XII (any case, a
  trailing `.` or `,`), English number words one to ten and Chinese numerals
  are AMENDED when the result is 1 to 12. Month names and abbreviations in any
  language are NOT_AMENDED, as in Java (see discrepancy 1).
- Tests: `test_date_amendments.py` ports DwcEventDQTest and
  DwCEventDQTestDefinitions and replays recorded Java 3.2.1 results
  (`tests/data/amendment_java_parity.jsonl`, 245 inputs; a row marked `python`
  records an intentional difference and its reason). The recording is made with
  a scratch Java program that calls `DwCEventDQ`; Python tests do not need Java.
- Discrepancies, for the maintainers (none changed here): (1) the month
  specification's Notes say implementations should translate unambiguous month
  names and abbreviations, but Java (and its tests) give NOT_AMENDED for
  `January`, `Jan.`, `Fevrier`; Java is followed, and the data need no names.
  (2) Java's month words one to ten work but `eleven` and `twelve` do not (the
  last two branches test `^one$` again). (3) Java does no range check on the
  month it reads from text, so `十三` gives 103, `13月` 13 and `0月` 0 (AMENDED);
  Python requires 1 to 12 as the specification does. (4) Java removes every `.`
  and `,` from a month, so `1.5` gives 15, `4,5` gives 45 and `1.0.` gives 10;
  only trailing ones are removed here. (5) Java's day words include `thirtytwo`
  and `thirtysecond` (AMENDED 32, outside 1 to 31) and map the misspelling
  `twenteth` to 21; neither is accepted here. `twentieth` and `thirtieth` are
  not recognized by either. (6) The day ambiguity guard covers only `dd(st|nd|rd|th)
  Word`: `5th Fri.` and `12 January` are AMENDED to 5 and 12 in both, although
  the specification calls text such as `5th Friday` ambiguous. (7) Java parses
  non-ASCII digits (`٣`, full-width `３`) as integers; Python does not (as Step 5).
  (8) The Java `@ProvidesVersion` of the day Test is 2023-09-18; the RDF version
  2026-11-20 is used. (9) Java returns an empty map where Python has no result.

### Step 7 — TIME: eventDate interpretation, range, standardization, and duration

**Status (2026-12-28, branch `step-7-eventdate`): done.** All 4 Tests are
registered (45 SingleRecord Tests); conformance on both TG2 validation CSVs is
407 + 81 rows passing, no regression.

- `date/eventdate.py` has the four Tests; `date/verbatim.py` is a scoped Python
  port of Java `DateUtils.extractDateFromVerbatimER` used by the Amendment.
- STANDARD: Empty gives IPNM; the kernel's `DateInterval.parse` decides
  COMPLIANT. INRANGE: `bdqval:earliestValidDate` defaults to `1582-11-15`,
  `latestValidDate` to the last day of the current year (injectable clock); the
  event interval must lie within the bounds (day granularity). Invalid bounds
  give IPNM.
- Amendment: valid values are NOT_AMENDED; otherwise a DATE or RANGE from the
  verbatim parser is AMENDED (`{"dwc:eventDate": ...}`); ambiguous, suspect or
  unparseable text is NOT_AMENDED.
- Measure: whole dates count `duration_days * 86400`; timestamps use the
  wall-clock difference (offsets ignored, as in Java) with exact fractional
  hours and minutes; `T24` is next-day midnight; a mixed date/timestamp range,
  or an end before the start, is IPNM. **Leap seconds are never counted and
  second `60` is rejected by every Test** (the kernel's rule).
- Tests: `test_date_eventdate.py` (TG2 rows, leap seconds, defaults) and the
  Java recording `tests/data/eventdate_java_parity.jsonl` (1216 inputs: all
  four Tests from the Java 3.2.1 oracle; `python` rows carry a `note`).
- **Deferred to Step 8** (reported NOT_AMENDED here): the verbatim families not
  ported. Step 8 ported them (see its status block).
- Discrepancies with Java, for the maintainers: (1) Java's measure fails on
  hour-only times (`T00`); Python accepts them. (2) Java reads `T24`, `T24:00`
  as hour 0 of the same day and its STANDARD rejects `T24:00:00`; the kernel
  accepts it and the measure treats it as next-day midnight. (3) Java drops
  fractional hours and minutes. (4) Java's measure accepts `T17:00` abbreviations
  and `+HHMM` after seconds; the kernel rejects them. (5) Lower-case `t`: Java
  STANDARD is COMPLIANT but INRANGE NOT_COMPLIANT; the kernel rejects it
  everywhere. (6) `Z[UTC]` zone ids are not supported. (7) Java leaves the
  amendment state null (NOT_RUN) for suspect text; Python gives NOT_AMENDED.
  (8) Java INRANGE throws a NullPointerException for invalid bounds; Python
  gives IPNM. (9) Java ignores time zones in the measure, and so does Python
  (documented limitation). (10) Java returns an empty map for no amendment.
  (11) A reversed same-day time range is COMPLIANT for STANDARD (day level) but
  IPNM for the measure.

**Tests (4; 54 + 7 rows; cumulative 45 Tests, 407 + 81 rows)**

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

**Status: implemented** (`bdq_qc.date.construct`, plus the verbatim families
deferred from Step 7: `cleanmonth.py`, `javafmt.py`, `month_names.py`,
`verbatim_tail.py`; `DateInterval.to_string(year_of_era=True)`). `bdq-run` on
both TG2 files: 456 + 85 rows pass, no regression, new rows all pass.

- Verification: the Java 3.2.1 oracle (read-only) was run on a 45,566-string
  corpus for the verbatim reader (102 intentional differences, below) and on
  14,500 fuzzed inputs for the four Tests (0 differences). Recordings:
  `tests/data/verbatim_java_parity.jsonl` (3846 rows) and
  `tests/data/construct_java_parity.jsonl` (290 rows), replayed by
  `tests/test_date_construct.py`.
- Discrepancies with Java and the specifications, for the maintainers:
  (1) FROM_VERBATIM: the specification says NOT_AMENDED for text that cannot be
  read, but Java and the TG2 data (row 682) give IPNM; followed the data.
  (2) Java returns an empty map for no change, Python no value.
  (3) Java `@ProvidesVersion` dates (2024) differ from the RDF versions.
  (4) The Java YMD specification text has the typo "INTERNAL _PREREQUISITES_NOT_MET".
  (5) Python `DateInterval` rejects time-zone names and offsets that Java's
  `LocalDateInterval` accepts in 71 corpus strings, and accepts `T24:00`
  (31 strings) that Java rejects.
  (6) Java's `DateTimeFormatterBuilder...toFormatter()` ignores the `withLocale`
  calls, so the 17 "locales" of the verbatim reader all read English (the JVM
  default); the port is English only.
  (7) `cleanMonth` has typos that change results (`Februaryy`, `Sepember`);
  reproduced, since Java does not parse the cleaned text for those families.
  (8) Java formats years as year-of-era (`0000` gives `0001`, `-2000` gives
  `2001`); reproduced for verbatim results. YMD rejects `-2000` and two-digit years.
  (9) The regex `[ ]*{0,1}` is accepted by Java as `[ ]*`.
  (10) EVENT_FROM_EVENTDATE: `includesLeapDay` builds `<year>-02-29`, so years 0
  to 999 never count a leap day; the year scale test follows.
  (11) YEARSTART: the spec says "less than"; Java (and Python) accept equal
  days and reject only end before start.

**Tests (4; 49 + 4 rows; cumulative 49 Tests, 456 + 85 rows)**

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

**Status: implemented** (`bdq_qc.date.consistency`, `bdq_qc.date.otherdate`; the
kernel helpers `within_a_year` and `has_resolution_day_or_finer` in `construct.py`
are now public). `bdq-run` on both TG2 files: 534 + 92 rows pass, no regression,
new rows all pass.

- Verification: the Java 3.2.1 oracle (read-only) was run on about 5,900 corpus
  strings for the standard and amendment, 5,000 fuzzed range inputs and 10,000
  fuzzed consistency inputs. Recordings (replayed by
  `tests/test_date_consistency.py`): `consistency_java_parity.jsonl`,
  `otherdate_{standard,inrange,amendment}_java_parity.jsonl`; a `python` plus
  `note` field marks each intentional difference.
- Discrepancies with Java and the specifications, for the maintainers:
  (1) DATEIDENTIFIED_INRANGE: with an empty eventDate or `includeEventDate`
  false, Java tests whether the identified interval *overlaps* the bounds; the
  specification says "between ... inclusive", so Python requires containment.
  (2) Unparseable bounds: Java gives `EXTERNAL_PREREQUISITES_NOT_MET`, or a
  NullPointerException when the event is not compared; Python gives IPNM (as in
  Step 7).
  (3) `includeEventDate` is compared case-insensitively and untrimmed in Java; any
  value other than `false` (including empty) is true. Reproduced.
  (4) EVENT_CONSISTENT: Java throws NumberFormatException on a non-integer day,
  startDayOfYear or endDayOfYear (and on values over 2^31-1), and a
  NullPointerException for ordinal-date ranges and ranges with a time
  (`extractDate()` returns null); Python gives NOT_COMPLIANT. For a same-day time
  range with a startDayOfYear/endDayOfYear Java gives IPNM; Python compares the day of year.
  (5) Java compares the start day of year with itself (a no-op); Python omits it.
  (6) Java `@ProvidesVersion` dates (2024) differ from the RDF versions.
  (7) AMENDMENT_DATEIDENTIFIED_STANDARDIZED: Java returns an empty map for no change,
  Python no value; the yyyy-dd-mm swap is not in the specification text, only in Java.
  (8) The kernel differences of Steps 5-8 (time-zone names, `T24:00`) carry over.

**Tests (4; 78 + 7 rows; cumulative 53 Tests, 534 + 92 rows)**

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

**Status: implemented** (`bdq_qc.sciname.{notempty,identifier,polynomial,parser}`).
`bdq-run` on both TG2 files: 613 + 112 rows pass (was 534 + 92), no regression.

- Verification: `tools/java_oracle/NameOracle.java` runs the Java 3.2.1 sci_name_qc
  (with the shaded GBIF name-parser 3.8.5) as an oracle. Recorded results are in
  `tests/data/sciname_{id,parse,polynomial}_java_parity.jsonl`; the name-parser port
  matches Java on every one of about 2,100 corpus names and about 45,000 fuzzed names.
- The parser (`parser.py`) is a port of `ParsingJob` limited to genus, specific and
  infraspecific epithets, uninomial and rank; its regexes and tables are generated
  (`tools/gen_gbif_data.py`, `_gbif_data.py`) from the Java classes and translated to
  stdlib `re`. Authorship splitting, name types, warnings and nomenclatural-code
  determination are not ported (they cannot change those fields).
- Discrepancies: (1) for a name the parser cannot parse, Java logs and returns state
  `NOT_RUN` with no value; Python returns `NOT_COMPLIANT`, as the specification says
  ("otherwise NOT_COMPLIANT"). (2) Java splices dwc:specificEpithet and
  dwc:infraspecificEpithet unescaped into a regex; an invalid pattern throws there and
  `ValueError` here (an unexpected-exception defect response), and Java-only syntax
  (inline flags, POSIX classes, `\p{L}`) is not translated. (3) Java's parse timeout
  (1 s) is not reproduced. (4) `\p{Lu}`/`\p{Ll}` follow the Python Unicode database.
  (5) The parser needs only stdlib `re`; the `regex` module was not required.
  The Java unit tests `testValidationPolynomialConsistent` are covered by the
  oracle corpus and the TG2 rows.
**Tests (9; 79 + 20 rows; cumulative 62 Tests, 613 + 112 rows)**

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

**Status: implemented** (`bdq_qc.sciname.{rank,rank_vocabulary,higher_taxon,authority}`).
`bdq-run` on both TG2 files with strict replay: 700 + 128 rows pass (was 613 + 112), no
regression, no row unattainable.

- Providers (standard, cached live): `gbif-rank-vocabulary` (rank.xml), `catalogue-of-life`
  (ChecklistBank; one request a second), and `gbif-species`, `worms`, `irmng` for named
  authorities. The `*_FOUND` Tests require only `catalogue-of-life`; the others raise
  `ConfigurationError` when named without their provider. APNI, `GBIF_ARBITRARY` and
  unknown authorities are EXTERNAL_PREREQUISITES_NOT_MET.
- Fixtures: `tests/fixtures/gbif_rank_vocabulary.json` and `name_catalogue_of_life.json`,
  recorded 2026-12-28 by `tools/record_name_authorities.py` from rs.gbif.org and
  ChecklistBank dataset 3LR; the live answers agreed with every TG2 expectation (for
  example Metazoa, Magnoliophyta, Nymphalidae as order and Scincidae as genus are not
  found; Magnoliopsida is found although it also has a synonym record). Unit tests use
  fake transports for GBIF species, WoRMS and IRMNG (no recording of those services).
- Discrepancies from Java (also in `tests/manifests/discrepancy_ledger.csv`):
  (1) `RankAuthorityLoader` loops over a child count that includes whitespace nodes and so
  loads only about the first two titles of each preferred/alternative group; Python loads
  all titles. (2) Java falls back silently to a hard-coded list when rank.xml cannot be
  read; Python reports EXTERNAL_PREREQUISITES_NOT_MET. (3) The amendment lowercases the
  untrimmed value in Java and does not accept the default authority name; Python trims,
  folds case, and accepts the same authority names in both Tests (case and spaces ignored);
  a title shared by several identifiers is NOT_AMENDED. (4) For a GBIF checklist other than
  the Backbone Java searches rank Order whatever the Test; Python uses the Test's rank.
  (5) Java adds a "similar names" comment from a fuzzy COL search to NOT_COMPLIANT; Python
  does not. (6) Results beyond the first 100 are not paged. (7) APNI is out of scope.
  (8) The acted-upon parameter of the six `*_FOUND` functions is named `value`.

**Tests (8; 87 + 16 rows; cumulative 70 Tests, 700 + 128 rows)**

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

**Tests (5; 92 + 9 rows; cumulative 75 Tests, 792 + 137 rows)**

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

**Status (2026-12-28, branch `step-12-name-resolution`):** implemented in
`bdq_qc.sciname.resolution` (Tests), `name_usage` (Catalogue of Life, WoRMS and IRMNG
usages) and `authorship` (port of the ICZN author-name comparator). Strict replay of both
TG2 CSVs: 792 + 137 rows pass (the 92 + 9 new rows included), no regression, no row
unattainable. The recordings (`name_catalogue_of_life.json`, new `name_worms.json` and
`name_irmng.json`) come from `tools/record_name_authorities.py`; only the Catalogue of
Life provider is declared required. Discrepancies from Java (also in the ledger): (1) the
authorship is split from `dwc:scientificName` by a heuristic, Java uses GNI and then the
GBIF parser; (2) no fuzzy similar-names request (comment only); (3) only the ICZN
comparator exists, which is all Java ever reaches; (4) a single match whose id differs from
a non-empty `dwc:taxonID` is COMPLIANT (Java leaves the state unset); (5) the rule that
skips a synonym of an already matched taxon compares values, Java compares boxed
Integers with `==`; (6) a WoRMS/IRMNG scientificNameID counts as found only if the
record exists (Java: any integer); (7) the WoRMS/IRMNG `VALIDATION_SCIENTIFICNAME_FOUND` is a
plain exact-name-and-authorship check; (8) GBIF and APNI are EXTERNAL_PREREQUISITES_NOT_MET
in these Tests, and `VALIDATION_CLASSIFICATION_CONSISTENT` supports only Catalogue of Life.

**Downstream milestone:** execute real records containing synonyms, ambiguous
names, higher classification, and existing identifiers in the separate
workbench project. These arbitrary real-record runs use cached live
authorities; targeted recorded responses remain on the validation-data gate.
Report live-authority parity separately from deterministic conformance tests.
This completes the 22 core
SingleRecord NAME Tests; their associated MultiRecord Measures are registered
in Step 18.

### Step 13a — SPACE: presence, numeric, and pairwise rules

**Tests (16; 155 + 31 rows; cumulative 91 Tests, 947 + 168 rows)**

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

**Implementation and Java-derived tests:** port numeric and pairwise-order
cases from `DwCGeoRefDQDefinitionsTest`, `GeoUtiltsTest`, and relevant
integration tests. Include decimal comma versus point, scientific notation,
NaN/infinity, zero/zero, signed zero, out-of-range coordinates, uncertainty
bounds, and min/max equality. No spatial dependency is needed in this step.

**Status (2026-12-28, branch `step-13a-space-numeric`):** implemented in `bdq_qc.georef`
(`presence`: the six NotEmpty Tests; `ranges`: the range, zero and ordering Tests; `number`:
the numeric reading), reusing and extending `bdq_qc.ffdq.parse_float` (new `allow_overflow`).
Strict replay of both TG2 CSVs: 947 + 168 rows pass, no
regression. `tools/java_oracle/SpaceOracle.java` and `tools/gen_space_parity.py` record 3866
Java outcomes (`tests/data/space_java_parity.jsonl`; decimal comma, scientific notation,
NaN/Infinity, signed zero, huge magnitudes, line terminators, parameters); all agree except
one documented discrepancy. Behavior kept from Java: a value is a number only if it is ASCII
digits, `.` and `-` (so `1e2`, `+5`, `12,5` are IPNM), a magnitude beyond the double range is
infinity, a leading or trailing line terminator makes a value non-numeric, depth Tests give
IPNM for a negative number, `dwc:country` Empty with `dwc:countryCode` exactly `XZ` is
COMPLIANT. Discrepancies: (1) in `VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH` and
`VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION` Java reads the maximum with
`Double.parseDouble` alone (so `1e2`, `+5`, `NaN`, `Infinity` pass there); both values use
the same strict reading here, as the Tests' text requires; (2) a parameter that is not a
number gives IPNM (Java's framework would fail before the Test runs); (3) Java's
unreachable BioGeomancer comment for an uncertainty of 301 is not reproduced. Responses'
comments are new text.

### Step 13b — SPACE: country codes and datum handling

**Tests (4; 38 + 7 rows; cumulative 95 Tests, 985 + 175 rows)**

- `VALIDATION_COUNTRYCODE_STANDARD`, `VALIDATION_GEODETICDATUM_STANDARD`,
  `AMENDMENT_GEODETICDATUM_STANDARDIZED`,
  `AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT`.

**Implementation and Java-derived tests:** port country-code, datum, and CRS
cases, using the dataset and CRS decisions made in Step 1c. Include unknown and
equivalent CRS labels and user-defined `ZZ`/`XZ` country codes. Add
datum-standard cases to fill the gap explicitly noted in the Java definitions
suite.

**Status (2026-12-28, branch `step-13b-countrycode-datum`):** implemented in `bdq_qc.georef`
(`country`: `VALIDATION_COUNTRYCODE_STANDARD`; `datum`: the three datum Tests). The geographic
EPSG name and code tables and the datum-error grid of Java's `GEOUtil` are data files
(`src/bdq_qc/data/epsg_geographic.json`, `datum_error_grid.json`) generated by
`tools/gen_datum_data.py` with `tools/java_oracle/DatumOracle.java dump`; there is no GeoTools
dependency. `tools/gen_datum_parity.py` records 22378 Java outcomes
(`tests/data/datum_java_parity.jsonl`); all agree except the documented discrepancies, and
`tests/test_georef_datum.py` asserts that these are the only differences. Strict replay of both
TG2 CSVs: 985 + 175 rows pass, no regression. Discrepancies (also in the discrepancy ledger):
(1) Java's country list has the typo `TLa`, so `TL` is NOT_COMPLIANT there, COMPLIANT here;
(2) `VALIDATION_GEODETICDATUM_STANDARD` accepts every code of the GeoTools tables, including
GeoTools-internal ones such as `EPSG:62026405`, as Java does; (3) in
`AMENDMENT_GEODETICDATUM_STANDARDIZED` Java's branch for a bare `4326` compares with the
literal `^4326$` and never runs, so `4326` is NOT_AMENDED, and names with parentheses or
datum-only names are NOT_AMENDED because Java treats the input as a regular expression;
(4) in `AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT` Java throws for an unreadable uncertainty or
coordinate or an out-of-grid index and reads NaN as 0; here the result is FILLED_IN with a
comment. The Step 13a depth/elevation discrepancy (1) is filed as FilteredPush/geo_ref_qc#11
and is in the ledger. The datum-standard gap in the Java suite is filled by
`test_datum_standard_codes_and_forms`.

**Issue #32 (folded in):** `bdq-run` checks the providers a Test needs before running it and
reports a row without them as outcome `unconfigured` (code `provider_unconfigured`, naming
the providers), counted separately in the summary with a stderr hint; `--replay-dir DIR`
configures replay providers from the standard fixture names (`gbif_vocabularies.json`,
`gbif_rank_vocabulary.json`, `name_catalogue_of_life.json`, `name_worms.json`,
`name_irmng.json`, `getty_tgn.json`). Replay stays strict (no network fallback); `--replay` and `--live`
take precedence over the directory.

### Step 14 — SPACE: verbatim coordinate, depth, and elevation Amendments

**Tests (3; 43 + 3 rows; cumulative 98 Tests, 1028 + 178 rows)**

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

**Status (2026-12-28, branch `step-14-verbatim`):** implemented in `bdq_qc.georef`
(`verbatim_coordinates`: `AMENDMENT_COORDINATES_FROM_VERBATIM` and the port of `GEOUtil`'s
`parseVerbatimLatLongToDecimalDegree` and `simplifyVerbatimCoordinate`; `verbatim_range`: the
depth and elevation Amendments; `javanum`: Java's `Double.parseDouble`, `Float.parseFloat`,
`Double.toString` and `NumberFormat`, so that exact decimal strings agree). Values are
strings or None. `tools/gen_verbatim_amendment_parity.py` with `VerbatimOracle.java` records
36287 Java outcomes (`tests/data/verbatim_amendment_java_parity.jsonl`: the Tests, and
`PARSE`/`SIMPLIFY` for the `GEOUtil` helpers); `tests/test_georef_verbatim.py` asserts that the
differences below are the only ones. Strict replay of both TG2 CSVs: 1028 + 178 rows pass, no
regression. Discrepancies (also in the discrepancy ledger): (1) Java's `NumberFormat` groups
thousands by locale, so 5000 ft is `1,524` m; the port emits `1524` (an ungrouped decimal
string is a valid `dwc:minimumDepthInMeters`; compared after removing the commas, all rows
agree); (2) Java throws NumberFormatException (an empty string between hyphens, a unit suffix
the number pattern accepts but the unit pattern does not), NullPointerException (an
out-of-range value with a hemisphere letter such as `999N`) or IllegalStateException (`10 20'
30''N`) on inputs it should reject; here the result is NOT_AMENDED; (3) a leading minus in
degrees and minutes is read as Java does (`-10 20` is -27.0, a Java defect); (4) the elevation
single-yard and single-mile patterns contain a stray `}` and never match (`15 yd` is
NOT_AMENDED); (5) the centimetre conversion goes through a float and so yields
`0.01100000023841858` for `1.1 cm`, as Java does; (6) Java marks the verbatim term ActedUpon,
but the published standard lists verbatimDepth, verbatimElevation and the verbatim coordinate
terms as Consulted, which the port follows; (7) Java's regular expressions backtrack
catastrophically on very long digit strings (hours for 400 digits and a unit), which the
recorded cases avoid.

### Step 15 — SPACE: country/state authorities and consistency

**Tests (5; 40 + 9 rows; cumulative 103 Tests, 1068 + 187 rows)**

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

**Status (2026-12-28, branch `step-15-country-state`):** implemented in `bdq_qc.georef`:
`countrylookup` (Java's `CountryLookup` and the Natural Earth admin-0 name filter; the name
tables are generated by `tools/gen_country_data.py` and ship in the wheel, a decision for these
small public-domain tables; the geometries stay a Step 16a download), `source_authority`
(`GeoRefSourceAuthority`), `gazetteer` (the `Gazetteer` interface and `TgnGazetteer`, the Getty
TGN client of `GettyLookup`/`GettyTGNObject` on the `getty-tgn` provider) and `country_state`
(the five Tests). The four Getty-dependent Tests are registered with `requires=(getty-tgn,)`;
the amendment is local. The standard builder for `getty-tgn` is a cached live provider with
`min_interval=0.1`. `tools/record_getty_tgn.py` recorded `tests/fixtures/getty_tgn.json`
(2026-12-28; the network was available), replayed strictly by `bdq-run --replay-dir`.
`CountryOracle.java` and `tools/gen_country_parity.py` record 20875 Java outcomes for the local
logic (`tests/data/country_java_parity.jsonl`); the Getty logic is tested with a fake transport
(single request, cache, outage, parentage fallback, ambiguity). Strict replay of both TG2 CSVs:
1068 + 187 rows pass, no regression (95 unsupported remain). Discrepancies: (1) Java's
`codeTwoLetterMatched` also accepts alpha-3 and numeric codes, so Java leaves `USA` and `036`
NOT_AMENDED and amends `aus` to `AUS`; the port gives the alpha-2 code (US, AU); (2) Java's
`lookupParent` swallows service failures and returns an empty parent, giving NOT_COMPLIANT, and
`getPreferredCountryName` and `lookupPrimary` swallow errors; the port reports
EXTERNAL_PREREQUISITES_NOT_MET; (3) `extractNationFromParentage(...).trim()` throws a
NullPointerException without a nation atom; the port treats it as no name; (4) GeoTools' ILIKE
parser throws on a trailing backslash (the port returns not found), and an apostrophe breaks
the CQL filter (not found); (5) `VALIDATION_STATEPROVINCE_FOUND` compares the authority to the
full TGN name only, so the accepted alias "Getty TGN" is EXTERNAL in Java, and an empty
authority is EXTERNAL there rather than defaulted; the port defaults both and accepts the
alias, as the other Tests do; (6) `VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT` rejects a country
that `strip()` changes through a reference comparison; the port compares by value after a
Java-style strip (Java's whitespace excludes U+00A0, U+2007, U+202F and U+0085); (7) the
CountryLookup table has no `TLa` problem for Timor-Leste (it is "East Timor", TL), unlike
Step 13b's list; (8) a single TGN match is accepted whatever its name (count 1), and the
parentage test is a plain substring match (so "Niger" matches the parentage of a Nigeria
subdivision); both are mirrored from Java; (9) Java caches answers in a process-wide singleton,
the port per provider; (10) the Getty service is http only and its answers change over time, so
the fixture is a dated snapshot.

### Step 16a — SPACE: spatial consistency and center-of-country

**Tests (4; 51 + 6 rows; cumulative 107 Tests, 1119 + 193 rows)**

- `VALIDATION_COORDINATESCOUNTRYCODE_CONSISTENT`
- `VALIDATION_COORDINATESSTATEPROVINCE_CONSISTENT`
- `VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT`
- `ISSUE_COORDINATES_CENTEROFCOUNTRY`

**Implementation and Java-derived tests:** port geometry, point-in-polygon,
distance/buffer, EEZ/land, and centroid cases from the SPACE definition,
geometry, shapefile, and integration suites. Use the pinned geometries and
explicit CRS handling decided in Step 1c. Include points exactly on
boundaries, near-antimeridian and polar points, marine/terrestrial ambiguity,
invalid datum prerequisites, and multiple candidate countries/states. Compare
geometries with documented case-specific tolerances.

**Status (2026-12-28, branch `step-16a-spatial`):** implemented in `bdq_qc.georef`:
`shapefile` (a pure-Python .shp/.dbf reader; the polygon reader needs Shapely and NumPy, which
Shapely brings), `geodata` (the pinned dataset list with SHA-256s, the `bdq-qc-data fetch|path|
status` command, the layer cache, and Java's `ILIKE` and `DWITHIN`), `worms_habitat` (the WoRMS
match and habitat flags of `WoRMSService.validate`/`habitatFor`) and `space_consistency` (the four
Tests; the terrestrial/marine Test is a factory registered with `requires=(worms,)`).
**Choice:** the core wheel stays dependency-free and ships no geometry. Shapely stays in the
optional `geo` extra (lazy import; pyproj is not needed because Java's checks are planar) and
the datasets (about 55 MB: admin-1 21.6 + 15.3 MB, land 7.2 MB, merged countries and EEZ
6.5 MB, GBIF centroids 31 kB + 2.3 MB) are downloaded by `bdq-qc-data fetch` into `BDQ_QC_DATA`
(default `~/.local/share/bdq-qc`) from the pinned geo_ref_qc commit
`7e86c5062e71c8f0cc157189fed2e93ccecdfc83`, each SHA-256 checked; they are byte-identical to
the files the Java oracle reads, which makes parity exact. Without Shapely or the data each Test
returns EXTERNAL_PREREQUISITES_NOT_MET. **Plan correction:** Step 1c said to download the merged
countries-and-EEZ file from marineregions.org, but that merged product is derived by the Java
project and is not published there; the Java resource is the source. Licences: Natural Earth
is public domain; EEZ v11 is CC BY 4.0 (Flanders Marine Institute, doi 10.14284/386), whose provisions prevail;
Marine Regions only kindly requests that its products are not made available elsewhere. The
merged files are mergers made by geo_ref_qc. The GBIF centroids come from John Waller's
catalogue-of-centroids PCLI file and the licence is unconfirmed (its QGIS metadata names only
the rights holders). The data stay download-only, with checksums, for size and provenance, not
because a licence forbids shipping them (**licence correction, Step 16b**: the earlier text
called the Marine Regions request a prohibition and cited GPL-3 sources for the centroids); the
small Natural Earth data could ship in the wheel, recorded as an option in `docs/dependencies.md`. `SpatialOracle.java` and `tools/gen_spatial_parity.py` record 14,111 Java
outcomes (`tests/data/spatial_java_parity.jsonl`, 1.7 MB) from boundary-straddling points,
buffers, odd numbers and text; the parity tests skip without data (CI fetches and caches it).
`tools/record_name_authorities.py` also recorded the WoRMS rows. Strict replay of both TG2 CSVs:
1119 + 193 rows pass, no regression (32 + 6 unsupported remain; all 57 new rows pass).
Discrepancies are in `tests/manifests/discrepancy_ledger.csv`: (1) CENTEROFCOUNTRY's default
buffer is 3000 m in Java, 5000 in the specification; (2) Java's land check uses
`ne_10m_land` only, and any valid land or taxon authority name is accepted; (3) DWITHIN is
planar in degrees (metres/111000), with no antimeridian handling; (4) the `^[A-Z]$` country
code check is a bug and the alpha-3 lookup always runs; (5) several WoRMS records without an
exact match give a NullPointerException in Java (no match here), an unreadable TM buffer an
uncaught NumberFormatException (INTERNAL here), the fuzzy match is not ported; (6) ILIKE
lower-cases both sides, a trailing backslash throws and apostrophes break the CQL filter;
(7) NaN, Infinity and negative buffers are query errors (EXTERNAL for CENTEROFCOUNTRY and the
land check, NOT_COMPLIANT elsewhere), and CENTEROFCOUNTRY leaves a stale NOT_ISSUE beside
EXTERNAL in Java; (8) the state Test accepts any valid authority; (9) the order of the
prerequisite checks follows Java, not the order of the specification; (10) the merged
countries-and-EEZ file is not obtainable from Marine Regions.

### Step 16b — SPACE: coordinate Amendments

**Tests (2; 24 + 4 rows; cumulative 109 Tests, 1143 + 197 rows)**

- `AMENDMENT_COUNTRYCODE_FROM_COORDINATES`
- `AMENDMENT_COORDINATES_TRANSPOSED`

**Implementation and Java-derived tests:** reuse the Step 16a spatial helpers.
Port transposition and coordinate-to-country amendment cases, including
transposed hemispheres, existing country codes, and multiple candidate
countries. Assert exact amendment JSON.

**Status (2026-12-28): implemented** in `bdq_qc.georef.space_amendments` (issue #45, PR #46).
`SpatialOracle.java` gained `FROMCOORDINATES`, `TRANSPOSED` and helper ops;
`tests/data/coordinate_amendment_java_parity.jsonl` holds 24,791 Java outcomes (11,924 transposed,
5,210 from-coordinates, 3,510 country-for-point, 2,713 high-seas, 1,434 near-country; exact
amendment JSON compared). The point-in-polygon step reads the raw texts as ECQL does
(`geodata.ecql_point`), and `Layer.containing` uses a prepared STRtree. Strict replay of both TG2
CSVs: 1143 + 197 rows pass, no regression (8 + 2 unsupported remain). Discrepancies are in
`tests/manifests/discrepancy_ledger.csv`: (1) Java accepts any valid source authority for both
Tests (TRANSPOSED then requires ADM1_UNION_EEZ and reports anything else as
EXTERNAL_PREREQUISITES_NOT_MET); (2) the coordinates go as raw text into an ECQL `POINT(lon lat)`,
so `5d`, `+10`, `0x10` or NaN give NOT_AMENDED, and one text may hold both numbers; (3) a lone
feature with ISO_SOV1 `-99` uses the alpha-3 of SOVEREIGNT, several features must agree on
ISO_SOV1 with every ISO_SOV2 empty, and any ISO_SOV2 gives no country; (4) no containing feature
and parseable in-range coordinates give `XZ` (high seas), which the specification does not say;
(5) comments are joined with a pipe; (6) the `^[A-Z]$` country code check is a bug (a single
capital letter is used as the code and matches nothing); (7) the country test is an ILIKE plus a
planar DWITHIN of km/111 degrees (3 km), called with swapped arguments, and the candidates are
tried swapped (only for longitude <= 90), -lat, -lng, both, only the first when the original
point is not near.
**Downstream milestone:** run the modified real-world bird-tracking Darwin
Core dataset, or another pinned dataset with equivalent spatial coverage,
through Java workbench and the separate Python workbench. Apply the documented
132-record filter and relational-view choices when using that dataset. Compare
normalized responses and spatial amendments. This completes the 34 core
SingleRecord SPACE Tests; their associated MultiRecord Measures are registered
in Step 18.

### Step 17 — OTHER: annotation presence

**Status (2026-12-28, branch `step-17-annotation`): implemented.** See the Step 17 revision note; the AnnoSys
fixture is reconstructed because the service was unreachable.

**Test (1; 8 + 2 rows; cumulative 110 Tests, 1151 + 199 rows)**

- `ISSUE_ANNOTATION_NOTEMPTY`

**Implementation and Java-derived tests:** port local ephemeral-server cases
from `DwCMetadataDQTest`: Web Annotation JSON-LD, target matching and missing
targets, pagination, AnnoSys response parsing, occurrence resolution, empty
annotations, malformed JSON, and unavailable services. Keep the live
GBIF/AnnoSys check opt-in. Do not reduce this Test to a generic HTTP success
check.

**Completion gate:** all 110 registered SingleRecord Tests pass all 1151
main and 199 non-printing validation rows (guide §8.5), with zero `fail`, `error`, `unimplemented`, or `unsupported`
outcomes. Java reference results pass and agree after normalization. This
completes the 31 core SingleRecord OTHER Tests and the SingleRecord inventory.
The MultiRecord Measures are already implemented in Step 18, which precedes
Steps 4-17.

### Step 18 — MultiRecord: generic QA and QC Measures

**Status (2026-12-28, branch `step-18-multirecord-measures`): implemented.**

**Tests (144; no SingleRecord validation rows; 169 registered Tests with the 25
SingleRecord Tests already implemented, and 254 after Steps 4-17)**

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

**Completion gate:** all 144 MultiRecord Measures are implemented and
registered and pass their internal unit and registration tests. Every
SingleRecord Test implemented so far still passes its rows in both conformance
files, with no regression in the full existing suite. Steps 4-17 then complete
the 110 SingleRecord Tests; Step 19 verifies the final 254-Test inventory.
Workbench W5b must verify real Measure integration before WB-B is marked met.

**Implementation record (2026-12-28):**

- `bdq_qc.ffdq.aggregation` validates the response collection and supplies the
  three rules; `bdq_qc.multirecord` registers all 144 table rows through two
  typed factories, not 144 algorithms. The new `multirecord` entry point makes
  them available through normal `discover()` without loading rdflib.
- The generated registration table now carries the exact Specification text as
  well as identity, rule, upstream and return type. Registration tests
  reconcile all 144 rows with the pinned RDF and the public typed signatures.
- `Registry.run_measure` is the typed-response execution facade. Bare
  `DQResponse` inputs retain the RDF-generated
  `Sequence[DQResponse[ComplianceValue]]` signature and use the declared
  upstream as their implicit source. They have no record identity, so duplicate
  detection is not representable and repeated Responses remain separate
  records. The existing `SourcedResponse` envelope gained an optional opaque
  string `record_id`; envelopes validate source GUIDs and duplicate non-null
  identities. Bare and sourced forms cannot be mixed.
- Invalid collection shapes, null/malformed Responses, source/resource
  mismatches and duplicate identities raise `ResponseCollectionError`, a
  caller/binding error passed through the no-raise Test guard. This does not
  turn defective framework input into a scientific result.
- Empty input is explicitly `COMPLETE` for both QA rules (vacuous truth) and
  integer `0` for QC. The pending TG2 empty/result-free decision is open in
  `tests/manifests/discrepancy_ledger.csv`; no external issue was contacted.
- The synthetic matrix covers every rule, all 144 empty registrations, source
  and record identity, malformed/mixed collections and shuffled order. The full
  local Python 3.13 suite passes, and the 25 existing SingleRecord Tests pass
  all 190 main + 51 non-printing applicable rows with the targeted GBIF replay.
- WB-B remains open. This step does not claim the separate workbench W5b
  real-registration integration.

### Step 19 — Final compatibility, downstream smoke test, and release readiness

**Work and gate**

- Reconcile the registry directly with the pinned RDF: exactly 254 labels and
  GUIDs (110 SingleRecord and 144 MultiRecord), correct
  kinds/versions/signatures/defaults/upstream links, and no supplementary Test
  accidentally counted toward the total.
- Assert both manifests are complete. Every relevant Java case is ported or
  deliberately adapted; exclusions have reviewed, specification-based reasons.
- Run all offline unit tests, all 1151 + 199 SingleRecord validation rows, the full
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
  conformance from the 1151 + 199 SingleRecord rows alone. Per guide §3.2 and §3.7, a
  release must not claim suite compliance for a Use Case unless it includes
  every SingleRecord Validation, Measure and Amendment Test of that suite, and
  a bulk or SQL-only execution path must not claim compliance.

**Implementation record (2026-12-30):** version 1.0.0. The registry has exactly
254 Tests (110 SingleRecord, 144 MultiRecord) and both manifests are complete.
Python replay passes all 1151 main and 199 non-printing validation rows. Java
(event_date_qc, geo_ref_qc, rec_occur_qc, sci_name_qc through a scratch
bdqtestrunner build of the current SNAPSHOT libraries) passes 1144 of 1151 and
197 of 199; the nine other rows are `ISSUE_ANNOTATION_NOTEMPTY` with AnnoSys
unreachable (EXTERNAL_PREREQUISITES_NOT_MET). The full suite passes (11627),
ruff and mypy are clean, and the built wheel installed in a clean environment
discovers 254 Tests and runs both SingleRecord and MultiRecord Tests. Open
ledger rows are the deliberate differences and the unrecorded AnnoSys fixture.
Release notes: `CHANGELOG.md`.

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

## 8. Companion `py_bdq_workbench` track

`py_bdq_workbench` is a separate project (own repository and distribution)
that depends on `py_bdq_qc`, never the reverse. Its full plan, design and
tests live in its own repository. This plan holds only the availability
markers: the points at which a workbench with a stated minimum capability
must exist, because this library's execution-framework contract (guide §6.6,
6.6.1) cannot be validated without it. Nothing in this section is implemented
inside `py_bdq_qc`; a marker that is not met blocks its associated downstream
integration or release claim, not the workbench's own schedule. Step 18's
library-only implementation can complete before the separate WB-B acceptance.

| Marker | Needed by | Minimum workbench capability |
|---|---|---|
| WB-A | Step 1b (API review) | Binds a Darwin Core row to a registry-provided signature by Acted Upon and Consulted terms, invokes a stub Test, emits the Response. Friction found is fixed here before Step 2. |
| WB-B | Step 18 downstream acceptance (workbench W5b) | Use Case/Policy selection and QA/QC aggregation of typed Responses in development validation. |
| WB-C | Release 0.2 onward, per domain release (Steps 4, 9, 12, 16b) | Deterministic single-worker run over the domain's fixture records, covering the phases (§6.4.1) and Amendment order (§6.4.2). |
| WB-D | Release 0.5 | Real-world relational input with cached-live authority runs; ingest unit tests remain offline. |
| WB-E | Release 1.0 (Step 19) | Parallel and distinct-tuple-deduplicated execution (§6.2, 6.6.1) at the scale of Section 1.3, with responses identical to sequential runs. |

**Marker status (2026-12-28):** WB-A is met by workbench W2 and WB-B by W5b.
WB-C conformance is met for TIME, NAME and SPACE by W9b; the W12 parity audit
still includes the recorded Java workbench comparison for Amendment
application. WB-D is met by W7 and WB-E by W9a. The workbench installs the
library's `geo` extra, while the mandatory local spatial datasets remain an
explicit `bdq-qc-data fetch` setup step checked at preflight.

**Resolved (issue #43; workbench W11b):** Tests resolve their own live
providers when unbound, so the workbench needs no provider configuration for
normal runs. Local spatial data are separate prerequisites, exposed as
`TestInfo.datasets` and checked with `Registry.check_datasets()`.

Failures at a marker that trace to a Test depending on an undeclared field,
or to an API gap, are `py_bdq_qc` defects. Reporting and export components
are the workbench's responsibility and never belong in this library.

## 9. Definition of overall success

The library is ready for a stable implementation release when:

- all 254 current BDQ Tests are implemented and independently reviewable: 110
  SingleRecord Tests and 144 generically implemented MultiRecord Measures;
- all 1151 main and 199 non-printing SingleRecord validation rows pass in
  Python and in Java on the same baseline (differences only in the ledger), with normalized results in agreement;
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

*2026-12-28: Step 10 implemented (NAME NotEmpty, SCIENTIFICNAMEID_COMPLETE, POLYNOMIAL_CONSISTENT; GBIF name-parser port verified against a Java oracle).*
*2026-12-28: Step 11 implemented (taxonRank against the GBIF rank vocabulary; kingdom-to-genus lookups in Catalogue of Life, GBIF, WoRMS and IRMNG).*
*2026-12-28: Step 12 implemented (scientific-name resolution, classification consistency and the scientificNameID/scientificName amendments; Catalogue of Life, WoRMS and IRMNG).*
*2026-12-28: Step 13a implemented (SPACE presence, range, zero and ordering Tests; Java oracle parity).*
*2026-12-28: Step 19 documentation and spatial-data preflight support implemented. `TestInfo.datasets` declares local data requirements for the six spatial Tests, and `Registry.check_datasets()` reports missing Shapely or shapefiles with the exact remedy. The README now includes the complete `geo` plus `bdq-qc-data fetch/status` setup. Live validation on another machine at `05691e2` initially returned 40 external-prerequisite failures; after `bdq-qc-data fetch`, all 31 spatial rows passed and only the 9 `ISSUE_ANNOTATION_NOTEMPTY` rows failed while AnnoSys was down. Strict recorded-provider replay passed all 1,350 rows.*
*2026-12-29: Step 19 compatibility evidence completed. Five readiness tests reconcile all 254 registrations with the pinned RDF, including Expected Responses, required Acted Upon and Consulted information elements, and exposed Parameter defaults. Fixed source authorities need not be exposed as Parameters (guide §4.3.1). All 480 Java cases have reviewed dispositions in the regenerable `java_case_review.csv` mapping. Python strict replay passes all 1,350 rows. Fresh Java runs produced 1,144/1,151 main and 197/199 non-printing passes, with only the nine AnnoSys outages; normalized comparison has zero unledgered disagreements. Clean installation of both wheels discovered all 254 Tests and executed seven real records through SingleRecord and MultiRecord APIs. The workbench differential has 900/910 equal Responses plus ten documented upstream Java working-copy discrepancies.*
