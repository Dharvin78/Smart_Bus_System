# Create your views here.
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.core.files.base import ContentFile
from django.db import OperationalError, transaction
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.http import Http404
from django.utils import timezone
from django.views.decorators.http import require_POST
import base64

from apps.accounts.decorators import admin_required, driver_required
from apps.audit.utils import create_audit_log
from apps.bookings.models import Booking
from apps.maintenance.models import Maintenance, VehicleReceipt
from apps.maintenance.receipt_forms import ReceiptUploadForm
from apps.maintenance.receipt_ocr import extract_receipt_fields, read_receipt_text
from apps.vehicles.models import Vehicle

from .models import Fuel, FuelAssignment
from .forms import AdminFuelForm
from .services import trip_fuel_eligibility


@driver_required
@require_POST
def add_trip_refill(request, booking_id):
    day = timezone.localdate()
    trips = Booking.objects.filter(
        trip_fuel_eligibility(day), pk=booking_id, driver__user=request.user,
    )
    try:
        with transaction.atomic():
            # Serialize draft creation with another click or a booking reassignment.
            if not trips.update(updated_at=F("updated_at")):
                raise Http404("No active trip is assigned to you for this vehicle.")
            booking = trips.get()
            details = {
                "booking": booking,
                "vehicle_id": booking.vehicle_id,
                "assigned_driver_id": booking.driver_id,
                "refill_date": day,
            }
            assignment = FuelAssignment.objects.filter(
                **details, receipt__submitted_at__isnull=True, posted_fuel__isnull=True,
            ).select_related("receipt").first()
            if assignment is None:
                assignment = FuelAssignment.objects.create(**details)
    except OperationalError:
        messages.error(request, "The refill could not be started. Please try again.")
        return redirect("bookings:driver_trips")

    if hasattr(assignment, "receipt"):
        return redirect("maintenance:receipt_preview", pk=assignment.receipt.pk)
    return redirect("maintenance:receipt_upload", kind="fuel", pk=assignment.pk)


@admin_required
def fuel_list(request):

    search = request.GET.get("search", "")

    fuels = Fuel.objects.select_related(
        "vehicle", "assigned_driver", "assignment__assigned_driver", "assignment__receipt",
    ).order_by("-refill_date", "-refill_time", "-created_at", "-pk")

    if search:

        fuels = fuels.filter(

            Q(vehicle__registration_number__icontains=search) |
            Q(fuel_station__icontains=search) |
            Q(fuel_type__icontains=search) |
            Q(assigned_driver__full_name__icontains=search) |
            Q(assignment__assigned_driver__full_name__icontains=search)

        )

    pending_receipts = VehicleReceipt.objects.filter(
        fuel_assignment__isnull=False,
        fuel_assignment__posted_fuel__isnull=True,
        reviewed_at__isnull=True,
    ).select_related(
        "fuel_assignment__vehicle",
        "fuel_assignment__assigned_driver",
        "fuel_assignment__booking",
    ).order_by("-submitted_at", "-pk")

    if search:
        pending_receipts = pending_receipts.filter(
            Q(fuel_assignment__vehicle__registration_number__icontains=search) |
            Q(fuel_assignment__assigned_driver__full_name__icontains=search) |
            Q(fuel_assignment__booking__booking_number__icontains=search)
        )

    latest_completed_service = Maintenance.objects.filter(
        vehicle_id=OuterRef("pk"),
        status="Completed",
        next_service_mileage__isnull=False,
    ).order_by("-service_date", "-updated_at", "-pk")
    active_service = Maintenance.objects.filter(
        vehicle_id=OuterRef("pk"), status__in=["Scheduled", "In Progress"],
    )
    maintenance_reminders = Vehicle.objects.annotate(
        next_service_mileage=Subquery(latest_completed_service.values("next_service_mileage")[:1]),
        latest_service_date=Subquery(latest_completed_service.values("service_date")[:1]),
        due_maintenance_type=Subquery(latest_completed_service.values("maintenance_type")[:1]),
        service_already_scheduled=Exists(active_service),
    ).annotate(
        latest_refill_mileage=Subquery(
            Fuel.objects.filter(
                vehicle_id=OuterRef("pk"),
                refill_date__gte=OuterRef("latest_service_date"),
            ).order_by(
                "-refill_date", "-refill_time", "-created_at", "-pk",
            ).values("mileage")[:1]
        ),
    ).filter(
        next_service_mileage__isnull=False,
        latest_refill_mileage__gte=F("next_service_mileage"),
        service_already_scheduled=False,
    ).order_by("registration_number")

    if search:
        maintenance_reminders = maintenance_reminders.filter(
            Q(registration_number__icontains=search) |
            Q(vehicle_name__icontains=search)
        )

    paginator = Paginator(fuels, 10)

    page_number = request.GET.get("page")

    page_obj = paginator.get_page(page_number)

    return render(

        request,

        "fuel/fuel_list.html",

        {
            "page_obj": page_obj,
            "fuels": page_obj,
            "search": search,
            "is_paginated": page_obj.has_other_pages(),
            "pending_receipts": pending_receipts,
            "maintenance_reminders": maintenance_reminders,
        }

    )

