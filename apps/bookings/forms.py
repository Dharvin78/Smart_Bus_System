from django import forms
from django.utils import timezone
from datetime import timedelta
from .models import Booking
from decimal import Decimal


def _one_year_from(value):
    """Add one calendar year, using the last valid day for leap day."""
    try:
        return value.replace(year=value.year + 1)
    except ValueError:
        return value.replace(year=value.year + 1, day=28)

class BookingForm(forms.ModelForm):

    class Meta:

        model = Booking

        fields = [
            "customer",
            "vehicle",
            "driver",
            "pickup_location",
            "destination",
            "travel_date",
            "departure_time",
            "return_date",
            "passenger_count",
            "total_price",
            "booking_status",
            "payment_status",
            "remarks",
        ]

        widgets = {

            "customer": forms.Select(attrs={
                "class": "form-select"
            }),

            "vehicle": forms.Select(attrs={
                "class": "form-select"
            }),

            "driver": forms.Select(attrs={
                "class": "form-select"
            }),

            "pickup_location": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Pickup Location"
            }),

            "destination": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Destination"
            }),

            "travel_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date"
            }),

            "departure_time": forms.TimeInput(attrs={
                "class": "form-control",
                "type": "time"
            }),

            "return_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date"
            }),

            "passenger_count": forms.NumberInput(attrs={
                "class": "form-control"
            }),

            "total_price": forms.NumberInput(attrs={
                "class": "form-control"
            }),

            "booking_status": forms.Select(attrs={
                "class": "form-select"
            }),

            "payment_status": forms.Select(attrs={
                "class": "form-select"
            }),

            "remarks": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3
            }),

        }


class BookingReviewForm(forms.Form):

    vehicle = forms.ModelChoiceField(
        queryset=None,
        required=True,
        empty_label="Select Vehicle",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    driver = forms.ModelChoiceField(
        queryset=None,
        required=True,
        empty_label="Select Driver",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    total_price = forms.DecimalField(
        required=True,
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "min": "0.01",
            "step": "0.01",
            "placeholder": "Enter booking price",
        }),
    )

    approval_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Enter optional approval notes...",
        }),
    )

    def __init__(self, *args, **kwargs):
        vehicle_queryset = kwargs.pop("vehicle_queryset", None)
        driver_queryset = kwargs.pop("driver_queryset", None)
        passenger_count = kwargs.pop("passenger_count", None)

        super().__init__(*args, **kwargs)

        from apps.vehicles.models import Vehicle
        from apps.drivers.models import Driver

        self.fields["vehicle"].queryset = (
            vehicle_queryset
            if vehicle_queryset is not None
            else Vehicle.objects.filter(status="Available")
        )
        if passenger_count is not None:
            self.fields["vehicle"].queryset = self.fields["vehicle"].queryset.filter(
                seat_capacity__gte=passenger_count + 2,
            )
        self.fields["vehicle"].label_from_instance = lambda vehicle: (
            f"{vehicle.registration_number} - {vehicle.vehicle_name} "
            f"({max(0, min(42, vehicle.seat_capacity - 2))} passenger seats)"
        )

        self.fields["driver"].queryset = (
            driver_queryset
            if driver_queryset is not None
            else Driver.objects.filter(status="Available")
        )

class BookingRejectForm(forms.Form):

    reason = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Enter optional rejection notes...",
        }),
    )

class CustomerBookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = [
            "pickup_location",
            "destination",
            "travel_date",
            "departure_time",
            "return_date",
            "passenger_count",
            "remarks",
        ]

        widgets = {
            "pickup_location": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Pickup Location",
            }),
            "destination": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Destination",
            }),
            "travel_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "departure_time": forms.TimeInput(attrs={
                "class": "form-control",
                "type": "time",
            }),
            "return_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",
            }),
            "passenger_count": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 1,
                "max": 42,
            }),
            "remarks": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Additional requirements (optional)",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        earliest = today + timedelta(days=1)
        latest = _one_year_from(today)

        for field_name in ("travel_date", "return_date"):
            self.fields[field_name].widget.attrs.update({
                "min": earliest.isoformat(),
                "max": latest.isoformat(),
            })

    def clean(self):
        cleaned_data = super().clean()
        today = timezone.localdate()
        latest = _one_year_from(today)
        travel_date = cleaned_data.get("travel_date")
        return_date = cleaned_data.get("return_date")

        if travel_date:
            if travel_date <= today:
                self.add_error(
                    "travel_date",
                    "Choose a departure date after today. Same-day and past bookings are not available.",
                )
            elif travel_date > latest:
                self.add_error(
                    "travel_date",
                    "Bookings can be made up to 12 months in advance.",
                )

        if return_date:
            if travel_date and return_date < travel_date:
                self.add_error("return_date", "Return date cannot be before the departure date.")
            if return_date > latest:
                self.add_error(
                    "return_date",
                    "The return date must be within 12 months from today.",
                )

        return cleaned_data

    def clean_passenger_count(self):
        count = self.cleaned_data["passenger_count"]

        if count < 1 or count > 42:
            raise forms.ValidationError(
                "Passenger count must be between 1 and 42."
            )

        return count
