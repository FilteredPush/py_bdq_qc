# Release notes

## 1.0.0

The first stable release. The compatibility promise of
[docs/api-policy.md](docs/api-policy.md) starts here.

- All 254 Tests of the BDQ standard are registered: 110 SingleRecord Tests
  (Validations, Amendments, Issues, Measures) and 144 MultiRecord Measures
  aggregating typed Responses. The baseline is `bdq_qc.BDQ_BASELINE`
  (tdwg/bdq commit 6c8c781).
- The 1151 rows of `TG2_test_validation_data.csv` and the 199 rows of
  `TG2_test_validation_data_nonprintingchars.csv` pass against the recorded
  fixtures (`bdq-run --replay-dir tests/fixtures`). The Java libraries
  (event_date_qc, geo_ref_qc, rec_occur_qc, sci_name_qc, run through
  bdqtestrunner) pass the same rows, except nine `ISSUE_ANNOTATION_NOTEMPTY`
  rows (seven main, two non-printing) that need the AnnoSys service, for which
  Java answers EXTERNAL_PREREQUISITES_NOT_MET.
- Java differences found while porting are fixed in both implementations
  (py_bdq_qc#51): geodesic proximity buffers with antimeridian wrapping,
  `AMENDMENT_COORDINATES_TRANSPOSED`, `AMENDMENT_COUNTRYCODE_FROM_COORDINATES`
  (land wins, the high seas only 200 nautical miles from land), and the others
  listed in the issue. `tests/manifests/discrepancy_ledger.csv` records the
  remaining, deliberate differences.
- The spatial Tests are geodesic (WGS84).
- `Registry.run_test` raises `ValueError` when a Parameter term is passed in
  the record instead of in `parameters`.
- AnnoSys: the fixture for `ISSUE_ANNOTATION_NOTEMPTY` is reconstructed, not
  recorded, because the service was unreachable; it is listed as open in the
  ledger.
- Requires Python 3.10 or later; the `geo` extra and `bdq-qc-data fetch` are
  needed for the spatial Tests.
