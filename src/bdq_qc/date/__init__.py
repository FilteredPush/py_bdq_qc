"""Event and other date quality checks."""

from bdq_qc.date import amendments, consistency, construct, eventdate, otherdate, temporal
from bdq_qc.ffdq import Registry

registry = Registry()
for _function in (
    amendments.amendment_day_standardized,
    amendments.amendment_month_standardized,
    consistency.validation_event_consistent,
    construct.amendment_event_from_eventdate,
    construct.amendment_eventdate_from_verbatim,
    construct.amendment_eventdate_from_yearmonthday,
    construct.amendment_eventdate_from_yearstartdayofyearenddayofyear,
    eventdate.amendment_eventdate_standardized,
    eventdate.measure_eventdate_durationinseconds,
    eventdate.validation_eventdate_inrange,
    eventdate.validation_eventdate_standard,
    otherdate.amendment_dateidentified_standardized,
    otherdate.validation_dateidentified_inrange,
    otherdate.validation_dateidentified_standard,
    temporal.validation_day_inrange,
    temporal.validation_day_standard,
    temporal.validation_enddayofyear_inrange,
    temporal.validation_eventdate_notempty,
    temporal.validation_eventtemporal_notempty,
    temporal.validation_month_standard,
    temporal.validation_startdayofyear_inrange,
    temporal.validation_year_inrange,
    temporal.validation_year_notempty,
):
    registry.register(_function)
del _function
