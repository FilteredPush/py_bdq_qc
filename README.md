# py_bdq_qc

A Python framework for reimplementing the FilteredPush event date,
scientific name, georeferencing, and record/occurrence quality libraries.
The domain registries are currently empty: no quality checks or external
authority clients have been implemented yet.

## Installation

Requires Python 3.10 or later:

```sh
python -m pip install -e '.[test]'
python -m pytest
```

The library has no required dependencies. The extra `rdf` (Jinja2, rdflib) is
needed for `bdq-generate` and `registry.to_rdf()`; `geo` (Shapely, pyproj) is
for spatial Tests.

## Implementing and discovering tests

Decorate a function with `validation`, `amendment`, `issue`, or `measure`
from `bdq_qc.ffdq`, providing `label`, `guid`, `version`, and `specification`.
Use `typing.Annotated` with `ActedUpon`, `Consulted`, or `Parameter` to
associate arguments with their prefixed BDQ/Darwin Core terms. Return a
`DQResponse` with a `ResultState` and, for validations, a `ComplianceValue`.
Register functions with a domain `registry.register` decorator. Registration
validates the metadata: kind, non-empty fields, resource type, a term bound
once, a default for every `Parameter`, and unique labels and GUIDs. A
`Registry` offers `len()`, `in`, `get(label)`, `labels()`, `registry[label]`
and iteration. Decorators preserve the decorated function's signature, and the
package ships `py.typed`.

Other distributions can expose a `Registry` through a `bdq.tests` entry point.
`bdq_qc.ffdq.discover()` loads all installed registries and rejects duplicate
labels. `registry.to_rdf()` returns an rdflib graph of test metadata and
annotated arguments; for example, `registry.to_rdf().serialize(destination="tests.ttl")`.
The export uses the same structure the generator reads (Test, Method with
`for<Kind>`, Specification, Arguments, information elements), so
`bdq-generate` can regenerate stubs from it; a test covers this round trip.
It carries no Method or Specification GUIDs, so it is not the complete TDWG
test graph.

MultiRecord Measures take typed Response inputs, for example
`Sequence[DQResponse[ComplianceValue]]`, marked
`ActedUpon("bdqval:AggregatedTestResponseOutcomes", aggregates="<GUID of the Test>")`,
which is `bdqffdq:aggregatesResponsesFrom`; QA Measures return
`CompletenessValue`. `bdq_qc.ffdq.multirecord_measures()` is the pinned
registration table of the 144 Measures (rule, aggregated Test, return type);
`bdq-generate --resource-type MultiRecord` produces typed stubs for them, and
`tools/build_multirecord_table.py --bdq ../bdq` regenerates the table.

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

Options: `-l LABEL` (repeatable) runs only those Tests' rows;
`--replay NAME=FILE` answers provider `NAME` (for example `gbif-vocabularies`)
from a recorded fixture such as `tests/fixtures/gbif_vocabularies.json`, and
`--live NAME` from the live service;
`--summary FILE` writes cumulative, per-file and per-label counts as JSON;
with several files the per-file counts are also printed to stderr.

A required argument with no column, a malformed response (not a `DQResponse`,
or a result of the wrong shape), or an unexpected exception in a Test is
reported as `error` for that row only and the run continues. Rows that are not
`pass`, `fail`, `unsupported` or `unimplemented` carry a stable `code`:
`missing_column`, `exception`, `malformed_response` or `defect`
(see Using the API). Each output record carries `Label` and, when present,
`LineNumber` and `dataID`. A CSV without the `Label`, `Response.status` and
`Response.result` columns exits with status 2.

It compares `Response.status` and `Response.result`, not free-text comments.
AMENDED and FILLED_IN results are compared as JSON, independent of key order;
other results as strings, numbers by value. Unregistered and unimplemented
tests are reported as `unsupported` and `unimplemented`; either, `error`, or a
mismatch makes the exit status nonzero.

## Using the API

Twenty-five Tests of the metadata domain are implemented so far
(`bdq_qc.metadata`): seven `NotEmpty` Tests and the dc:type, basisOfRecord,
occurrenceStatus, establishmentMeans, degreeOfEstablishment, licence, pathway,
sex and typeStatus pairs (all but dc:type, basisOfRecord and licence use the
`gbif-vocabularies` provider); the example uses a Test that is not yet implemented:

```python
from bdq_qc.ffdq import discover, is_empty, parse_int

registry = discover()  # every registry under the bdq.tests entry points
registry.find("VALIDATION_YEAR_NOTEMPTY")  # by label, GUID, or version IRI
info = registry.info("VALIDATION_YEAR_NOTEMPTY")
info.terms("ActedUpon")  # ('dwc:year',) and likewise Consulted, Parameter
response = registry.run_test("VALIDATION_YEAR_NOTEMPTY", {"dwc:year": "2020"})
registry.unimplemented()  # Tests of the standard (254) with no implementation
```

`run_test` is a thin convenience for SingleRecord Tests: it reads only the
terms the Test declares, changes nothing, and adds no workflow. A Test never
raises for a data or service condition. An unexpected exception in a
registered Test is logged and returned as an `INTERNAL_PREREQUISITES_NOT_MET`
Response whose comment starts with `bdq_qc.ffdq.DEFECT_COMMENT`; it is a
defect to report, not a scientific result. A call whose arguments do not fit
the signature, an unknown identifier or parameter, and registration errors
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

## Dependencies, versions and benchmark

Core use needs no dependencies; the `rdf` extra supplies Jinja2 and rdflib
for the generator and RDF export. Spatial Tests will need the optional
`geo` extra (`pip install 'py-bdq-qc[geo]'`); see
[docs/dependencies.md](docs/dependencies.md) for dependency and dataset
decisions. `bdq_qc.__version__` and `bdq_qc.BDQ_BASELINE` give the package and
BDQ baseline versions, and [docs/api-policy.md](docs/api-policy.md) states the
API and compatibility policy (experimental until 1.0).
`python tools/benchmark.py` reproduces the 1,000,000-record baseline in
`benchmarks/baseline-1m.json`.

## Development

```sh
pip install -e '.[dev]'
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
(`gpt-6-luna`). Correctness is established by the tests and by the BDQ
conformance data, not by the assistance used to write the code.
