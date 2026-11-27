# Create your models here.
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.vehicles.models import Vehicle
from .receipt_storage import delete_receipt_image, receipt_path, receipt_storage


class Maintenance(models.Model):

    MAINTENANCE_TYPE_CHOICES = [
        ("Oil Change", "Oil Change"),
        ("Engine Service", "Engine Service"),
        ("Brake Service", "Brake Service"),
        ("Tyre Replacement", "Tyre Replacement"),
        ("Air Conditioning", "Air Conditioning"),
        ("Battery Replacement", "Battery Replacement"),
        ("General Inspection", "General Inspection"),
        ("Other", "Other"),
    ]

    STATUS_CHOICES = [
        ("Scheduled", "Scheduled"),
        ("In Progress", "In Progress"),
        ("Completed", "Completed"),
        ("Cancelled", "Cancelled"),
    ]

    MAINTENANCE_LABEL_CHOICES = [
        ("Yes", "Yes"),
        ("No", "No"),
    ]

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.CASCADE,
        related_name="maintenance_records",
    )

    assigned_driver = models.ForeignKey(
        "drivers.Driver",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="maintenance_assignments",
        help_text="Driver assigned to this maintenance task"
    )

    maintenance_type = models.CharField(
        max_length=50,
        choices=MAINTENANCE_TYPE_CHOICES,
    )

    workshop = models.CharField(
        max_length=150,
    )

    service_date = models.DateField()

    start_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Scheduled maintenance start time"
    )

    end_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Scheduled maintenance end time"
    )

    next_service_date = models.DateField(
        blank=True,
        null=True,
    )

    next_service_mileage = models.PositiveIntegerField(
        blank=True,
        null=True,
        help_text="Optional odometer reading when the next service is due (km)",
    )

    mileage = models.PositiveIntegerField(
        help_text="Vehicle mileage (km)"
    )

    cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Scheduled",
    )

    needs_maintenance = models.CharField(
        max_length=3,
        choices=MAINTENANCE_LABEL_CHOICES,
        default="No",
        help_text="Used for AI model training",
    )

    remarks = models.TextField(
        blank=True,
    )

    created_at = models.DateTimeField(
        default=timezone.now,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    start_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Scheduled maintenance start time"
    )

    end_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Scheduled maintenance end time"
    )

    class Meta:
        ordering = ["-service_date", "-created_at"]

    def __str__(self):
        return f"{self.vehicle.registration_number} - {self.maintenance_type}"


class VehicleReceipt(models.Model):
    maintenance = models.OneToOneField(
        Maintenance, on_delete=models.CASCADE, null=True, blank=True, related_name="receipt",
    )
    fuel_assignment = models.OneToOneField(
        "fuel.FuelAssignment", on_delete=models.CASCADE, null=True, blank=True, related_name="receipt",
    )
    image = models.FileField(storage=receipt_storage, upload_to=receipt_path, editable=False)
    extracted = models.JSONField(default=dict, blank=True)
    driver_mileage = models.PositiveIntegerField(null=True, blank=True)
    rejection_reason = models.CharField(max_length=300, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(maintenance__isnull=False, fuel_assignment__isnull=True)
                    | models.Q(maintenance__isnull=True, fuel_assignment__isnull=False)
                ),
                name="vehicle_receipt_has_one_assignment",
            ),
        ]


@receiver(post_delete, sender=VehicleReceipt)
def remove_receipt_photo(sender, instance, using, **kwargs):
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: delete_receipt_image(storage, name), using=using)
