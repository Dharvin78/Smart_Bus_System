from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import OperationalError, transaction
from django.db.models import F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.accounts.decorators import admin_required, driver_required, role_required
from apps.audit.utils import create_audit_log
from apps.fuel.models import FuelAssignment
from .models import Maintenance, VehicleReceipt
from .receipt_forms import (
    FuelMileageForm,
    FuelReceiptForm,
    MaintenanceMileageForm,
    MaintenanceReceiptForm,
    ReceiptUploadForm,
)
from .receipt_ocr import extract_receipt_fields, read_receipt_text
from .receipt_storage import delete_receipt_image

MAINTENANCE_OPEN = ("Scheduled", "In Progress")


def driver_receipt_queryset(user):
    return VehicleReceipt.objects.filter(
        Q(maintenance__assigned_driver__user=user) | Q(fuel_assignment__assigned_driver__user=user),
    )


def required_receipt_values(kind, values, *, exclude=()):
    form = FuelReceiptForm() if kind == "fuel" else MaintenanceReceiptForm()
    required = [
        (field.label, values.get(field.name))
        for field in form if field.field.required and field.name not in exclude
    ]
    if kind == "fuel" and values.get("refill_time"):
        required.append(("Refill time", values["refill_time"]))
    return required


@driver_required
@require_GET
def driver_receipts(request):
    maintenances = Maintenance.objects.filter(assigned_driver__user=request.user).filter(
        Q(status__in=MAINTENANCE_OPEN) | Q(receipt__isnull=False),
    ).select_related("vehicle", "receipt")
    fuel_assignments = FuelAssignment.objects.filter(assigned_driver__user=request.user).select_related(
        "vehicle", "receipt", "booking",
    )
    return render(request, "maintenance/driver_receipts.html", {
        "maintenances": maintenances,
        "fuel_assignments": fuel_assignments,
    })


@driver_required
@require_http_methods(["GET", "POST"])
def upload_receipt(request, kind, pk):
    if kind == "maintenance":
        assignments = Maintenance.objects.filter(status__in=MAINTENANCE_OPEN)
        relation = "maintenance"
        lock_field = "status"
    elif kind == "fuel":
        assignments = FuelAssignment.objects.filter(posted_fuel__isnull=True)
        relation = "fuel_assignment"
        lock_field = "refill_date"
    else:
        raise Http404

    assignments = assignments.filter(pk=pk, assigned_driver__user=request.user)
    related = ("vehicle", "booking") if kind == "fuel" else ("vehicle",)
    assignment = get_object_or_404(assignments.select_related(*related))
    receipt_lookup = {relation + "_id": pk}
    existing = VehicleReceipt.objects.filter(**receipt_lookup).first()
    if existing and existing.submitted_at and not existing.rejection_reason:
        return redirect("maintenance:receipt_preview", pk=existing.pk)

    form = ReceiptUploadForm(request.POST, request.FILES) if request.method == "POST" else ReceiptUploadForm()
    if request.method == "POST" and form.is_valid():
        image = form.cleaned_data["image"]
        extracted = extract_receipt_fields(read_receipt_text(image), fuel=(kind == "fuel"))
        try:
            receipt = save_receipt_photo(assignments, lock_field, receipt_lookup, image, extracted)
        except (OperationalError, OSError):
            form.add_error(None, "The receipt could not be saved. Please try again.")
        else:
            return redirect("maintenance:receipt_preview", pk=receipt.pk)

    return render(request, "maintenance/receipt_upload.html", {
        "assignment": assignment, "kind": kind, "form": form, "existing": existing,
        "required_values": required_receipt_values(kind, {}),
    })


def save_receipt_photo(assignments, lock_field, receipt_lookup, image, extracted):
    storage = VehicleReceipt._meta.get_field("image").storage
    saved_name = None
    try:
        with transaction.atomic():
            if not assignments.update(**{lock_field: F(lock_field)}):
                raise Http404
            receipt = VehicleReceipt.objects.filter(**receipt_lookup).first()
            if receipt and (receipt.reviewed_at or (receipt.submitted_at and not receipt.rejection_reason)):
                return receipt
            if receipt is None:
                receipt = VehicleReceipt(**receipt_lookup)
            old_name = receipt.image.name
            receipt.image.save("receipt.jpg", ContentFile(image), save=False)
            saved_name = receipt.image.name
            receipt.extracted = extracted
            receipt.driver_mileage = None
            receipt.rejection_reason = ""
            receipt.submitted_at = None
            receipt.save()
            if old_name:
                transaction.on_commit(lambda: delete_receipt_image(storage, old_name))
    except Exception:
        if saved_name:
            delete_receipt_image(storage, saved_name)
        raise
    return receipt


