# Execution context and providers

The BDQ Test signature has only Information Elements and Parameters, so a Test
that consults an authority reaches it through a `Context` (implementers guide
section 6.3 on caching, 6.5.1 and 6.6 on responsibilities).

## Pattern

```python
def name_known(context: Context):
    @validation(label=..., guid=..., version=..., specification=...)
    def validation_x(name: Annotated[str | None, ActedUpon("dwc:scientificName")]): ...

    return validation_x


registry = Registry()
registry.register_factory(name_known)  # metadata needs no providers
bound = registry.bind(Context({"authority": provider}))
bound.run_test("VALIDATION_X", {"dwc:scientificName": "Puma concolor"})
```

`examples/stub_provider_tests.py` and `examples/mini_runner.py` are a complete
minimal Test and execution framework (sequential, threads, processes under
`fork` and `spawn`, with and without distinct-tuple aggregation).

## Source authority and transport

*Source authority* is a parameter value (`bdqval:sourceAuthority`) that a Test
interprets itself (`CatalogOfLife:Latest`, `CatalogOfLife:317037`,
`marinespecies.org`, `irmng.org`, a GBIF vocabulary, the Getty TGN, ...); an
absent or empty value means the Test's default. *Transport* is how requests are
made (live HTTP, recorded replay, a fake). Callers configure only the
transport, and only for development:

- **Unbound** (`discover()`, or a bare `bdq-run`): the Test resolves its own
  provider with `bdq_qc.providers.default_provider(name)`: one cached
  `HttpProvider` per name, built on first use and shared by the process. No
  network at import or discovery; requests only when a Test needs them. A name
  with no registered client is a `ConfigurationError` (`unconfigured` in
  `bdq-run`).
- **Bound** (`registry.bind(context)`, `--replay`, `--replay-dir`, `--live`): a
  strict override. The context supplies exactly its providers; a missing one is
  a `ConfigurationError`, with no fallback to the live service.
- `default_providers_override(transport=fake, retries=0)` is a test helper that
  builds the default providers with a fake transport.

`requires=` is informational (the providers a Test may touch).
`missing_providers()` on an unbound registry reports only providers the library
has no client for.

## Rules

- A bound registry has exactly the signatures of the unbound one and is not
  changed afterwards; it is safe to share between threads. Build one bound
  registry per worker process; nothing is pickled.
- No ambient context a caller must set. A provider missing from a bound
  context, or with no client at all, is a `ConfigurationError` and is raised,
  never turned into a Response. Unbound Tests share the process's lazily built
  default providers (see above).
- A provider has `authority` and `dataset` (its source and version or dataset
  key) and `fetch(Request) -> Response`. It returns any answer the service gave,
  including "not found", and raises `ServiceUnavailable` when there is none.
  Tests turn that into `EXTERNAL_PREREQUISITES_NOT_MET`. Providers must be
  thread-safe.
- `LRUCache` is bounded and coalesces concurrent identical lookups (single
  flight). Successes are kept; a `ServiceUnavailable` is kept for
  `failure_ttl` seconds only (30 by default); other errors are never kept.
  Keys include authority and dataset. It is re-initialised in a forked child.
- `HttpProvider` has a timeout (10 s), bounded retries (2) with exponential
  backoff for timeouts, connection errors, 429 and 5xx; other statuses are
  answers. Logs show the request with credential-like parameters hidden and
  never a response body or a record.
- `RecordingProvider` captures request/response pairs from a live provider into
  a versioned JSON fixture (`save`); `ReplayProvider` serves them and raises
  `UnrecordedRequest` for anything else. It never falls back to the network and
  is not a `ServiceUnavailable`, so a missing fixture shows as a defect.
- Optional bulk lookup (cache warming) is a provider capability, not part of
  the Test signature; none is required yet.

## Standard context and preflight

`standard_context(providers=None, *, extra=None, **http_options)` builds a
`Context` of `HttpProvider` objects (each with its own single-flight cache;
no extra wrapping) for the names in the factory registry
(`standard_provider_names()`, `gbif-vocabularies`, `gbif-rank-vocabulary`, `catalogue-of-life`, `gbif-species`,
`worms`, `irmng`, `getty-tgn`); domain steps add
names with `register_standard_provider(name, builder)`. Nothing is fetched at
construction, and each worker process builds its own. `replay_context` is the
strict, development-only counterpart.

Provider-dependent Tests declare their names with
`register_factory(factory, requires=(...))`. `TestInfo.providers`,
`Registry.required_providers(labels=None)`, `missing_providers(context=None,
labels=None)` and `check_providers(...)` (raises `ConfigurationError`) let a
framework check a context before running; signatures are unchanged. An unbound
registry is complete: it supplies every provider the library has a client for.

## Which Tests need what

Recorded in the plan (Section 4 and the per-step tables) as each domain step
adds its providers.

Provider `gbif-vocabularies` (GBIF vocabulary API, `…/vocabularies/{name}/concepts`):
the establishmentMeans and degreeOfEstablishment Tests and the occurrenceStatus
amendment. Record it with `tools/record_gbif_vocabularies.py FIXTURE NAME...`
and replay it with `bdq-run --replay gbif-vocabularies=FIXTURE`.

Step 11 (NAME rank and higher-taxon Tests):

- `gbif-rank-vocabulary` (`https://rs.gbif.org/vocabulary/gbif/rank.xml`): the two
  taxonRank Tests. The whole thesaurus is read once per context; every title of every
  concept is accepted. A fetch or parse failure is EXTERNAL_PREREQUISITES_NOT_MET.
