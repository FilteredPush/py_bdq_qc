# Public API, compatibility and deprecation policy

Status: **stable from 1.0.0**. The policy below applies to 1.0.0 and later;
the 0.x releases were experimental.

## Public API

Public means listed here and importable from these modules:

- `bdq_qc.ffdq`: everything in its `__all__`, notably `DQResponse`,
  `ResultState`, `ComplianceValue`, `AmendmentValue`, `IssueValue`,
  `MeasureValue`, the decorators `validation`, `amendment`, `issue`,
  `measure`, the markers `ActedUpon`, `Consulted`, `Parameter`, `Registry`,
  `discover`, `Context`, `Provider`, `Request`, `Response`, `SourcedResponse`,
  `ConfigurationError`, `ResponseCollectionError`, `ServiceUnavailable`,
  `UnrecordedRequest`, `is_empty`, `is_not_empty`. `Registry.run_measure` is
  the typed-response execution facade for MultiRecord Measures.
- `bdq_qc.providers`: `LRUCache`, `HttpProvider`, `CachedProvider`,
  `RecordingProvider`, `ReplayProvider`.
- The commands `bdq-run` and `bdq-generate`.
- The `bdq.tests` entry-point group and the registry metadata it publishes.
- `bdq_qc.__version__` and `bdq_qc.BDQ_BASELINE` (repository, commit and date
  of the BDQ baseline the release implements).

Everything else, including names with a leading underscore, is internal.
Test functions are public through the registry (by label, GUID or version
IRI); their Python names are generated from the label.

## Compatibility

- Semantic versioning of the package. A Test's behavior changes only with a
  new BDQ baseline or a recorded defect fix, stated in the release notes with
  the Test label and version IRI.
- A new BDQ baseline is a minor release. From 1.0, changing the shape of a
  public object is a major release.
- Response `comment` text is for people and is not API; `result` and `status`
  are.
- A bound registry has the signatures of the unbound one.
- Provider interface: `authority`, `dataset`, `fetch(Request) -> Response`.
  New optional capabilities (for example bulk lookup) arrive as separate
  protocols.

## Deprecation

From 1.0 a public name is deprecated for at least one minor release before it
is removed, with a `DeprecationWarning` and a release-notes entry. Before 1.0,
changes are listed in the release notes without that guarantee.

## API review (Step 1c)

The surface was reviewed against the plan's contract: no global state, purity
in the declared tuple, string-only Darwin Core input, no-raise Tests,
configuration errors raised, providers owned by the framework. Step 1d added
typed response collections and `CompletenessValue`; Step 18 added their
execution and validation contract. Carried to later steps: the geospatial
provider shape (Step 16a), and the check of Amendment metadata against the RDF
(Step 3).
