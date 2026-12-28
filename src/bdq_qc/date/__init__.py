"""Event and other date quality checks."""

from bdq_qc.date import amendments, temporal
from bdq_qc.ffdq import Registry

registry = Registry()
for _function in (
    amendments.amendment_day_standardized,
    amendments.amendment_month_standardized,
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