- `catalogue-of-life` (ChecklistBank `.../dataset/KEY/nameusage/search`, default dataset
  `3LR`, or the pin of `CatalogOfLife:PIN`): required by the six `*_FOUND` Tests. Its
  standard builder spaces requests at least one second apart (`min_interval`), as the
  service asks for slow crawling; cached answers are not delayed.
- `gbif-species` (`https://api.gbif.org/v1/species/`), `worms` and `irmng` (Aphia REST
  `AphiaRecordsByName`): used only when `bdqval:sourceAuthority` names a GBIF checklist,
  WoRMS or IRMNG. They are not in `requires`, so a context without them still passes
  preflight; naming such an authority then raises `ConfigurationError`. APNI and
  `GBIF_ARBITRARY` are unsupported (EXTERNAL_PREREQUISITES_NOT_MET), as is the reserved
  `https://invalid/...` address.

Step 12 (NAME resolution Tests): the same providers. `catalogue-of-life` is required by all
five Tests (search, `nameusage/ID`, `taxon/ID/classification` and `taxon/ID/synonyms`);
`worms` and `irmng` serve the by-name and by-ID lookups when named in `bdqval:sourceAuthority`,
and a context without them raises `ConfigurationError` for such a row. GBIF and APNI are
EXTERNAL_PREREQUISITES_NOT_MET in these Tests.

A 404 (ChecklistBank, Aphia) or an empty/204 Aphia answer means "no match"; any other
non-200 status after retries, a timeout, or an unreadable or unexpected answer is
EXTERNAL_PREREQUISITES_NOT_MET, never a scientific NOT_COMPLIANT. Only the first 100
results of a request are examined.

Step 15 (country and state Tests): `getty-tgn` (`http://vocabsservices.getty.edu/TGNService.asmx/`:
`TGNGetTermMatch`, `TGNGetParents`, `TGNGetSubject`) is required by `VALIDATION_COUNTRY_FOUND`,
`VALIDATION_STATEPROVINCE_FOUND`, `VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT` and
`VALIDATION_COUNTRYSTATEPROVINCE_UNAMBIGUOUS`, behind the `Gazetteer` interface in
`bdq_qc.georef.gazetteer` (`TgnGazetteer`). It is a cached live provider whose standard builder
spaces requests 0.1 s apart, as Java's client does. A non-200 answer, an outage or a non-TGN
document is EXTERNAL_PREREQUISITES_NOT_MET. The ISO 3166, datahub and Natural Earth admin-0 sources
are local. `tools/record_getty_tgn.py tests/fixtures TG2.csv TG2_nonprinting.csv` records
`getty_tgn.json` (only the requests the 41 rows cause; recorded 2026-12-28); the product itself
never records.

Step 17 (`ISSUE_ANNOTATION_NOTEMPTY`): `annosys` (`https://annosys.bgbm.fu-berlin.de/AnnoSys/services/records/`,
JSON), `gbif-occurrences` (`https://api.gbif.org/v1/occurrence`, JSON) and `web-annotation` (any W3C Web Annotation
collection address the caller names as `bdqval:annotationSystem`; sends Java's Accept header, 15 s) are cached live
providers resolved lazily by the Test; a bound context is a strict override. AnnoSys is probed first
(`records/-/-/-/annotations`), then GBIF supplies the institution/collection/catalogue triplets. A service
outage, non-200 answer or malformed JSON is EXTERNAL_PREREQUISITES_NOT_MET; a GBIF 404 for an occurrence key is
simply no triplet. `tools/record_annotation_systems.py tests/fixtures TG2.csv TG2_nonprinting.csv` records
`gbif_occurrences.json` and `web_annotation.json` (and `annosys.json` when AnnoSys is reachable; with
`--annosys-fixture FILE` it answers AnnoSys from a file and refuses to write when an outage was recorded).
The committed `annosys.json` is reconstructed, not recorded (AnnoSys was unreachable on 2026-12-14 and 2026-12-28).

Record the validation-data fixtures (development only, needs the network) with
`tools/record_name_authorities.py tests/fixtures TG2.csv TG2_nonprinting.csv`; it writes
`gbif_rank_vocabulary.json`, `name_catalogue_of_life.json`, `name_worms.json` and `name_irmng.json` (recorded 2026-12-28 from
rs.gbif.org and ChecklistBank dataset 3LR, the then-latest Catalogue of Life release).
Replay them with `bdq-run --replay gbif-rank-vocabulary=... --replay catalogue-of-life=...
--replay worms=... --replay irmng=...`, or all at once with `bdq-run --replay-dir tests/fixtures`
(it maps `gbif_vocabularies.json`, `gbif_rank_vocabulary.json`, `name_catalogue_of_life.json`,
`name_worms.json`, `name_irmng.json`, `getty_tgn.json`, `annosys.json`, `gbif_occurrences.json` and
`web_annotation.json` to `gbif-vocabularies`, `gbif-rank-vocabulary`, `catalogue-of-life`, `worms`, `irmng`,
`getty-tgn`, `annosys`, `gbif-occurrences` and `web-annotation`; strict, no network fallback; `--replay` and `--live`
take precedence). Without a provider a row is reported `unconfigured`, not run.
The Catalogue of Life changes with each release, so a refreshed fixture can change the
expected TG2 rows; the diff shows it.

## Global Names parser

`VALIDATION_SCIENTIFICNAME_FOUND` splits a name string into name and authorship as the Java Test
does: first the Global Names parser (`https://parser.globalnames.org/api/v1/`, provider
`global-names-parser`, in the standard context), then the ported GBIF name parser. A parser that
cannot be reached or does not parse the string only means the next splitter is used. Set
`BDQ_QC_GLOBAL_NAMES=false` to split without the service; the test suite does so. In a bound
(replay) context without that provider the step is skipped.
