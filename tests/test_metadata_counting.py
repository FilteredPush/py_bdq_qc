"""Step 4: conditional default Amendment and the response-counting Measures."""

import json

import pytest

from bdq_qc.ffdq import (
    ComplianceValue,
    DQResponse,
    ResponseCollectionError,
    ResultState,
    SourcedResponse,
    parse_response_list,
    standard_tests,
)
from bdq_qc.metadata import registry
from bdq_qc.runner import run_row

VALIDATIONS = [
    t.guid for t in standard_tests() if t.kind == "Validation" and t.resource_type == "SingleRecord"
]
AMENDMENTS = [
    t.guid for t in standard_tests() if t.kind == "Amendment" and t.resource_type == "SingleRecord"
]
COMPLIANT = "COMPLIANT"
OCCURRENCESTATUS = "AMENDMENT_OCCURRENCESTATUS_ASSUMEDDEFAULT"


def amend(status, count, quantity, default=None):
    kwargs = {} if default is None else {"default_occurrence_status": default}
    return registry[OCCURRENCESTATUS](status, count, quantity, **kwargs)


@pytest.mark.parametrize(
    "status, count, quantity",
    [("", "", ""), (None, None, None), (" \t", "\x00", "  "), (None, "", "\n")],
)
def test_default_filled_in_when_all_empty(status, count, quantity):
    response = amend(status, count, quantity)
    assert response.status is ResultState.FILLED_IN
    assert response.result == {"dwc:occurrenceStatus": "present"}


@pytest.mark.parametrize(
    "status, count, quantity",
    [
        ("", "1", ""),
        ("", "", "0"),
        ("", "0", None),
        ("absent", None, None),
        ("X", "10", None),
        ("null", "1", None),
        ("none", None, None),
    ],
)
def test_not_amended_when_any_term_has_content(status, count, quantity):
    response = amend(status, count, quantity)
    assert response.status is ResultState.NOT_AMENDED
    assert response.result is None


@pytest.mark.parametrize(
    "default, expected",
    [("absent", "absent"), ("", "present"), ("  ", "present"), ("Present", "Present")],
)
def test_default_parameter(default, expected):
    assert amend(None, None, None, default).result == {"dwc:occurrenceStatus": expected}


def test_default_amendment_declares_its_terms():
    info = registry.info(OCCURRENCESTATUS)
    assert info.terms("ActedUpon") == ("dwc:occurrenceStatus",)
    assert info.terms("Consulted") == ("dwc:individualCount", "dwc:organismQuantity")
    assert info.terms("Parameter") == ("bdqval:defaultOccurrenceStatus",)


def sourced(kind, *specs):
    pool = VALIDATIONS if kind == "Validation" else AMENDMENTS
    return [SourcedResponse(pool[i], DQResponse(*spec)) for i, spec in enumerate(specs)]


RUN, INTERNAL, EXTERNAL = (
    ResultState.RUN_HAS_RESULT,
    ResultState.INTERNAL_PREREQUISITES_NOT_MET,
    ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
)
VALIDATION_MIX = sourced(
    "Validation",
    (RUN, ComplianceValue.COMPLIANT),
    (RUN, ComplianceValue.COMPLIANT),
    (RUN, ComplianceValue.NOT_COMPLIANT),
    (INTERNAL, None),
    (EXTERNAL, None),
    (ResultState.NOT_RUN, None),
)


@pytest.mark.parametrize(
    "label, expected, run",
    [
        ("MEASURE_VALIDATIONTESTS_COMPLIANT", 2, 5),
        ("MEASURE_VALIDATIONTESTS_NOTCOMPLIANT", 1, 5),
        ("MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET", 2, 5),
    ],
)
def test_validation_counts(label, expected, run):
    response = registry[label](VALIDATION_MIX)
    assert response.status is ResultState.RUN_HAS_RESULT
    assert response.result == expected and type(response.result) is int
    assert response.comment.startswith(f"{expected} of {run} Tests run on the record had ")


