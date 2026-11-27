from datetime import date
from django.shortcuts import render
from django.db.models.functions import TruncMonth
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from apps.bookings.models import Booking
from apps.payments.models import Payment
from apps.maintenance.models import Maintenance
from apps.drivers.models import Driver

from apps.analytics.services.business_data import get_business_data
from apps.analytics.services.ai_analysis import generate_business_analysis
from apps.accounts.decorators import owner_required

@owner_required
def dashboard(request):

    today = timezone.localdate()
    try:
        selected_period_months = int(request.GET.get("period_months", 6))
    except (TypeError, ValueError):
        selected_period_months = 6
    if selected_period_months not in (6, 12, 24):
        selected_period_months = 6

    month_index = today.year * 12 + today.month - 1 - (selected_period_months - 1)
    start_year, start_month_zero_based = divmod(month_index, 12)
    period_start = date(start_year, start_month_zero_based + 1, 1)
    end_month_index = today.year * 12 + today.month
    end_year, end_month_zero_based = divmod(end_month_index, 12)
    period_end = date(end_year, end_month_zero_based + 1, 1)

    # Monthly Revenue
    monthly_revenue = (
        Payment.objects
        .filter(payment_status="Paid", payment_date__gte=period_start, payment_date__lt=period_end)
        .annotate(month=TruncMonth("payment_date"))
        .values("month")
        .annotate(total=Sum("amount"))
        .order_by("month")
    )

    # Bookings by Month
    monthly_bookings = (
            Booking.objects
            .filter(travel_date__gte=period_start, travel_date__lt=period_end)
            .annotate(month=TruncMonth("travel_date"))
            .values("month")
            .annotate(total=Count("id"))
            .order_by("month")
        )

    # Driver ratings from completed bookings that have customer reviews.
    driver_ratings = (
        Driver.objects
        .annotate(
            average_rating=Avg(
                "bookings__driver_review__rating",
                filter=(
                    Q(bookings__booking_status="Completed")
                    & Q(bookings__driver_review__created_at__date__gte=period_start)
                    & Q(bookings__driver_review__created_at__date__lt=period_end)
                ),
            ),
            rating_count=Count(
                "bookings__driver_review",
                filter=(
                    Q(bookings__booking_status="Completed")
                    & Q(bookings__driver_review__created_at__date__gte=period_start)
                    & Q(bookings__driver_review__created_at__date__lt=period_end)
                ),
                distinct=True,
            ),
        )
        .filter(average_rating__isnull=False)
        .order_by("-average_rating", "-rating_count", "full_name")[:10]
    )

    # Top Customers
    top_customers = (
        Payment.objects
        .filter(payment_status="Paid", payment_date__gte=period_start, payment_date__lt=period_end)
        .values(
            "booking__customer__first_name",
            "booking__customer__last_name"
        )
        .annotate(
            total_spent=Sum("amount"),
            booking_count=Count("booking")
        )
        .order_by("-total_spent")[:3]
    )

    # Popular Destinations
    popular_destinations = (
        Booking.objects
        .filter(travel_date__gte=period_start, travel_date__lt=period_end)
        .values("destination")
        .annotate(
            total=Count("id")
        )
        .order_by("-total", "destination")[:3]
    )

    # Payment Method Distribution
    payment_methods = (
        Payment.objects
        .filter(payment_date__gte=period_start, payment_date__lt=period_end)
        .values("payment_method")
        .annotate(total=Count("id"))
        .order_by("-total")
    )

    maintenance_years = sorted(
        set(Maintenance.objects.values_list("service_date__year", flat=True).distinct())
        | {timezone.localdate().year},
        reverse=True,
    )
    try:
        selected_maintenance_year = int(request.GET.get("maintenance_year", timezone.localdate().year))
    except (TypeError, ValueError):
        selected_maintenance_year = timezone.localdate().year
    if selected_maintenance_year not in maintenance_years:
        selected_maintenance_year = timezone.localdate().year

    maintenance_for_year = Maintenance.objects.filter(
        service_date__year=selected_maintenance_year,
    ).exclude(status="Cancelled")
    maintenance_summary = maintenance_for_year.aggregate(
        total_records=Count("id"),
        total_cost=Sum("cost"),
    )
    top_maintenance_vehicles = list(
        maintenance_for_year.values(
            "vehicle_id", "vehicle__registration_number", "vehicle__vehicle_name",
        )
        .annotate(total_cost=Sum("cost"))
        .order_by("-total_cost", "vehicle__registration_number")[:3]
    )
    top_vehicle_ids = [item["vehicle_id"] for item in top_maintenance_vehicles]
    maintenance_vehicle_labels = [
        item["vehicle__registration_number"] for item in top_maintenance_vehicles
    ]
    maintenance_cost_data = [float(item["total_cost"] or 0) for item in top_maintenance_vehicles]
    maintenance_type_rows = list(maintenance_for_year.filter(
        vehicle_id__in=top_vehicle_ids,
    ).values(
        "vehicle_id", "maintenance_type",
    ).annotate(total=Count("id")))
    maintenance_types = sorted({item["maintenance_type"] for item in maintenance_type_rows})
    maintenance_type_datasets = [
        {
            "label": maintenance_type,
            "data": [
                next((item["total"] for item in maintenance_type_rows
                      if item["vehicle_id"] == vehicle["vehicle_id"]
                      and item["maintenance_type"] == maintenance_type), 0)
                for vehicle in top_maintenance_vehicles
            ],
        }
        for maintenance_type in maintenance_types
    ]

    month_keys = []
    for offset in range(selected_period_months - 1, -1, -1):
        month_index = today.year * 12 + today.month - 1 - offset
        year, month_zero_based = divmod(month_index, 12)
        month_keys.append((year, month_zero_based + 1))

    revenue_by_month = {
        (item["month"].year, item["month"].month): float(item["total"] or 0)
        for item in monthly_revenue if item["month"]
    }
    bookings_by_month = {
        (item["month"].year, item["month"].month): item["total"]
        for item in monthly_bookings if item["month"]
    }
    labels = [date(year, month, 1).strftime("%b %Y") for year, month in month_keys]
    revenue = [revenue_by_month.get(key, 0) for key in month_keys]
    booking_labels = list(labels)
    booking_totals = [bookings_by_month.get(key, 0) for key in month_keys]

    driver_labels = []
    driver_ratings_data = []
    driver_rating_counts = []

    customer_labels = []
    customer_totals = []
    customer_booking_counts = []

    destination_labels = []
    destination_totals = []

    payment_labels = []
    payment_totals = []

    for driver in driver_ratings:
        driver_labels.append(driver.full_name)
        driver_ratings_data.append(round(float(driver.average_rating), 2))
        driver_rating_counts.append(driver.rating_count)

    for customer in top_customers:

        full_name = (
            f"{customer['booking__customer__first_name']} "
            f"{customer['booking__customer__last_name']}"
        )

        customer_labels.append(full_name)
        customer_totals.append(float(customer["total_spent"]))
        customer_booking_counts.append(customer["booking_count"])

    for destination in popular_destinations:

        route_name = destination["destination"]

        destination_labels.append(destination["destination"])
        destination_totals.append(destination["total"])

    for payment in payment_methods:

        payment_labels.append(payment["payment_method"])
        payment_totals.append(payment["total"])

    # ==========================
    # DYNAMIC AI BUSINESS ANALYSIS
    # ==========================

    business_data = get_business_data(
        period_months=selected_period_months,
        maintenance_year=selected_maintenance_year,
    )

    ai_insights = generate_business_analysis(
        business_data
    )

    booking_summary = business_data["bookings"]
    fuel_summary = business_data["fuel"]

    context = {
        "labels": labels,
        "revenue": revenue,
        "booking_labels": booking_labels,
        "booking_totals": booking_totals,
        "driver_labels": driver_labels,
        "driver_ratings_data": driver_ratings_data,
        "driver_rating_counts": driver_rating_counts,
        "customer_labels": customer_labels,
        "customer_totals": customer_totals,
        "customer_booking_counts": customer_booking_counts,
        "destination_labels": destination_labels,
        "destination_totals": destination_totals,
        "payment_labels": payment_labels,
        "payment_totals": payment_totals,
        "selected_period_months": selected_period_months,
        "booking_summary": booking_summary,
        "fuel_summary": fuel_summary,
        "maintenance_total_records": maintenance_summary["total_records"] or 0,
        "maintenance_total_cost": float(maintenance_summary["total_cost"] or 0),
        "maintenance_years": maintenance_years,
        "selected_maintenance_year": selected_maintenance_year,
        "maintenance_vehicle_labels": maintenance_vehicle_labels,
        "maintenance_type_datasets": maintenance_type_datasets,
        "maintenance_cost_data": maintenance_cost_data,
        "ai_insights": ai_insights,
    }

    return render(
        request,
        "analytics/dashboard.html",
        context,
    )
