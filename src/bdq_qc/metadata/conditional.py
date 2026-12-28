"""Amendment that fills a default only when other terms confirm there is nothing.

``dwc:occurrenceStatus`` is filled in with a default (``present``) when it and
both quantity terms, ``dwc:individualCount`` and ``dwc:organismQuantity``, are
``bdqval:Empty``.

The Specification says ``INTERNAL_PREREQUISITES_NOT_MET if dwc:occurrenceStatus
is bdqval:NotEmpty``, but the Java implementation and every row of the
validation data return ``NOT_AMENDED`` then (the Test has nothing to amend, not
a missing prerequisite). This implementation follows the data; the
discrepancy is recorded in the plan (Step 4).
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    Consulted,
    DQResponse,
    Parameter,
    ResultState,
    amendment,
    is_empty,
)

DEFAULT_OCCURRENCESTATUS = "present"


@amendment(
    label="AMENDMENT_OCCURRENCESTATUS_ASSUMEDDEFAULT",
    guid="96667a0a-ae59-446a-bbb0-b7f2b0ca6cf5",
    version="https://rs.tdwg.org/bdqtest/terms/version/96667a0a-ae59-446a-bbb0-b7f2b0ca6cf5-2026-12-16",
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:occurrenceStatus is bdqval:NotEmpty; "
    "FILLED_IN the value of dwc:occurrenceStatus using the bdqval:defaultOccurrenceStatus "
    "Parameter value if dwc:occurrenceStatus,dwc:individualCount and dwc:organismQuantity "
    "are bdqval:Empty; otherwise NOT_AMENDED. bdqval:defaultOccurrenceStatus default = "
    "'present'",
)
def amendment_occurrencestatus_assumeddefault(
    occurrence_status: Annotated[str | None, ActedUpon("dwc:occurrenceStatus")],
    individual_count: Annotated[str | None, Consulted("dwc:individualCount")],
    organism_quantity: Annotated[str | None, Consulted("dwc:organismQuantity")],
    default_occurrence_status: Annotated[
        str | None, Parameter("bdqval:defaultOccurrenceStatus")
    ] = DEFAULT_OCCURRENCESTATUS,
) -> DQResponse[AmendmentValue]:
    if not (
        is_empty(occurrence_status) and is_empty(individual_count) and is_empty(organism_quantity)
    ):
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            "dwc:occurrenceStatus not changed, at least one of dwc:occurrenceStatus, "
            "dwc:individualCount, or dwc:organismQuantity contains a value.",
        )
    default = (
        DEFAULT_OCCURRENCESTATUS
        if is_empty(default_occurrence_status)
        else default_occurrence_status
    )
    assert default is not None
    return DQResponse(
        ResultState.FILLED_IN,
        {"dwc:occurrenceStatus": default},
        f"Set dwc:occurrenceStatus to the default value {default}",
    )