def test_amendments_proposed():
    responses = sourced(
        "Amendment",
        (ResultState.AMENDED, {"dwc:countryCode": "US"}),
        (ResultState.FILLED_IN, {"dwc:eventDate": 'a "quoted" {value}'}),
        (ResultState.NOT_AMENDED, None),
        (INTERNAL, None),
        (EXTERNAL, None),
        (ResultState.NOT_RUN, None),
    )
    response = registry["MEASURE_AMENDMENTS_PROPOSED"](responses)
    assert response.result == 2
    assert (
        response.comment
        == "2 of 5 Tests run on the record had Response.status=AMENDED or FILLED_IN."
    )


@pytest.mark.parametrize("empty", [None, [], ()])
@pytest.mark.parametrize(
    "label",
    [
        "MEASURE_VALIDATIONTESTS_COMPLIANT",
        "MEASURE_VALIDATIONTESTS_NOTCOMPLIANT",
        "MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET",
        "MEASURE_AMENDMENTS_PROPOSED",
    ],
)
def test_no_tests_run_counts_zero(label, empty):
    response = registry[label](empty)
    assert (response.status, response.result) == (ResultState.RUN_HAS_RESULT, 0)


def test_only_not_run_responses_count_zero():
    responses = sourced("Validation", (ResultState.NOT_RUN, None))
    assert registry["MEASURE_VALIDATIONTESTS_COMPLIANT"](responses).result == 0


def test_every_result_state_for_each_kind_is_accepted():
    validations = sourced(
        "Validation",
        (RUN, ComplianceValue.NOT_COMPLIANT),
        (INTERNAL, None),
        (EXTERNAL, None),
        (ResultState.NOT_RUN, None),
    )
    assert registry["MEASURE_VALIDATIONTESTS_NOTCOMPLIANT"](validations).result == 1
    amendments = sourced(
        "Amendment",
        (ResultState.AMENDED, {}),
        (ResultState.FILLED_IN, {"a": "b"}),
        (ResultState.NOT_AMENDED, None),
    )
    assert registry["MEASURE_AMENDMENTS_PROPOSED"](amendments).result == 2


def bad(label, responses):
    with pytest.raises(ResponseCollectionError):
        registry[label](responses)


def test_malformed_collections_are_rejected():
    compliant = "MEASURE_VALIDATIONTESTS_COMPLIANT"
    good = DQResponse(RUN, ComplianceValue.COMPLIANT)
    bad(compliant, "COMPLIANT")
    bad(compliant, b"x")
    bad(compliant, 5)
    bad(compliant, {VALIDATIONS[0]: good})
    bad(compliant, [good])  # bare Response: no Test identity
    bad(compliant, [None])
    bad(compliant, [SourcedResponse(VALIDATIONS[0], None)])
    bad(compliant, [SourcedResponse(None, good)])
    bad(compliant, [SourcedResponse(VALIDATIONS[0], good), "x"])


def test_repeated_and_foreign_test_guids_are_rejected():
    compliant = "MEASURE_VALIDATIONTESTS_COMPLIANT"
    good = DQResponse(RUN, ComplianceValue.COMPLIANT)
    bad(compliant, [SourcedResponse(VALIDATIONS[0], good)] * 2)
    bad(
        compliant,
        [SourcedResponse(VALIDATIONS[0], good), SourcedResponse(VALIDATIONS[0].upper(), good)],
    )
    bad(compliant, [SourcedResponse("00000000-0000-0000-0000-000000000000", good)])
    bad(compliant, [SourcedResponse(AMENDMENTS[0], good)])
    bad("MEASURE_AMENDMENTS_PROPOSED", [SourcedResponse(VALIDATIONS[0], DQResponse(INTERNAL))])
    multirecord = next(t.guid for t in standard_tests() if t.resource_type == "MultiRecord")
    bad(compliant, [SourcedResponse(multirecord, good)])


@pytest.mark.parametrize(
    "response",
    [
        DQResponse(RUN, None),
        DQResponse(RUN, "COMPLIANT"),
        DQResponse(RUN, {"a": "b"}),
        DQResponse(INTERNAL, ComplianceValue.COMPLIANT),
        DQResponse(ResultState.AMENDED, None),
        DQResponse(ResultState.NOT_AMENDED, None),
        DQResponse(ResultState.FILLED_IN, {"a": "b"}),
        DQResponse("RUN_HAS_RESULT", ComplianceValue.COMPLIANT),
    ],
)
def test_responses_that_do_not_fit_a_validation_are_rejected(response):
    bad("MEASURE_VALIDATIONTESTS_COMPLIANT", [SourcedResponse(VALIDATIONS[0], response)])


