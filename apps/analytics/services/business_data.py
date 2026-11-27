from datetime import date

from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.bookings.models import Booking
from apps.payments.models import Payment
from apps.vehicles.models import Vehicle
from apps.drivers.models import Driver, DriverReview
from apps.maintenance.models import Maintenance
from apps.fuel.models import Fuel

def get_business_data(period_months=6, maintenance_year=None):
    today = timezone.localdate()
    if period_months not in (6, 12, 24):
        period_months = 6

    start_index = today.year * 12 + today.month - period_months
    start_year, start_month_index = divmod(start_index, 12)
    period_start = date(start_year, start_month_index + 1, 1)
    end_index = today.year * 12 + today.month
    end_year, end_month_index = divmod(end_index, 12)
    period_end = date(end_year, end_month_index + 1, 1)
    maintenance_year = maintenance_year or today.year

    bookings_in_period = Booking.objects.filter(
        travel_date__gte=period_start,
        travel_date__lt=period_end,
    )
    paid_payments_in_period = Payment.objects.filter(
        payment_status="Paid",
        payment_date__gte=period_start,
        payment_date__lt=period_end,
    )
    maintenance_in_year = Maintenance.objects.filter(
        service_date__year=maintenance_year,
    ).exclude(status="Cancelled")
    fuel_in_period = Fuel.objects.filter(
        refill_date__gte=period_start,
        refill_date__lt=period_end,
    )

    # ==========================
    # REVENUE
    # ==========================

    monthly_revenue = (
        paid_payments_in_period
        .annotate(month=TruncMonth("payment_date"))
        .values("month")
        .annotate(total=Sum("amount"))
        .order_by("month")
    )

    revenue_data = [
        {
            "month": item["month"].strftime("%b %Y"),
            "amount": float(item["total"] or 0),
        }
        for item in monthly_revenue if item["month"]
    ]

    total_revenue = (
        paid_payments_in_period
        .aggregate(total=Sum("amount"))["total"] or 0
    )
    # ==========================
    # BOOKINGS
    # ==========================

    total_bookings = bookings_in_period.count()

    completed_bookings = bookings_in_period.filter(
        booking_status="Completed"
    ).count()

    confirmed_bookings = bookings_in_period.filter(
        booking_status="Confirmed"
    ).count()

    pending_bookings = bookings_in_period.filter(
        booking_status="Pending"
    ).count()

    cancelled_bookings = bookings_in_period.filter(
        booking_status="Cancelled"
    ).count()

    monthly_bookings = (
        bookings_in_period
        .annotate(month=TruncMonth("travel_date"))
        .values("month")
        .annotate(total=Count("id"))
        .order_by("month")
    )

    booking_trend = [
        {
            "month": item["month"].strftime("%b %Y"),
            "bookings": item["total"],
        }
        for item in monthly_bookings
        if item["month"]
    ]

    # ==========================
    # PASSENGER DEMAND
    # ==========================

    passenger_summary = bookings_in_period.aggregate(
        total_passengers=Sum("passenger_count"),
        average_passengers=Avg("passenger_count"),
    )
    total_seat_capacity = Vehicle.objects.aggregate(total=Sum("seat_capacity"))["total"] or 0

    # ==========================
    # VEHICLES
    # ==========================

    total_vehicles = Vehicle.objects.count()

    available_vehicles = Vehicle.objects.filter(
        status="Available"
    ).count()

    booked_vehicles = Vehicle.objects.filter(
        status="Booked"
    ).count()

    on_trip_vehicles = Vehicle.objects.filter(
        status="On Trip"
    ).count()

    maintenance_vehicles = Vehicle.objects.filter(
        status="Maintenance"
    ).count()

    other_vehicles = max(
        total_vehicles
        - available_vehicles
        - booked_vehicles
        - on_trip_vehicles
        - maintenance_vehicles,
        0,
    )

    vehicle_types = (
        Vehicle.objects.values("bus_type")
        .annotate(count=Count("id"), capacity=Sum("seat_capacity"))
        .order_by("-count")
    )
    vehicle_capacity_by_status = (
        Vehicle.objects.values("status")
        .annotate(vehicles=Count("id"), seats=Sum("seat_capacity"))
        .order_by("status")
    )
    vehicle_data = [
        {
            "bus_type": row["bus_type"],
            "count": row["count"],
            "seat_capacity": row["capacity"] or 0,
        }
        for row in vehicle_types
    ]
    # ==========================
    # DRIVERS
    # ==========================

    total_drivers = Driver.objects.count()

    available_drivers = Driver.objects.filter(
        status="Available"
    ).count()

    on_trip_drivers = Driver.objects.filter(
        status="On Trip"
    ).count()

    reserved_drivers = Driver.objects.filter(status="Reserved").count()
    on_duty_drivers = Driver.objects.filter(status="On Duty").count()
    leave_drivers = Driver.objects.filter(status="Leave").count()

    inactive_drivers = Driver.objects.filter(
        status="Inactive"
    ).count()

    # ==========================
    # DRIVER CUSTOMER RATINGS
    # ==========================

    driver_performance = (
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
            total_reviews=Count(
                "bookings__driver_review",
                filter=(
                    Q(bookings__booking_status="Completed")
                    & Q(bookings__driver_review__created_at__date__gte=period_start)
                    & Q(bookings__driver_review__created_at__date__lt=period_end)
                ),
                distinct=True,
            ),
        )
        .order_by("-average_rating", "-total_reviews")
    )

    driver_data = []

    for driver in driver_performance:

        average_rating = driver.average_rating
        total_reviews = driver.total_reviews

        if average_rating is None:
            performance_category = "Not Yet Rated"

        elif average_rating >= 4.5:
            performance_category = "Excellent"

        elif average_rating >= 4.0:
            performance_category = "Good"

        elif average_rating >= 3.0:
            performance_category = "Satisfactory"

        elif average_rating >= 2.0:
            performance_category = "Needs Improvement"

        else:
            performance_category = "Poor"

        driver_data.append({
            "driver_id": driver.id,
            "driver": driver.full_name,
            "average_rating": (
                round(float(average_rating), 2)
                if average_rating is not None
                else None
            ),
            "total_reviews": total_reviews,
            "performance_category": performance_category,
        })

    # ==========================
    # OVERALL DRIVER RATINGS
    # ==========================

    rating_summary = DriverReview.objects.filter(
        booking__driver__isnull=False,
        booking__booking_status="Completed",
        created_at__date__gte=period_start,
        created_at__date__lt=period_end,
    ).aggregate(
        average_rating=Avg("rating"),
        total_reviews=Count("id"),
    )

    overall_driver_rating = (
        round(float(rating_summary["average_rating"]), 2)
        if rating_summary["average_rating"] is not None
        else None
    )

    total_driver_reviews = rating_summary["total_reviews"]

    # ==========================
    # ROUTES
    # ==========================

    popular_routes = (
        bookings_in_period
        .values(
            "pickup_location",
            "destination",
        )
        .annotate(
            bookings=Count("id"),
        )
        .order_by("-bookings")[:10]
    )

    route_data = [
        {
            "route": (
                f"{item['pickup_location']} → "
                f"{item['destination']}"
            ),
            "bookings": item["bookings"],
        }
        for item in popular_routes
    ]

    # ==========================
    # MAINTENANCE
    # ==========================

    maintenance_summary = maintenance_in_year.aggregate(
        total_records=Count("id"),
        total_cost=Sum("cost"),
    )

    maintenance_by_vehicle = (
        maintenance_in_year
        .values("vehicle__registration_number")
        .annotate(
            records=Count("id"),
            cost=Sum("cost"),
        )
        .order_by("-cost")[:10]
    )

    maintenance_data = [
        {
            "vehicle": item["vehicle__registration_number"],
            "records": item["records"],
            "cost": float(item["cost"] or 0),
        }
        for item in maintenance_by_vehicle
    ]

    monthly_maintenance_groups = (
        maintenance_in_year
        .annotate(month=TruncMonth("service_date"))
        .values(
            "vehicle__registration_number", "vehicle__vehicle_name", "month",
            "maintenance_type", "workshop",
        )
        .annotate(records=Count("id"))
        .order_by("vehicle__registration_number", "month")
    )
    monthly_maintenance_summary = {}
    for item in monthly_maintenance_groups:
        key = (item["vehicle__registration_number"], item["month"])
        summary = monthly_maintenance_summary.setdefault(key, {
            "vehicle": item["vehicle__registration_number"],
            "vehicle_name": item["vehicle__vehicle_name"],
            "month": item["month"].strftime("%b %Y"),
            "records": 0,
            "maintenance_types": {},
            "workshops": {},
        })
        summary["records"] += item["records"]
        maintenance_type = item["maintenance_type"]
        workshop = item["workshop"] or "Not recorded"
        summary["maintenance_types"][maintenance_type] = (
            summary["maintenance_types"].get(maintenance_type, 0) + item["records"]
        )
        summary["workshops"][workshop] = summary["workshops"].get(workshop, 0) + item["records"]

    repeated_monthly_maintenance = []
    for summary in monthly_maintenance_summary.values():
        if summary["records"] >= 3:
            repeated_monthly_maintenance.append({
                **summary,
                "maintenance_types": summary["maintenance_types"],
                "workshops": summary["workshops"],
            })

    # ==========================
    # FUEL
    # ==========================

    fuel_summary = fuel_in_period.aggregate(
        total_litres=Sum("litres"),
        total_cost=Sum("total_cost"),
        average_price=Avg("price_per_litre"),
        total_refills=Count("id"),
    )
    all_time_fuel_summary = Fuel.objects.aggregate(
        total_litres=Sum("litres"),
        total_cost=Sum("total_cost"),
        total_refills=Count("id"),
    )
    latest_fuel_date = Fuel.objects.order_by("-refill_date").values_list(
        "refill_date", flat=True,
    ).first()

    # Flag unusually frequent refills for the same vehicle on one day.
    same_day_fuel_refills = list(
        fuel_in_period
        .values("vehicle__registration_number", "vehicle__vehicle_name", "refill_date")
        .annotate(refill_count=Count("id"))
        .filter(refill_count__gte=3)
        .order_by("-refill_count", "-refill_date")
    )
    same_day_fuel_refills = [
        {
            "vehicle": item["vehicle__registration_number"],
            "vehicle_name": item["vehicle__vehicle_name"],
            "date": item["refill_date"].isoformat(),
            "refills": item["refill_count"],
        }
        for item in same_day_fuel_refills
    ]

    monthly_fuel = (
        fuel_in_period
        .annotate(month=TruncMonth("refill_date"))
        .values("month")
        .annotate(litres=Sum("litres"), cost=Sum("total_cost"), refills=Count("id"))
        .order_by("month")
    )
    fuel_trend = [
        {
            "month": item["month"].strftime("%b %Y"),
            "litres": float(item["litres"] or 0),
            "cost": float(item["cost"] or 0),
            "refills": item["refills"],
        }
        for item in monthly_fuel if item["month"]
    ]

    # ==========================
    # PAYMENT
    # ==========================

    payment_methods = (
        Payment.objects
        .filter(payment_date__gte=period_start, payment_date__lt=period_end)
        .values("payment_method")
        .annotate(
            transactions=Count("id"),
            amount=Sum("amount"),
        )
        .order_by("-transactions")
    )

    payment_data = [
        {
            "method": item["payment_method"],
            "transactions": item["transactions"],
            "amount": float(item["amount"] or 0),
        }
        for item in payment_methods
    ]

    # ==========================
    # FINAL BUSINESS DATA
    # ==========================

    return {
        "revenue": {
            "total": float(total_revenue),
            "monthly": revenue_data,
        },

        "bookings": {
            "total": total_bookings,
            "completed": completed_bookings,
            "confirmed": confirmed_bookings,
            "pending": pending_bookings,
            "cancelled": cancelled_bookings,
            "monthly": booking_trend,
            "total_passengers": passenger_summary["total_passengers"] or 0,
            "average_passengers": float(
                passenger_summary["average_passengers"] or 0
            ),
        },

        "vehicles": {
            "total": total_vehicles,
            "available": available_vehicles,
            "booked": booked_vehicles,
            "on_trip": on_trip_vehicles,
            "maintenance": maintenance_vehicles,
            # Matches the main dashboard's "Other" bucket, including inactive
            # and any vehicle statuses outside its named categories.
            "other": other_vehicles,
            "total_seat_capacity": total_seat_capacity,
            "available_seat_capacity": Vehicle.objects.filter(status="Available").aggregate(total=Sum("seat_capacity"))["total"] or 0,
            "capacity_by_status": [
                {"status": row["status"], "vehicles": row["vehicles"], "seats": row["seats"] or 0}
                for row in vehicle_capacity_by_status
            ],
            "by_type": vehicle_data,
        },

        "drivers": {
            "total": total_drivers,
            "available": available_drivers,
            "on_trip": on_trip_drivers,
            "reserved": reserved_drivers,
            "on_duty": on_duty_drivers,
            "on_leave": leave_drivers,
            "inactive": inactive_drivers,

            "overall_average_rating": overall_driver_rating,
            "total_customer_reviews": total_driver_reviews,

            "performance": driver_data,
        },

        "routes": route_data,

        "maintenance": {
            "total_records": maintenance_summary["total_records"] or 0,
            "total_cost": float(
                maintenance_summary["total_cost"] or 0
            ),
            "by_vehicle": maintenance_data,
            "three_or_more_records_in_month": repeated_monthly_maintenance,
        },

        "fuel": {
            "total_litres": float(
                fuel_summary["total_litres"] or 0
            ),
            "total_cost": float(
                fuel_summary["total_cost"] or 0
            ),
            "average_price": float(
                fuel_summary["average_price"] or 0
            ),
            "total_refills": fuel_summary["total_refills"] or 0,
            "same_day_high_refill_counts": same_day_fuel_refills,
            "monthly": fuel_trend,
            "all_time": {
                "total_litres": float(all_time_fuel_summary["total_litres"] or 0),
                "total_cost": float(all_time_fuel_summary["total_cost"] or 0),
                "total_refills": all_time_fuel_summary["total_refills"] or 0,
                "latest_refill_date": latest_fuel_date,
            },
        },

        "payments": {
            "methods": payment_data,
        },
    }
