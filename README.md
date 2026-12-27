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
Register functions with a domain `registry.register` decorator.

Other distributions can expose a `Registry` through a `bdq.tests` entry point.
`bdq_qc.ffdq.discover()` loads all installed registries and rejects duplicate
labels. `registry.to_rdf()` returns an rdflib graph of test metadata and
annotated arguments; for example, `registry.to_rdf().serialize(destination="tests.ttl")`.
The export describes the metadata available to this framework, not the complete
TDWG test graphs.

## Generating stubs

Download the TDWG SingleRecord descriptor CSV
[`TG2_tests.csv`](https://github.com/tdwg/bdq/blob/master/tg2/core/TG2_tests.csv)
(derived from the rs.tdwg.org baseline), then run:

```sh
bdq-generate TG2_tests.csv generated.py
```

The generator preserves labels, GUIDs, version IRIs, expected-response
specifications and annotated arguments. It raises an error for duplicate
Python names or missing columns rather than silently dropping metadata.
Generated functions raise `NotImplementedError`; copy selected functions
into a domain module and implement them before registering them for use.
Do not regenerate over hand-written implementations.

## Running validation data

`bdq-run validation.csv` reads TDWG's one-column-per-input validation CSV,
binds columns by annotated term, and prints one JSON object per row. It
compares `Response.status` and `Response.result`, not free-text comments.
Unregistered and unimplemented tests are reported as `unsupported` and
`unimplemented`; either, or a mismatch, makes the exit status nonzero. Empty
input cells are passed as `None`; missing columns use Python defaults.