def assignment_open(receipt):
    if receipt.maintenance_id:
        return receipt.maintenance.status in MAINTENANCE_OPEN
    return receipt.fuel_assignment.posted_fuel_id is None


@driver_required
@require_http_methods(["GET", "POST"])
def receipt_preview(request, pk):
    receipts = driver_receipt_queryset(request.user).select_related(
        "maintenance__vehicle", "maintenance__assigned_driver",
        "fuel_assignment__vehicle", "fuel_assignment__assigned_driver",
        "fuel_assignment__posted_fuel",
        "fuel_assignment__booking",
    )
    receipt = get_object_or_404(receipts, pk=pk)
    kind = "fuel" if receipt.fuel_assignment_id else "maintenance"
    mileage_form = None
    if not receipt.submitted_at and assignment_open(receipt):
        if kind == "maintenance":
            mileage_form = MaintenanceMileageForm(
                request.POST if request.method == "POST" else None,
                initial={
                    "current_mileage": receipt.driver_mileage,
                    "next_service_mileage": receipt.extracted.get("next_service_mileage")
                    or receipt.maintenance.next_service_mileage,
                },
            )
        else:
            mileage_form = FuelMileageForm(
                request.POST if request.method == "POST" else None,
                label="Vehicle odometer reading (km)",
            )
    if request.method == "POST":
        if receipt.submitted_at or not assignment_open(receipt):
            return redirect("maintenance:receipt_preview", pk=pk)
        if mileage_form is None or mileage_form.is_valid():
            return submit_receipt_for_approval(request, receipt, receipts, mileage_form)

    assignment = receipt.fuel_assignment if kind == "fuel" else receipt.maintenance
    values = receipt_values(receipt)
    if receipt.reviewed_at:
        form_class = FuelReceiptForm if kind == "fuel" else MaintenanceReceiptForm
        record = receipt.fuel_assignment.posted_fuel if kind == "fuel" else receipt.maintenance
        values = form_class(instance=record).initial
    return render(request, "maintenance/receipt_preview.html", {
        "receipt": receipt, "kind": kind, "assignment": assignment,
        "open_assignment": assignment_open(receipt), "mileage_form": mileage_form,
        "required_values": required_receipt_values(kind, values, exclude=("mileage",) if mileage_form is not None else ()),
    })


def receipt_values(receipt):
    values = receipt.extracted.copy()
    if receipt.driver_mileage is not None:
        values["mileage"] = receipt.driver_mileage
    return values


def submit_receipt_for_approval(request, receipt, receipts, mileage_form):
    pk = receipt.pk
    try:
        with transaction.atomic():
            lock_receipt_assignment(receipt)
            receipt = get_object_or_404(receipts, pk=pk)
            if receipt.submitted_at or not assignment_open(receipt):
                return redirect("maintenance:receipt_preview", pk=pk)
            if request.POST.get("photo") != receipt.image.name:
                messages.error(request, "The photo changed. Review the latest image before submitting.")
                return redirect("maintenance:receipt_preview", pk=pk)
            if mileage_form is not None:
                if receipt.maintenance_id:
                    receipt.driver_mileage = mileage_form.cleaned_data["current_mileage"]
                    extracted = receipt.extracted.copy()
                    next_service_mileage = mileage_form.cleaned_data["next_service_mileage"]
                    if next_service_mileage is None:
                        extracted.pop("next_service_mileage", None)
                    else:
                        extracted["next_service_mileage"] = str(next_service_mileage)
                    receipt.extracted = extracted
                else:
                    receipt.driver_mileage = mileage_form.cleaned_data["mileage"]
            receipt.submitted_at = timezone.now()
            update_fields = ["submitted_at", "driver_mileage"]
            if receipt.maintenance_id:
                update_fields.append("extracted")
            receipt.save(update_fields=update_fields)
    except OperationalError:
        messages.error(request, "The receipt could not be submitted. Please try again.")
        return redirect("maintenance:receipt_preview", pk=pk)
    messages.success(request, "Receipt submitted for staff approval.")
    return redirect("maintenance:driver_receipts")


def receipt_can_be_reviewed(receipt):
    return bool(
        receipt.submitted_at and not receipt.reviewed_at
        and not receipt.rejection_reason and assignment_open(receipt)
    )


