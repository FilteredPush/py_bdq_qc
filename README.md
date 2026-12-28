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

`bdq-run validation.csv` reads TDWG's one-column-per-input validation CSV
(`TG2_test_validation_data.csv` in the BDQ implementers guide), binds
columns by annotated term, and prints one JSON object per row. Values stay
strings. An empty cell is `None` for ActedUpon and Consulted terms, and leaves
a Parameter at its default; `[null]` and `[non-printing characters]` become
`"\x00"` and `"\x01"`; `bdq:` and `bdqval:` parameter prefixes are equivalent.
A required argument with no column, an exception raised by an implementation,
or a malformed response (not a `DQResponse`, or a result of the wrong shape) is
reported as `error` for that row only and the run continues. Each output record
carries `Label` and, when present, `LineNumber` and `dataID`. A CSV without the
`Label`, `Response.status` and `Response.result` columns exits with status 2.

It compares `Response.status` and `Response.result`, not free-text comments.
AMENDED and FILLED_IN results are compared as JSON, independent of key order;
other results as strings, numbers by value. Unregistered and unimplemented
tests are reported as `unsupported` and `unimplemented`; either, `error`, or a
mismatch makes the exit status nonzero.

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
