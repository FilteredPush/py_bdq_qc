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

## Rules

- A bound registry has exactly the signatures of the unbound one and is not
  changed afterwards; it is safe to share between threads. Build one bound
  registry per worker process; nothing is pickled.
- No module-level or ambient context. A missing provider is a
  `ConfigurationError` and is raised, never turned into a Response.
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

## Which Tests need what

Recorded in the plan (Section 4 and the per-step tables) as each domain step
adds its providers.

Provider `gbif-vocabularies` (GBIF vocabulary API, `…/vocabularies/{name}/concepts`):
the establishmentMeans and degreeOfEstablishment Tests and the occurrenceStatus
amendment. Record it with `tools/record_gbif_vocabularies.py FIXTURE NAME...`
and replay it with `bdq-run --replay gbif-vocabularies=FIXTURE`.