@pytest.mark.parametrize(
    "response",
    [
        DQResponse(RUN, ComplianceValue.COMPLIANT),
        DQResponse(ResultState.AMENDED, None),
        DQResponse(ResultState.AMENDED, "x"),
        DQResponse(ResultState.AMENDED, {"a": 1}),
        DQResponse(ResultState.FILLED_IN, ["a"]),
        DQResponse(ResultState.NOT_AMENDED, {"a": "b"}),
    ],
)
def test_responses_that_do_not_fit_an_amendment_are_rejected(response):
    bad("MEASURE_AMENDMENTS_PROPOSED", [SourcedResponse(AMENDMENTS[0], response)])


def test_counting_measures_are_registered_single_record_with_response_input():
    for label in (
        "MEASURE_VALIDATIONTESTS_COMPLIANT",
        "MEASURE_VALIDATIONTESTS_NOTCOMPLIANT",
        "MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET",
        "MEASURE_AMENDMENTS_PROPOSED",
    ):
        info = registry.info(label)
        assert (info.kind, info.resource_type) == ("Measure", "SingleRecord")
        (argument,) = info.arguments
        assert argument.role == "ActedUpon"
    assert registry.info("MEASURE_AMENDMENTS_PROPOSED").terms("ActedUpon") == (
        "bdqval:AllAmendmentTestsRunOnSingleRecord",
    )


def row(label, **columns):
    return {"Label": label, "Response.status": "RUN_HAS_RESULT", "Response.result": "", **columns}


def entry(guid, status, result=""):
    return f'{guid}: Response.status={status}, Response.result="{result}"'


def test_runner_parses_simulated_responses_with_quoted_json():
    text = " | ".join(
        [
            entry(AMENDMENTS[0], "AMENDED", json.dumps({"dwc:eventDate": "2025-03-12"})),
            entry(AMENDMENTS[1], "FILLED_IN", json.dumps({"dwc:country": 'Cote "d\'Ivoire"'})),
            entry(AMENDMENTS[2], "NOT_AMENDED"),
        ]
    )
    result = run_row(
        row(
            "MEASURE_AMENDMENTS_PROPOSED",
            **{"bdqval:AllAmendmentTestsRunOnSingleRecord": text, "Response.result": "2"},
        ),
        registry,
    )
    assert result["outcome"] == "pass" and result["Response.result"] == "2"


@pytest.mark.parametrize(
    "text",
    [
        "not a response",
        entry(VALIDATIONS[0], "RUN_HAS_RESULT", COMPLIANT)
        + " | "
        + entry(VALIDATIONS[0], "INTERNAL_PREREQUISITES_NOT_MET"),
        entry(VALIDATIONS[0], "BOGUS"),
        entry(AMENDMENTS[0], "AMENDED", "{not json"),
    ],
)
def test_runner_reports_malformed_response_lists(text):
    result = run_row(
        row(
            "MEASURE_VALIDATIONTESTS_COMPLIANT",
            **{"bdqval:AllValidationTestsRunOnSingleRecord": text},
        ),
        registry,
    )
    assert (result["outcome"], result["code"]) == ("error", "malformed_input")


def test_runner_reports_a_collection_that_breaks_the_contract():
    text = entry(AMENDMENTS[0], "NOT_AMENDED")
    result = run_row(
        row(
            "MEASURE_VALIDATIONTESTS_COMPLIANT",
            **{"bdqval:AllValidationTestsRunOnSingleRecord": text},
        ),
        registry,
    )
    assert (result["outcome"], result["code"]) == ("error", "exception")


def test_parse_then_count_matches_the_data_convention():
    text = " | ".join(
        [
            entry(VALIDATIONS[0], "RUN_HAS_RESULT", COMPLIANT),
            entry(VALIDATIONS[1], "INTERNAL_PREREQUISITES_NOT_MET"),
        ]
    )
    assert (
        registry["MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET"](parse_response_list(text)).result
        == 1
    )