@admin_required
def fuel_create(request):

    if request.method == "POST":
        form_data = request.POST.copy()
        receipt_contents = None
        receipt_errors = []
        receipt_upload = request.FILES.get("receipt_image")
        if receipt_upload:
            receipt_form = ReceiptUploadForm(data={}, files={"image": receipt_upload})
            if receipt_form.is_valid():
                receipt_contents = receipt_form.cleaned_data["image"]
                extracted = extract_receipt_fields(
                    read_receipt_text(receipt_contents), fuel=True,
                )
                for field_name in (
                    "fuel_type", "refill_date", "refill_time", "litres",
                    "price_per_litre", "receipt_total", "fuel_station", "mileage",
                ):
                    if not form_data.get(field_name) and extracted.get(field_name):
                        form_data[field_name] = extracted[field_name]
            else:
                receipt_errors = list(receipt_form.errors.get("image", []))

        form = AdminFuelForm(form_data, request.FILES)
        for error in receipt_errors:
            form.add_error("receipt_image", error)

        if form.is_valid():
            receipt = None
            with transaction.atomic():
                fuel = form.save()

                if receipt_contents:
                    assignment = FuelAssignment.objects.create(
                        vehicle=fuel.vehicle,
                        assigned_driver=fuel.assigned_driver,
                        refill_date=fuel.refill_date,
                        posted_fuel=fuel,
                    )
                    receipt = VehicleReceipt(
                        fuel_assignment=assignment,
                        extracted={
                            "fuel_type": fuel.fuel_type,
                            "refill_date": fuel.refill_date.isoformat(),
                            "refill_time": fuel.refill_time.isoformat(timespec="minutes") if fuel.refill_time else "",
                            "litres": str(fuel.litres),
                            "price_per_litre": str(fuel.price_per_litre),
                            "receipt_total": str(fuel.receipt_total or fuel.total_cost),
                            "fuel_station": fuel.fuel_station,
                        },
                        driver_mileage=fuel.mileage,
                        submitted_at=timezone.now(),
                        reviewed_at=timezone.now(),
                    )
                    receipt.image.save("receipt.jpg", ContentFile(receipt_contents), save=False)
                    receipt.save()

                create_audit_log(
                    request=request,
                    module="Fuel",
                    action="CREATE",
                    description=(
                        f"Added fuel record #{fuel.pk} for vehicle "
                        f"{fuel.vehicle.registration_number}"
                        f"{f' assigned to {fuel.assigned_driver.full_name}' if fuel.assigned_driver else ''}"
                        f"{' with receipt image' if receipt_contents else ''}; "
                        f"total RM {fuel.total_cost:.2f}."
                    ),
                )

            messages.success(request, "Fuel record added successfully.")
            if receipt:
                return redirect("maintenance:receipt_review", pk=receipt.pk)
            return redirect("fuel:fuel_list")

    else:

        form = AdminFuelForm()

    return render(

        request,

        "fuel/fuel_form.html",

        {
            "form": form,
            "title": "Add Fuel Record",
            "receipt_preview_data": (
                "data:image/jpeg;base64," + base64.b64encode(receipt_contents).decode("ascii")
                if request.method == "POST" and receipt_contents else ""
            ),
        }

    )

@admin_required
def fuel_delete(request, pk):

    fuel = get_object_or_404(
        Fuel.objects.select_related(
            "vehicle", "assigned_driver", "assignment__assigned_driver", "assignment__receipt",
        ),
        pk=pk,
    )
    assignment = getattr(fuel, "assignment", None)
    receipt = getattr(assignment, "receipt", None) if assignment else None

    if request.method == "POST":

        with transaction.atomic():
            if receipt:
                FuelAssignment.objects.filter(
                    pk=assignment.pk,
                    posted_fuel=fuel,
                ).update(posted_fuel=None)
                receipt.reviewed_at = None
                receipt.save(update_fields=["reviewed_at"])
                create_audit_log(
                    request=request,
                    module="Fuel",
                    action="DELETE",
                    description=(
                        f"Deleted approved fuel record #{fuel.pk} for vehicle "
                        f"{fuel.vehicle.registration_number}; receipt #{receipt.pk} "
                        "returned to pending review."
                    ),
                )
            else:
                create_audit_log(
                    request=request,
                    module="Fuel",
                    action="DELETE",
                    description=(
                        f"Deleted fuel record #{fuel.pk} for vehicle "
                        f"{fuel.vehicle.registration_number}."
                    ),
                )
                if assignment:
                    assignment.delete()

            fuel.delete()

        messages.success(
            request,
            "Fuel record deleted. The driver receipt is back in the approval queue."
            if receipt else "Fuel record deleted successfully.",
        )

        return redirect("fuel:fuel_list")

    return render(

        request,

        "fuel/fuel_delete.html",

        {
            "fuel": fuel,
            "receipt_backed": bool(receipt),
        }

    )
