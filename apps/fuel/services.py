from django.db.models import Q


def trip_fuel_eligibility(day):
    return Q(
        booking_status="Confirmed", vehicle__isnull=False, travel_date__lte=day,
    ) & (Q(return_date__gte=day) | Q(return_date__isnull=True, travel_date=day))
