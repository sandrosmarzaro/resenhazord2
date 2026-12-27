import phonenumbers
from phonenumbers import timezone

from bot.domain.models.usage.moment import Origin


def phone_origin(number: str) -> Origin:
    """The country of a phone number with its country code, and its timezone when there is one."""
    try:
        parsed = phonenumbers.parse(f'+{number}')
    except phonenumbers.NumberParseException:
        return Origin()
    country = phonenumbers.region_code_for_number(parsed) or ''
    # A mobile number doesn't say where in Russia or Australia it is.
    zones = timezone.time_zones_for_number(parsed)
    zone = zones[0] if len(zones) == 1 and zones[0] != timezone.UNKNOWN_TIMEZONE else ''
    return Origin(country, zone)
