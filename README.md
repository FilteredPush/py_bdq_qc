# py_bdq_qc

A Python implementation of the TDWG Biodiversity Data Quality (BDQ) Tests
(<https://bdq.tdwg.org/>), reimplementing the
FilteredPush event date, scientific name, georeferencing, and
record/occurrence quality libraries. The registry contains all 110
SingleRecord Tests and all 144 MultiRecord Measures (254 of 254).

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25810797.svg)](https://doi.org/10.5281/zenodo.25810797)
[![PyPI](https://img.shields.io/pypi/v/py-bdq-qc.svg)](https://pypi.org/project/py-bdq-qc/)

The DOI is the Zenodo concept DOI, which always resolves to the latest release;
each release also has its own version DOI.

## Installation

Requires Python 3.10 or later. Install from [PyPI](https://pypi.org/project/py-bdq-qc/),
preferably in a virtual environment. For a complete installation, including the
spatial Tests and their mandatory local datasets:

```sh
python -m venv .venv && . .venv/bin/activate
python -m pip install 'py-bdq-qc[geo,rdf]'
bdq-qc-data fetch
bdq-qc-data status
```

To work on the library, or to run the Tests from a source tree, install from a
checkout instead:

```sh
git clone https://github.com/FilteredPush/py_bdq_qc.git && cd py_bdq_qc
python -m venv .venv && . .venv/bin/activate
python -m pip install -e '.[test,geo,rdf]'
bdq-qc-data fetch
bdq-qc-data status
python -m pytest
```

`bdq-qc-data fetch` downloads and verifies about 55 MB of pinned shapefiles
into `~/.local/share/bdq-qc` (or `$BDQ_QC_DATA`); they are not bundled or
downloaded automatically. `bdq-qc-data status` must report `complete` before
running the six spatial Tests. Without Shapely or these files those Tests
return `EXTERNAL_PREREQUISITES_NOT_MET`. Tests that consult a web service
(Catalogue of Life, GBIF, WoRMS, IRMNG, Getty TGN, AnnoSys) need Internet access
and return the same status when the service is unreachable.

The core library has no required dependencies. The extra `rdf` (Jinja2,
rdflib) is needed for `bdq-generate` and `registry.to_rdf()`; `geo` (Shapely,
pyproj) is for spatial Tests; `test` and `dev` add the test and development
tools. Applications such as
[py_bdq_workbench](https://github.com/FilteredPush/py_bdq_workbench) depend on
`py-bdq-qc[geo]`.

### Command-line tools

Each tool prints its options with `--help`.

| Command | Purpose |
|---|---|
| `bdq-run CSV [CSV ...]` | Run the installed Tests on TDWG validation-data CSVs (see "Running validation data"). Options: `-l/--label LABEL` (repeatable), `-o/--output FILE`, `--summary FILE`, `--replay NAME=FILE`, `--replay-dir DIR`, `--live NAME`. Exit status 0 when every row passes, 1 when any row fails, errors or is unsupported/unimplemented/unconfigured, 2 for an unreadable file or invalid input. |
| `bdq-generate OUTPUT SOURCE [SOURCE ...]` | Generate Python stubs from the bdqffdq RDF (see "Generating stubs"). Options: `--resource-type TYPE` (default `SingleRecord`; `all`), `--force`. Needs the `rdf` extra. |
| `bdq-qc-data fetch` / `status` / `path` | Download and verify the spatial datasets (about 55 MB); report `complete` or what is missing; print the data directory. |

## Implementing and discovering tests

Decorate a function with `validation`, `amendment`, `issue`, or `measure`
from `bdq_qc.ffdq`, providing `label`, `guid`, `version`, and `specification`.
Use `typing.Annotated` with `ActedUpon`, `Consulted`, or `Parameter` to
associate arguments with their prefixed BDQ/Darwin Core terms. Return a
`DQResponse` with a `ResultState` and, for validations, a `ComplianceValue`.
Register functions with a domain `registry.register` decorator. Registration
validates the metadata: kind, non-empty fields, resource type, a term bound
once, a default for every `Parameter`, and unique labels and GUIDs. Every
Acted Upon and Consulted information element is a required method argument;
BDQ Parameters are optional and use their declared defaults when omitted. A
fixed source authority need not be a Parameter (implementation guide §4.3.1).
`TestInfo` exposes the Expected Response, information-element roles and actual
Parameter defaults from the pinned RDF. A `Registry` offers `len()`, `in`, `get(label)`, `labels()`, `registry[label]`
and iteration. `TestInfo.providers` and `TestInfo.datasets` declare required
services and local datasets; `check_providers()` and `check_datasets()` let an
execution framework fail preflight with an actionable configuration error,
without downloading anything or running a Test. Decorators preserve the
decorated function's signature, and the package ships `py.typed`.

Other distributions can expose a `Registry` through a `bdq.tests` entry point.
`bdq_qc.ffdq.discover()` loads all installed registries and rejects duplicate
labels. `registry.to_rdf()` returns an rdflib graph of test metadata and
annotated arguments; for example, `registry.to_rdf().serialize(destination="tests.ttl")`.
The export uses the same structure the generator reads (Test, Method with
`for<Kind>`, Specification, Arguments, information elements), so
`bdq-generate` can regenerate stubs from it; a test covers this round trip.
It carries no Method or Specification GUIDs, so it is not the complete TDWG
test graph.

All 144 MultiRecord Measures are implemented by three generic rules (44
strict QA, 28 QA allowing internal prerequisites not met, and 72 compliant
counts), registered from `bdq_qc.ffdq.multirecord_measures()`. This pinned
table preserves each Measure's exact RDF specification, identity, aggregated
Test, rule, and return type; `tools/build_multirecord_table.py --bdq ../bdq`
regenerates it, and `bdq-generate --resource-type MultiRecord` produces typed
stubs. Execution needs no RDF dependency.

`Registry.run_measure(label_or_guid, responses)` is the typed-response
counterpart of `run_test`. The RDF-generated function signature remains
`Sequence[DQResponse[ComplianceValue]]`; QA returns
`DQResponse[CompletenessValue]` and QC returns `DQResponse[int]`:

```python
from bdq_qc.ffdq import (
    ComplianceValue,
    DQResponse,
    ResultState,
    SourcedResponse,
    discover,
    multirecord_measures,
)

registry = discover()
metadata = next(row for row in multirecord_measures() if row.rule == "complete_if_all_compliant")
response = DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT)
assert registry.run_measure(metadata.label, [response]).result.value == "COMPLETE"

identified = SourcedResponse(metadata.aggregated_guid, response, record_id="record-1")
assert registry.run_measure(metadata.guid, [identified]).result.value == "COMPLETE"
```

Bare Responses have the Measure's declared upstream Validation as their
implicit source. They carry no record identity, so repeated objects represent
separate records and cannot be deduplicated. A `SourcedResponse` makes the
source GUID explicit and adds an optional opaque string `record_id`; source
mismatches and duplicate non-null identities are rejected. Do not mix bare
and sourced forms in one collection. Null, malformed, wrong-resource, and
mixed response collections raise `ResponseCollectionError` as caller/binding
errors rather than returning a plausible scientific result.

Empty input follows the Specifications as written: both QA rules return
`COMPLETE` (vacuous truth), and QC returns `0`. The pending TG2 decision on
empty or result-free collections is recorded in the local discrepancy ledger.
The execution framework remains responsible for running the source Validation,
supplying one record-level Response per record, and warning when a Measure was
selected without its source Validation.

## Generating stubs

The stubs are generated from the bdqffdq RDF description of the tests, not
from a CSV. Use `bdqtest.ttl` (any RDF serialization, file or URL; several
sources may be given, for example per-Test graphs from rs.tdwg.org):

```sh
bdq-generate generated.py bdqtest.ttl
```

By default only SingleRecord tests are generated (`--resource-type all` for
every type). For each Test the generator takes the label, GUID
(`owl:sameAs urn:uuid:`), latest version IRI (`dcterms:hasVersion`), expected
response, ActedUpon and Consulted information elements, and the Parameters
with their default Arguments. It raises an error for duplicate Python names or
missing metadata rather than dropping it.

All Darwin Core input arrives as strings, so every argument is typed
`str | None`; an implementation parses what it needs. ActedUpon and Consulted
arguments are required. A Parameter defaults to the value of its BDQ Argument
(for example `"11000"`), or `None` where the standard gives none. Return types
are `DQResponse[ComplianceValue]`, `DQResponse[AmendmentValue]` (a dict of
changed terms to string values), `DQResponse[IssueValue]` and
`DQResponse[MeasureValue]`. Parameters that appear only in the prose of a
specification, not as an Argument in the RDF, are not generated.

Generated functions raise `NotImplementedError`; copy selected functions
into a domain module and implement them before registering them for use.
Each generated file starts with a header naming its RDF sources and resource
type. `bdq-generate` refuses to replace an existing output file unless
`--force` is given, and writes atomically.

## Running validation data

`bdq-run validation.csv [more.csv ...]` reads TDWG's one-column-per-input
validation CSVs (`TG2_test_validation_data.csv` and
`TG2_test_validation_data_nonprintingchars.csv` in the BDQ implementers guide),
binds columns by annotated term, and writes one JSON object per row (to stdout,
or to `-o FILE`). Files containing NUL bytes are read the same way on Python
3.10 to 3.13. Values stay strings. An empty cell is `None` for ActedUpon and
Consulted terms (whitespace-only and control-character values are passed on
unchanged, because the Test itself evaluates `bdqval:Empty`), and leaves a
Parameter at its default. Strings such as `[null]` are ordinary values; `bdq:`
and `bdqval:` parameter prefixes are equivalent.

A bare `bdq-run FILE` needs no provider options: each Test picks its source authority
from its own `bdqval:sourceAuthority` parameter (the Test's default when the cell is empty:
`CatalogOfLife:Latest`, `GBIF Vocabulary: Taxonomic Rank`, Getty TGN and so on) and asks
the live, cached service itself.

Options: `-l LABEL` (repeatable) runs only those Tests' rows. The next four options are
strict development overrides, not needed for normal runs:
`--replay NAME=FILE` answers provider `NAME` (for example `gbif-vocabularies`,
`gbif-rank-vocabulary` or `catalogue-of-life`) from a recorded fixture such as
`tests/fixtures/gbif_vocabularies.json` (one fixture per provider, strict: an
unrecorded request fails), and `--live NAME` from the live service;
`--replay-dir DIR` configures every provider whose standard fixture file is in `DIR`
(`gbif_vocabularies.json`, `gbif_rank_vocabulary.json`, `name_catalogue_of_life.json`,
`name_worms.json`, `name_irmng.json`, `getty_tgn.json`, `annosys.json`, `gbif_occurrences.json`,
`web_annotation.json` for `gbif-vocabularies`, `gbif-rank-vocabulary`, `catalogue-of-life`, `worms`, `irmng`,
`getty-tgn`, `annosys`, `gbif-occurrences`, `web-annotation`), for example `--replay-dir tests/fixtures`; it is as
strict as `--replay` (no network fallback), and `--replay` and `--live` take precedence over it;
`--summary FILE` writes cumulative, per-file and per-label counts as JSON;
with several files the per-file counts are also printed to stderr.

A Test is `unconfigured` (code `provider_unconfigured`, the missing names in
`providers`, counted separately in the summary, with a hint on stderr) only when the
library has no client for a provider it needs, or when a replay/`--live` override was given
and did not supply it: an override binds a strict context with no fallback to the network.

A required argument with no column, a malformed response (not a `DQResponse`,
or a result of the wrong shape), or an unexpected exception in a Test is
reported as `error` for that row only and the run continues. Rows that are not
`pass`, `fail`, `unsupported`, `unimplemented` or `unconfigured` carry a stable `code`:
`provider_unconfigured`, `missing_column`, `exception`, `malformed_response` or `defect`
(see Using the API). Each output record carries `Label` and, when present,
`LineNumber` and `dataID`. A CSV without the `Label`, `Response.status` and
`Response.result` columns exits with status 2.

It compares `Response.status` and `Response.result`, not free-text comments.
AMENDED and FILLED_IN results are compared as JSON, independent of key order;
other results as strings, numbers by value. Unregistered and unimplemented
tests are reported as `unsupported` and `unimplemented`; either, `error`, or a
mismatch makes the exit status nonzero.

## Using the API

All 110 SingleRecord Tests are implemented, in four domain modules:

- **TIME** (`bdq_qc.date`, 23 Tests): presence, day, month, year, day-of-year,
  `dwc:eventDate` and `dwc:dateIdentified`.
  - The nine TIME Validations.
  - The Amendments `AMENDMENT_DAY_STANDARDIZED` and `AMENDMENT_MONTH_STANDARDIZED`.
  - The four `dwc:eventDate` Tests: standard, in range, standardized, and duration
    in seconds.
  - The four `dwc:eventDate` construction Amendments.
  - `VALIDATION_EVENT_CONSISTENT`.
  - The three `dwc:dateIdentified` Tests: standard, in range, standardized.
- **OTHER** (`bdq_qc.metadata`, 31 Tests):
  - Seven `NotEmpty` Tests and `AMENDMENT_OCCURRENCESTATUS_ASSUMEDDEFAULT`.
  - The four counting Measures (`MEASURE_VALIDATIONTESTS_*`,
    `MEASURE_AMENDMENTS_PROPOSED`). They take a sequence of `SourcedResponse`,
    one per Test GUID.
  - The Validation and Amendment pairs for dc:type, basisOfRecord,
    occurrenceStatus, establishmentMeans, degreeOfEstablishment, licence,
    pathway, sex and typeStatus. All but dc:type, basisOfRecord and licence use
    the `gbif-vocabularies` provider.
  - `ISSUE_ANNOTATION_NOTEMPTY`, which consults AnnoSys and the GBIF occurrence
    API (providers `annosys`, `gbif-occurrences` and `web-annotation`, chosen
    inside the Test, live by default).
- **NAME** (`bdq_qc.sciname`, 22 Tests):
  - The seven scientific-name `NotEmpty` Tests.
  - `VALIDATION_SCIENTIFICNAMEID_COMPLETE`.
  - `VALIDATION_POLYNOMIAL_CONSISTENT`, which uses a port of the GBIF name parser.
  - `VALIDATION_TAXONRANK_STANDARD` and `AMENDMENT_TAXONRANK_STANDARDIZED`
    (GBIF rank vocabulary, provider `gbif-rank-vocabulary`).
  - The six `*_FOUND` Tests for kingdom to genus: Catalogue of Life
    (`catalogue-of-life`) by default; GBIF checklists, WoRMS and IRMNG
    (`gbif-species`, `worms`, `irmng`) when named in `bdqval:sourceAuthority`.
  - The name-resolution Tests `VALIDATION_SCIENTIFICNAME_FOUND`,
    `VALIDATION_TAXON_UNAMBIGUOUS`, `VALIDATION_CLASSIFICATION_CONSISTENT`,
    `AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON` and
    `AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID`: Catalogue of Life by
    default, WoRMS and IRMNG when named. The classification Test supports
    Catalogue of Life only.
- **SPACE** (`bdq_qc.georef`, 34 Tests):
  - The six `NotEmpty` Tests for location, country, countryCode, geodeticDatum
    and the decimal coordinates.
  - The latitude, longitude, uncertainty, depth and elevation range Tests,
    `VALIDATION_COORDINATES_NOTZERO`, and the min-less-than-max depth and
    elevation Tests.
  - `VALIDATION_COUNTRYCODE_STANDARD`.
  - The geodetic datum Tests `VALIDATION_GEODETICDATUM_STANDARD`,
    `AMENDMENT_GEODETICDATUM_STANDARDIZED` and
    `AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT`, with the EPSG tables bundled as
    data.
  - The three Amendments from verbatim values
    (`AMENDMENT_COORDINATES_FROM_VERBATIM`,
    `AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM`,
    `AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM`). Their numbers are
    written as Java's `Double.toString` does; Java's thousands separators are
    not copied.
  - The country and state Tests `VALIDATION_COUNTRY_FOUND`,
    `VALIDATION_STATEPROVINCE_FOUND`, `VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT`,
    `VALIDATION_COUNTRYSTATEPROVINCE_UNAMBIGUOUS` and
    `AMENDMENT_COUNTRYCODE_STANDARDIZED`. The first four consult the Getty
    Thesaurus of Geographic Names (provider `getty-tgn`, which they require);
    the ISO 3166, datahub and Natural Earth admin-0 country names are small
    tables inside the wheel.
  - The spatial Tests `VALIDATION_COORDINATESCOUNTRYCODE_CONSISTENT`,
    `VALIDATION_COORDINATESSTATEPROVINCE_CONSISTENT`,
    `VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT` and
    `ISSUE_COORDINATES_CENTEROFCOUNTRY`, and the coordinate Amendments
    `AMENDMENT_COUNTRYCODE_FROM_COORDINATES` and
    `AMENDMENT_COORDINATES_TRANSPOSED` (the authority is chosen inside the
    Test). These six need the optional `geo` extra (Shapely) and the datasets
    fetched by `bdq-qc-data fetch` (about 55 MB, not in the wheel for reasons of
    size and provenance; the licences and credits are in `docs/dependencies.md`
    and printed by `bdq-qc-data fetch`). The terrestrial/marine Test also needs
    the `worms` provider.

The 144 MultiRecord Measures are in `bdq_qc.multirecord` (see "Implementing and
discovering tests"). Numbers are read as Java does (ASCII digits, `.` and `-`
only):

```python
from bdq_qc.ffdq import discover, is_empty, parse_int

registry = discover()  # every registry under the bdq.tests entry points
registry.find("VALIDATION_YEAR_NOTEMPTY")  # by label, GUID, or version IRI
info = registry.info("VALIDATION_YEAR_NOTEMPTY")
info.terms("ActedUpon")  # ('dwc:year',) and likewise Consulted, Parameter
response = registry.run_test("VALIDATION_YEAR_NOTEMPTY", {"dwc:year": "2020"})
registry.unimplemented()  # empty: all 254 of the standard's Tests are implemented
```

`run_test` is a thin convenience for SingleRecord Tests: it reads only the
terms the Test declares, changes nothing, and adds no workflow. A Test never
raises for a data or service condition. An unexpected exception in a
registered Test is logged and returned as an `INTERNAL_PREREQUISITES_NOT_MET`
Response whose comment starts with `bdq_qc.ffdq.DEFECT_COMMENT`; it is a
defect to report, not a scientific result. A call whose arguments do not fit
the signature, an unknown identifier or parameter, a Parameter term passed in
the record, and registration errors
(including duplicate labels, GUIDs or version IRIs) do raise.

`is_empty` / `is_not_empty` are the single evaluation of `bdqval:Empty` and
`bdqval:NotEmpty`: Empty means `None` or only characters U+0000 to U+0020.
`parse_int` and `parse_float` parse numbers strictly from strings;
`parse_response_list` and `response_matches` are adapters for validation data.

## Providers and execution context

Tests that consult an authority are registered as functions of a `Context`
and bound with `Registry.bind(context)`; see
[docs/providers.md](docs/providers.md). `bdq_qc.providers` has an HTTP
provider with timeouts and bounded retries, a thread-safe LRU cache with
single flight, and a recording tool and replay provider for recorded
service responses. `examples/` holds a minimal Test and execution framework.

Source authority and transport are separate. The **source authority** is a parameter
value (`bdqval:sourceAuthority`) that the Test itself interprets, falling back to its
default when it is absent or empty; callers never choose it. The **transport** is how
requests are made. A Test that is not bound to a context resolves its own cached live
client on first use (no network at import or discovery), so a library user simply calls
the Test:

```python
from bdq_qc.ffdq import discover

registry = discover()  # unbound: each Test uses its own cached live providers
registry.run_test("VALIDATION_KINGDOM_FOUND", {"dwc:kingdom": "Animalia"})
```

Binding a context is a strict override for development and embedding (recorded replay,
fake transports, pooled workers); with a bound context there is no fallback to the live
services:

```python
from bdq_qc.providers import standard_context

context = standard_context(transport=fake)  # per process; no network at construction
registry.check_providers(context)  # ConfigurationError names missing providers
bound = registry.bind(context)
```

`registry.required_providers(labels)` and `registry.missing_providers(context,
labels)` report provider names without running a Test; `registry.info(label)
.providers` gives one Test's. `register_standard_provider(name, builder)` adds
a provider to the factory, and `standard_context(transport=...)` accepts a fake
transport. `replay_context({name: fixture})` is strict development-only replay.
`requires=` metadata is informational: the providers a Test may touch.

## Dependencies, versions and benchmark

Core use needs no dependencies; the `rdf` extra supplies Jinja2 and rdflib
for the generator and RDF export. The six spatial Tests need the optional
`geo` extra (`pip install 'py-bdq-qc[geo]'`); see
[docs/dependencies.md](docs/dependencies.md) for dependency and dataset
decisions. `bdq_qc.__version__` and `bdq_qc.BDQ_BASELINE` give the package and
BDQ baseline versions, and [docs/api-policy.md](docs/api-policy.md) states the
API and compatibility policy (stable from 1.0).
`python tools/benchmark.py` reproduces the 1,000,000-record baseline in
`benchmarks/baseline-1m.json`.

## Development

```sh
pip install -e '.[dev]'
bdq-qc-data fetch
ruff check . && ruff format --check .
mypy
pytest
python -m build
```

CI (`.github/workflows/ci.yml`) runs these on Python 3.10 to 3.13 and
smoke-tests the built wheel. `tests/data` holds a small extract of the real
bdqtest RDF and validation data.

### AI-assisted development

The design, framework code, and `IMPLEMENTATION_PLAN.md` of this project were
developed with AI assistance, directed and reviewed by the maintainers. The
models used so far, through GitHub Copilot, are Claude Sonnet 5.5
(`claude-sonnet-5.5`), Kimi K3.1 Pro (`kimi-k3.1-pro`), and GPT-6 Luna
(`gpt-6-luna`); some commits also credit Claude Opus 5.5 (Anthropic). Correctness is established by the tests and by the BDQ
conformance data, not by the assistance used to write the code.
