from datetime import time, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import InMemoryStorage
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import UserProfile
from apps.bookings.models import Booking
from apps.customers.models import Customer
from apps.drivers.models import Driver
from apps.fuel.models import Fuel, FuelAssignment
from apps.vehicles.models import Vehicle
from .models import Maintenance, VehicleReceipt


class VehicleReceiptTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(VehicleReceipt._meta.get_field("image"), "storage", InMemoryStorage()))
        self.today = timezone.localdate()
        self.owner = self.make_user("receipt-owner", "Owner")
        self.driver = self.make_driver("receipt-driver")
        self.other_driver = self.make_driver("other-driver")
        self.vehicle = Vehicle.objects.create(
            registration_number="OCR101", vehicle_name="Receipt Bus", bus_type="Standard Bus",
            seat_capacity=40, manufacture_year=2024,
            insurance_expiry=self.today, road_tax_expiry=self.today,
        )

    def make_user(self, username, role):
        user = get_user_model().objects.create_user(username=username)
        UserProfile.objects.update_or_create(user=user, defaults={"role": role})
        user.refresh_from_db()
        return user

    def make_driver(self, name):
        return Driver.objects.create(
            user=self.make_user(name, "Driver"), full_name=name, license_expiry=self.today,
        )

    def image(self):
        buffer = BytesIO()
        Image.new("RGB", (150, 100), "white").save(buffer, "PNG")
        return SimpleUploadedFile("receipt.png", buffer.getvalue(), content_type="image/png")

    def submit_receipt(self, receipt, **values):
        preview = reverse("maintenance:receipt_preview", args=[receipt.pk])
        self.assertRedirects(
            self.client.post(preview, {"photo": receipt.image.name, **values}),
            reverse("maintenance:driver_receipts"),
        )

    @patch("apps.maintenance.receipt_views.read_receipt_text", return_value="")
    def test_driver_starts_multiple_refills_using_each_trips_vehicle(self, _ocr):
        customer = Customer.objects.create(first_name="Trip customer")
        other_vehicle = Vehicle.objects.create(
            registration_number="OCR202", vehicle_name="Second Receipt Bus", bus_type="Standard Bus",
            seat_capacity=40, manufacture_year=2024,
            insurance_expiry=self.today, road_tax_expiry=self.today,
        )
        trip_data = {
            "customer": customer, "pickup_location": "Airport", "destination": "City",
            "departure_time": time(8), "passenger_count": 10, "booking_status": "Confirmed",
        }
        trip = Booking.objects.create(
            **trip_data, driver=self.driver, vehicle=self.vehicle,
            travel_date=self.today - timedelta(days=1), return_date=self.today + timedelta(days=1),
        )
        future_trip = Booking.objects.create(
            **trip_data, driver=self.driver, vehicle=other_vehicle,
            travel_date=self.today + timedelta(days=2),
        )
        other_driver_trip = Booking.objects.create(
            **trip_data, driver=self.other_driver, vehicle=other_vehicle, travel_date=self.today,
        )
        self.client.force_login(self.driver.user)
        trips = self.client.get(reverse("bookings:driver_trips"))
        self.assertContains(trips, "Add fuel refill", count=1)
        self.assertEqual(list(trips.context["bookings"]), [future_trip, trip])
        url = reverse("fuel:add_trip_refill", args=[trip.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        for unavailable in (future_trip, other_driver_trip):
            self.assertEqual(self.client.post(reverse("fuel:add_trip_refill", args=[unavailable.pk])).status_code, 404)

        started = self.client.post(url, {"vehicle": other_vehicle.pk})
        refill = FuelAssignment.objects.get()
        self.assertEqual(refill.booking, trip)
        self.assertEqual(refill.vehicle, self.vehicle)
        self.assertEqual(refill.assigned_driver, self.driver)
        self.assertEqual(refill.refill_date, self.today)
        self.assertContains(self.client.get(started.url), self.vehicle.registration_number)
        self.assertEqual(self.client.post(url).url, started.url)

        self.client.post(started.url, {"image": self.image()})
        self.submit_receipt(VehicleReceipt.objects.get(fuel_assignment=refill), mileage=12345)
        self.assertNotEqual(self.client.post(url).url, started.url)
        self.assertEqual(FuelAssignment.objects.filter(booking=trip).count(), 2)

        with patch("apps.fuel.views.timezone.localdate", return_value=future_trip.travel_date):
            self.assertEqual(self.client.post(reverse("fuel:add_trip_refill", args=[future_trip.pk])).status_code, 302)
        self.assertEqual(FuelAssignment.objects.get(booking=future_trip).vehicle, other_vehicle)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("fuel:fuel_assignments")), trip.booking_number)

    @patch("apps.maintenance.receipt_views.read_receipt_text")
    def test_maintenance_receipt_is_required_and_posts_verified_cost(self, ocr):
        self.client.force_login(self.owner)
        data = {
            "vehicle": self.vehicle.pk, "assigned_driver": self.driver.pk,
            "maintenance_type": "Oil Change", "service_date": self.today.isoformat(),
            "needs_maintenance": "No", "status": "Scheduled",
        }
        self.assertRedirects(
            self.client.post(reverse("maintenance:maintenance_create"), data),
            reverse("maintenance:maintenance_list"),
        )
        task = Maintenance.objects.get()
        manual_completion = self.client.post(reverse("maintenance:maintenance_update", args=[task.pk]), {
            **data, "status": "Completed", "cost": "289.50", "mileage": "12400", "workshop": "City Automotive",
        })
        self.assertContains(manual_completion, "Review the driver")
        task.refresh_from_db()
        self.assertEqual(task.status, "Scheduled")

        upload = reverse("maintenance:receipt_upload", args=["maintenance", task.pk])
        self.client.force_login(self.other_driver.user)
        self.assertEqual(self.client.post(upload, {"image": self.image()}).status_code, 404)
        self.client.force_login(self.driver.user)
        self.assertContains(self.client.get(reverse("maintenance:driver_receipts")), self.vehicle.registration_number)
        self.assertNotContains(self.client.get(upload), 'name="cost"')
        invalid = self.client.post(upload, {
            "image": SimpleUploadedFile("receipt.png", b"fake", content_type="image/png"),
        })
        self.assertContains(invalid, "could not be opened")
        ocr.assert_not_called()

        ocr.return_value = f"Workshop: City Automotive\nDate: {self.today}\nOdometer: 12,400\nTOTAL RM 289.50"
        response = self.client.post(upload, {"image": self.image(), "cost": "0.01"})
        receipt = VehicleReceipt.objects.get(maintenance=task)
        preview = reverse("maintenance:receipt_preview", args=[receipt.pk])
        self.assertRedirects(response, preview)
        self.assertContains(self.client.get(preview), "Total paid (RM)")
        self.assertContains(self.client.get(preview), "289.50")
        self.assertEqual(receipt.extracted["cost"], "289.50")
        image_url = reverse("maintenance:receipt_image", args=[receipt.pk])
        self.assertEqual(self.client.get(image_url)["Content-Type"], "image/jpeg")
        self.client.force_login(self.other_driver.user)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertEqual(self.client.get(preview).status_code, 404)

        self.client.force_login(self.owner)
        review = reverse("maintenance:receipt_review", args=[receipt.pk])
        edit = reverse("maintenance:maintenance_update", args=[task.pk])
        self.assertRedirects(self.client.get(review), f"{edit}#receipt-review")
        response = self.client.get(edit)
        self.assertContains(response, "Open uploaded receipt in full size")
        self.assertNotContains(response, "Approve transaction")
        self.client.post(review, receipt.extracted)
        task.refresh_from_db()
        self.assertEqual(task.status, "Scheduled")
        self.client.force_login(self.driver.user)
        self.submit_receipt(receipt)
        admin_user = self.make_user("receipt-admin", "Admin")
        self.client.force_login(admin_user)
        self.assertEqual(self.client.get(image_url)["Content-Type"], "image/jpeg")
        self.assertContains(self.client.get(edit), 'value="289.50"')
        Maintenance.objects.filter(pk=task.pk).update(cost=Decimal("289.50"))
        VehicleReceipt.objects.filter(pk=receipt.pk).update(
            extracted={name: value for name, value in receipt.extracted.items() if name != "cost"},
        )
        response = self.client.get(edit)
        self.assertContains(response, 'value="289.50"', count=2)
        self.assertContains(response, "Approve transaction")
        self.assertContains(self.client.get(reverse("maintenance:maintenance_list")), f'{edit}#receipt-review')
        invalid_review = self.client.post(review, {**receipt.extracted, "cost": ""})
        self.assertContains(invalid_review, "This field is required")
        self.assertContains(invalid_review, "Save Maintenance")
        self.assertRedirects(self.client.post(review, receipt.extracted), reverse("maintenance:maintenance_list"))
        task.refresh_from_db()
        self.assertEqual(task.status, "Completed")
        self.assertEqual(task.cost, Decimal("289.50"))
        self.assertEqual(task.assigned_driver, self.driver)
        self.assertEqual(task.vehicle, self.vehicle)

    @patch("apps.maintenance.receipt_views.read_receipt_text")
    def test_fuel_assignment_replacement_and_review_keep_receipt_total(self, ocr):
        self.client.force_login(self.owner)
        assignments_url = reverse("fuel:fuel_assignments")
        self.assertRedirects(self.client.post(assignments_url, {
            "vehicle": self.vehicle.pk, "assigned_driver": self.driver.pk, "refill_date": self.today.isoformat(),
        }), assignments_url)
        task = FuelAssignment.objects.get()
        upload = reverse("maintenance:receipt_upload", args=["fuel", task.pk])

        self.client.force_login(self.driver.user)
        ocr.return_value = ""
        response = self.client.post(upload, {"image": self.image()})
        receipt = VehicleReceipt.objects.get(fuel_assignment=task)
        preview = reverse("maintenance:receipt_preview", args=[receipt.pk])
        self.assertRedirects(response, preview)
        self.assertContains(self.client.get(preview), "Needs staff verification")
        self.assertContains(self.client.get(preview), "Vehicle odometer reading (km)")
        self.assertContains(self.client.post(preview, {"photo": receipt.image.name}), "This field is required")
        self.submit_receipt(receipt, mileage=12000)
        review = reverse("maintenance:receipt_review", args=[receipt.pk])
        self.assertEqual(self.client.get(review).status_code, 403)
        self.assertFalse(Fuel.objects.exists())

        self.client.force_login(self.owner)
        self.assertContains(self.client.get(review), "No details could be read automatically")
        self.assertRedirects(self.client.post(reverse("maintenance:receipt_reject", args=[receipt.pk]), {
            "reason": "Please show the total.",
        }), review)

        self.client.force_login(self.driver.user)
        self.assertContains(self.client.get(upload), "Please show the total.")
        ocr.return_value = (
            f"PETRONAS\n{self.today}\nDIESEL\nTOTAL LITRES: 25.431\n"
            "UNIT PRICE RM/L 3.150\nTOTAL RM 80.11"
        )
        self.client.post(upload, {"image": self.image()})
        receipt.refresh_from_db()
        self.assertEqual(receipt.rejection_reason, "")
        self.assertEqual(receipt.extracted["price_per_litre"], "3.150")
        self.assertEqual(receipt.extracted["litres"], "25.431")
        self.assertNotIn("mileage", receipt.extracted)
        self.submit_receipt(receipt, mileage=12345)
        receipt.refresh_from_db()
        self.assertEqual(receipt.driver_mileage, 12345)

        self.client.force_login(self.owner)
        self.assertContains(self.client.get(review), 'value="80.11"')
        self.assertContains(self.client.get(review), 'value="12345"')
        self.assertRedirects(self.client.post(review, {**receipt.extracted, "mileage": "12345"}), assignments_url)
        self.client.post(review, receipt.extracted)
        record = Fuel.objects.get()
        self.assertEqual(record.assignment.assigned_driver, self.driver)
        self.assertEqual(record.vehicle, self.vehicle)
        self.assertEqual(record.total_cost, Decimal("80.11"))
        self.assertEqual(record.mileage, 12345)
        self.assertContains(self.client.get(reverse("fuel:fuel_list")), self.driver.full_name)
        self.client.force_login(self.driver.user)
        self.assertContains(self.client.get(preview), "Approved transaction details")
        self.assertContains(self.client.get(preview), "80.11")
