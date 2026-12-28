"""English month names for the date patterns.

``DateUtils.extractDateFromVerbatimER`` builds each formatter for 17 locales with
``DateTimeFormatterBuilder.append(ofPattern(...).withLocale(loc)).toFormatter()``.
``toFormatter()`` takes the JVM's default locale, not ``loc``, so under an English
default every one of those formatters reads English month names. Only English is
therefore implemented (a deliberate difference when the Java runs under another
default locale).
"""

LOCALES = ("en",)

SHORT_MONTHS = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
}
FULL_MONTHS = {
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    )
}