def maintenance_edit_context(maintenance, form, *, receipt_form=None):
    receipt = getattr(maintenance, "receipt", None)
    if receipt_form is None and receipt and receipt_can_be_reviewed(receipt):
        initial = {
            "mileage": maintenance.mileage or None,
            "cost": maintenance.cost or None,
            **receipt.extracted,
        }
        if receipt.driver_mileage is not None:
            initial["mileage"] = receipt.driver_mileage
        if not maintenance.next_service_mileage and receipt.extracted.get("next_service_mileage"):
            initial["next_service_mileage"] = receipt.extracted["next_service_mileage"]
        receipt_form = MaintenanceReceiptForm(
            instance=maintenance, auto_id="receipt_%s",
            initial=initial,
        )
        if receipt.driver_mileage is not None:
            receipt_form.fields["mileage"].disabled = True
    return {
        "form": form,
        "title": "Edit Maintenance",
        "receipt": receipt,
        "receipt_form": receipt_form,
        "assignment": maintenance,
    }


@admin_required
@require_http_methods(["GET", "POST"])
def review_receipt(request, pk):
    receipts = VehicleReceipt.objects.select_related(
        "maintenance__vehicle", "maintenance__assigned_driver",
        "fuel_assignment__vehicle", "fuel_assignment__assigned_driver",
        "fuel_assignment__posted_fuel",
        "fuel_assignment__booking",
    )
    receipt = get_object_or_404(receipts, pk=pk)
    is_fuel = receipt.fuel_assignment_id is not None
    back_url = "fuel:fuel_list" if is_fuel else "maintenance:maintenance_list"
    write_allowed = receipt_can_be_reviewed(receipt)
    editing_fuel = bool(
        is_fuel and request.GET.get("edit") == "1"
        and receipt.reviewed_at and receipt.fuel_assignment.posted_fuel_id
    )
    editing_maintenance = bool(
        not is_fuel and request.GET.get("edit") == "1" and receipt.reviewed_at
    )
    form = None
    if write_allowed or editing_fuel or editing_maintenance:
        if request.method == "POST":
            try:
                with transaction.atomic():
                    lock_receipt_assignment(receipt)
                    receipt = get_object_or_404(receipts, pk=pk)
                    editing_fuel = bool(
                        is_fuel and request.GET.get("edit") == "1"
                        and receipt.reviewed_at and receipt.fuel_assignment.posted_fuel_id
                    )
                    editing_maintenance = bool(
                        not is_fuel and request.GET.get("edit") == "1" and receipt.reviewed_at
                    )
                    if not receipt_can_be_reviewed(receipt) and not editing_fuel and not editing_maintenance:
                        messages.info(request, "This receipt is no longer awaiting review.")
                        return redirect("maintenance:receipt_review", pk=pk)
                    if is_fuel:
                        form = FuelReceiptForm(
                            request.POST,
                            instance=receipt.fuel_assignment.posted_fuel if editing_fuel else None,
                        )
                    else:
                        initial = {} if editing_maintenance else {**receipt.extracted}
                        if receipt.driver_mileage is not None:
                            initial["mileage"] = receipt.driver_mileage
                        form = MaintenanceReceiptForm(
                                request.POST,
                            instance=receipt.maintenance,
                            auto_id="receipt_%s",
                            initial=initial,
                        )
                    if not is_fuel and receipt.driver_mileage is not None:
                        form.fields["mileage"].disabled = True
                    if form.is_valid():
                        record = form.save(commit=False)
                        if is_fuel:
                            record.vehicle = receipt.fuel_assignment.vehicle
                            record.save()
                            create_audit_log(
                                request=request,
                                module="Fuel",
                                action="UPDATE" if editing_fuel else "APPROVE",
                                description=(
                                    f"{'Updated' if editing_fuel else 'Approved'} driver fuel receipt #{receipt.pk} "
                                    f"for vehicle {record.vehicle.registration_number}; "
                                    f"total RM {record.total_cost:.2f}."
                                ),
                            )
                            if not editing_fuel:
                                receipt.fuel_assignment.posted_fuel = record
                                receipt.fuel_assignment.save(update_fields=["posted_fuel"])
                        else:
                            record.status = "Completed"
                            if receipt.driver_mileage is not None:
                                record.mileage = receipt.driver_mileage
                            record.save()
                            create_audit_log(
                                request=request,
                                module="Maintenance",
                                action="UPDATE" if editing_maintenance else "APPROVE",
                                description=(
                                    f"{'Updated' if editing_maintenance else 'Approved'} driver maintenance receipt #{receipt.pk} "
                                    f"for vehicle {record.vehicle.registration_number}; "
                                    f"workshop {record.workshop}; total RM {record.cost:.2f}."
                                ),
                            )
                        if not editing_fuel:
                            receipt.reviewed_at = timezone.now()
                            receipt.save(update_fields=["reviewed_at"])
                        messages.success(
                            request,
                            "Fuel record updated." if editing_fuel else (
                                "Maintenance record updated." if editing_maintenance
                                else "Transaction approved and record updated."
                            ),
                        )
                        return redirect("maintenance:receipt_review", pk=pk)
            except OperationalError:
                messages.error(request, "The receipt could not be verified. Please try again.")
                return redirect("maintenance:receipt_review", pk=pk)
        else:
            if editing_fuel:
                posted_fuel = receipt.fuel_assignment.posted_fuel
                form = FuelReceiptForm(
                    instance=posted_fuel,
                    initial={"receipt_total": posted_fuel.receipt_total or posted_fuel.total_cost},
                )
            elif is_fuel:
                form = FuelReceiptForm(initial={"refill_date": receipt.fuel_assignment.refill_date, **receipt_values(receipt)})
            else:
                initial = {} if editing_maintenance else {**receipt.extracted}
                if receipt.driver_mileage is not None:
                    initial["mileage"] = receipt.driver_mileage
                form = MaintenanceReceiptForm(
                    instance=receipt.maintenance,
                    auto_id="receipt_%s",
                    initial=initial,
                )
                if receipt.driver_mileage is not None:
                    form.fields["mileage"].disabled = True

    if not is_fuel and receipt.reviewed_at and form is None:
        form = MaintenanceReceiptForm(instance=receipt.maintenance, auto_id="receipt_%s")
        for field in form.fields.values():
            field.disabled = True

    if is_fuel and receipt.reviewed_at and form is None:
        posted_fuel = receipt.fuel_assignment.posted_fuel
        if posted_fuel:
            form = FuelReceiptForm(
                instance=posted_fuel,
                initial={"receipt_total": posted_fuel.receipt_total or posted_fuel.total_cost},
            )
            for field in form.fields.values():
                field.disabled = True

    return render(request, "maintenance/receipt_review.html", {
        "receipt": receipt,
        "assignment": receipt.fuel_assignment if is_fuel else receipt.maintenance,
        "posted_fuel": receipt.fuel_assignment.posted_fuel if is_fuel else None,
        "back_url": back_url,
        "form": form,
        "editing_fuel": editing_fuel,
        "editing_maintenance": editing_maintenance,
        "active_nav": "fuel" if is_fuel else "maintenance",
    })


