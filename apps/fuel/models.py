# Create your models here.
from django.db import models
from django.utils import timezone

from apps.vehicles.models import Vehicle


class Fuel(models.Model):

    FUEL_TYPE_CHOICES = [
        ("Diesel", "Diesel"),
        ("Petrol", "Petrol"),
    ]

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.CASCADE,
        related_name="fuel_records",
    )

    assigned_driver = models.ForeignKey(
        "drivers.Driver",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="direct_fuel_records",
    )

    fuel_type = models.CharField(
        max_length=20,
        choices=FUEL_TYPE_CHOICES,
    )

    refill_date = models.DateField()

    refill_time = models.TimeField(null=True, blank=True)

    litres = models.DecimalField(
        max_digits=9,
        decimal_places=3,
    )

    price_per_litre = models.DecimalField(
        max_digits=9,
        decimal_places=3,
    )

    total_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
    )

    receipt_total = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    fuel_station = models.CharField(
        max_length=150,
    )

    mileage = models.PositiveIntegerField(
        help_text="Vehicle mileage during refill (km)"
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

    class Meta:
        ordering = [
            "-refill_date",
            "-created_at",
        ]

    def save(self, *args, **kwargs):
        self.total_cost = (
            self.receipt_total if self.receipt_total is not None
            else self.litres * self.price_per_litre
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.vehicle.registration_number} "
            f"- {self.refill_date}"
        )


class FuelAssignment(models.Model):
    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="fuel_assignments",
    )
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name="fuel_assignments")
    assigned_driver = models.ForeignKey(
        "drivers.Driver", on_delete=models.SET_NULL, null=True, related_name="fuel_assignments",
    )
    refill_date = models.DateField()
    posted_fuel = models.OneToOneField(
        Fuel, on_delete=models.RESTRICT, null=True, blank=True, related_name="assignment",
    )

    class Meta:
        ordering = ["-refill_date", "-pk"]
