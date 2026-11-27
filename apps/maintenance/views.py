# Create your views here.
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.core.files.base import ContentFile
import base64

from .models import Maintenance, VehicleReceipt
from .forms import MaintenanceForm
from .receipt_views import maintenance_edit_context
from .receipt_forms import ReceiptUploadForm
from .receipt_ocr import extract_receipt_fields, read_receipt_text
from apps.accounts.decorators import admin_required
from apps.drivers.models import Driver
from django.db import transaction, OperationalError
from django.db.models import F
from django.utils import timezone

@admin_required
def maintenance_list(request):
    """
    Display all maintenance records with search and pagination.
    """

    search = request.GET.get("search", "")

    maintenances = Maintenance.objects.select_related(
        "vehicle", "assigned_driver", "receipt",
    ).order_by("-service_date")

    if search:
        maintenances = maintenances.filter(
            Q(vehicle__registration_number__icontains=search) |
            Q(vehicle__vehicle_name__icontains=search) |
            Q(assigned_driver__full_name__icontains=search) |
            Q(workshop__icontains=search) |
            Q(maintenance_type__icontains=search)
        )

    pending_receipts = VehicleReceipt.objects.filter(
        maintenance__isnull=False,
        maintenance__status__in=["Scheduled", "In Progress"],
        reviewed_at__isnull=True,
    ).select_related(
        "maintenance__vehicle", "maintenance__assigned_driver",
    ).order_by("-submitted_at", "-pk")

    if search:
        pending_receipts = pending_receipts.filter(
            Q(maintenance__vehicle__registration_number__icontains=search) |
            Q(maintenance__vehicle__vehicle_name__icontains=search) |
            Q(maintenance__assigned_driver__full_name__icontains=search) |
            Q(maintenance__maintenance_type__icontains=search)
        )

    paginator = Paginator(maintenances, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "page_obj": page_obj,
        "maintenances": page_obj,
        "search": search,
        "is_paginated": page_obj.has_other_pages(),
        "pending_receipts": pending_receipts,
    }

    return render(
        request,
        "maintenance/maintenance_list.html",
        context,
    )



@admin_required
def maintenance_create(request):

    if request.method == "POST":
        form_data = request.POST.copy()
        receipt_contents = None
        extracted = {}
        receipt_errors = []
        receipt_upload = request.FILES.get("receipt_image")
        if receipt_upload:
            receipt_form = ReceiptUploadForm(data={}, files={"image": receipt_upload})
            if receipt_form.is_valid():
                receipt_contents = receipt_form.cleaned_data["image"]
                extracted = extract_receipt_fields(
                    read_receipt_text(receipt_contents), fuel=False,
                )
                for field_name in (
                    "workshop", "service_date", "start_time", "cost", "mileage",
                    "next_service_mileage",
                ):
                    if not form_data.get(field_name) and extracted.get(field_name):
                        form_data[field_name] = extracted[field_name]
            else:
                receipt_errors = list(receipt_form.errors.get("image", []))

        form = MaintenanceForm(form_data, request.FILES)
        for error in receipt_errors:
            form.add_error("receipt_image", error)

        try:
            with transaction.atomic():

                # Acquire a SQLite write lock before
                # validating booking and maintenance conflicts.
                from apps.vehicles.models import Vehicle

                Vehicle.objects.filter(
                    pk=request.POST.get("vehicle")
                ).update(
                    status=F("status")
                )

                if form.is_valid():
                    with transaction.atomic():
                        maintenance = form.save()
                        receipt = None
                        if receipt_contents:
                            receipt = VehicleReceipt(
                                maintenance=maintenance,
                                extracted=extracted,
                                submitted_at=timezone.now(),
                                reviewed_at=timezone.now(),
                            )
                            receipt.image.save("receipt.jpg", ContentFile(receipt_contents), save=False)
                            receipt.save()

                    messages.success(
                        request,
                        "Maintenance record added successfully."
                    )

                    if receipt:
                        return redirect("maintenance:maintenance_update", pk=maintenance.pk)
                    return redirect("maintenance:maintenance_list")

        except OperationalError:
            messages.error(
                request,
                "The database is busy. Please try again."
            )

    else:
        initial = {}
        if request.GET.get("vehicle"):
            initial["vehicle"] = request.GET["vehicle"]
        form = MaintenanceForm(initial=initial)

    return render(
        request,
        "maintenance/maintenance_form.html",
        {
            "form": form,
            "title": "Add Maintenance",
            "receipt_preview_data": (
                "data:image/jpeg;base64," + base64.b64encode(receipt_contents).decode("ascii")
                if request.method == "POST" and receipt_contents else ""
            ),
        },
    )


@admin_required
def maintenance_update(request, pk):

    maintenance = get_object_or_404(
        Maintenance,
        pk=pk,
    )

    if request.method == "POST":

        try:
            with transaction.atomic():

                # Acquire SQLite write lock before
                # validating scheduling conflicts.
                Maintenance.objects.filter(
                    pk=pk
                ).update(
                    status=F("status")
                )

                maintenance = get_object_or_404(Maintenance, pk=pk)
                form = MaintenanceForm(request.POST, instance=maintenance)

                # Validate booking and maintenance conflicts.
                if form.is_valid():

                    form.save()

                    messages.success(
                        request,
                        "Maintenance record updated successfully."
                    )

                    return redirect(
                        "maintenance:maintenance_list"
                    )

        except OperationalError:
            messages.error(
                request,
                "The database is busy. Please try again."
            )

            return redirect("maintenance:maintenance_update", pk=pk)

    else:
        form = MaintenanceForm(
            instance=maintenance,
        )

    return render(
        request,
        "maintenance/maintenance_form.html",
        maintenance_edit_context(maintenance, form),
    )

@admin_required
def maintenance_delete(request, pk):

    maintenance = get_object_or_404(
        Maintenance,
        pk=pk,
    )

    if request.method == "POST":

        maintenance.delete()

        messages.success(
            request,
            "Maintenance record deleted successfully."
        )

        return redirect("maintenance:maintenance_list")

    return render(
        request,
        "maintenance/maintenance_delete.html",
        {
            "maintenance": maintenance,
        },
    )