def lock_receipt_assignment(receipt):
    if receipt.fuel_assignment_id:
        FuelAssignment.objects.filter(pk=receipt.fuel_assignment_id).update(refill_date=F("refill_date"))
    else:
        Maintenance.objects.filter(pk=receipt.maintenance_id).update(status=F("status"))


@admin_required
@require_POST
def reject_receipt(request, pk):
    reason = request.POST.get("reason", "").strip()
    if not reason or len(reason) > 300:
        messages.error(request, "Enter a reason of up to 300 characters.")
        return redirect("maintenance:receipt_review", pk=pk)

    receipt = get_object_or_404(VehicleReceipt.objects.only("maintenance", "fuel_assignment"), pk=pk)
    try:
        with transaction.atomic():
            lock_receipt_assignment(receipt)
            changed = VehicleReceipt.objects.filter(
                pk=pk, submitted_at__isnull=False, reviewed_at__isnull=True, rejection_reason="",
            ).filter(
                Q(maintenance__status__in=MAINTENANCE_OPEN) | Q(fuel_assignment__isnull=False),
            ).update(rejection_reason=reason)
    except OperationalError:
        messages.error(request, "The receipt could not be updated. Please try again.")
    else:
        if changed:
            messages.success(request, "The driver can now upload a replacement receipt.")
    return redirect("maintenance:receipt_review", pk=pk)


@role_required(["Driver", "Owner", "Admin"])
@require_GET
def receipt_image(request, pk):
    receipts = driver_receipt_queryset(request.user) if request.user.profile.role == "Driver" else VehicleReceipt.objects
    receipt = get_object_or_404(receipts.only("image"), pk=pk)
    try:
        image = receipt.image.open("rb")
    except (FileNotFoundError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(image, content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    return response
