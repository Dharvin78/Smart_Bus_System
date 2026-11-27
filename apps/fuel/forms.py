
from django import forms

from apps.drivers.models import Driver
from .models import Fuel, FuelAssignment


class FuelForm(forms.ModelForm):

    class Meta:
        model = Fuel

        fields = [
            "vehicle",
            "fuel_type",
            "refill_date",
            "refill_time",
            "litres",
            "price_per_litre",
            "fuel_station",
            "mileage",
            "remarks",
        ]

        widgets = {
            "vehicle": forms.Select(attrs={
                "class": "form-select"
            }),

            "fuel_type": forms.Select(attrs={
                "class": "form-select"
            }),

            "refill_date": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date"
            }),

            "refill_time": forms.TimeInput(attrs={
                "class": "form-control",
                "type": "time",
            }),

            "litres": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.001",
                "min": "0.001",
                "placeholder": "Fuel Litres"
            }),

            "price_per_litre": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.001",
                "min": "0.001",
                "placeholder": "Price Per Litre"
            }),

            "fuel_station": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Fuel Station"
            }),

            "mileage": forms.NumberInput(attrs={
                "class": "form-control",
                "min": "0",
                "placeholder": "Mileage (km)"
            }),

            "remarks": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Remarks"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "vehicle" in self.fields and self.instance.pk and hasattr(self.instance, "assignment"):
            self.fields["vehicle"].disabled = True

    # ==========================================
    # VALIDATE FUEL LITRES
    # ==========================================
    def clean_litres(self):

        litres = self.cleaned_data.get("litres")

        if litres is not None and litres <= 0:
            raise forms.ValidationError(
                "Fuel litres must be greater than zero."
            )

        return litres

    # ==========================================
    # VALIDATE PRICE PER LITRE
    # ==========================================
    def clean_price_per_litre(self):

        price = self.cleaned_data.get("price_per_litre")

        if price is not None and price <= 0:
            raise forms.ValidationError(
                "Price per litre must be greater than zero."
            )

        return price


class FuelAssignmentForm(forms.ModelForm):
    assigned_driver = forms.ModelChoiceField(
        queryset=Driver.objects.filter(user__is_active=True, user__profile__role="Driver")
        .exclude(status__in=["Leave", "Inactive"]),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = FuelAssignment
        fields = ["vehicle", "assigned_driver", "refill_date"]
        widgets = {
            "vehicle": forms.Select(attrs={"class": "form-select"}),
            "refill_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }


class AdminFuelForm(FuelForm):
    assigned_driver = forms.ModelChoiceField(
        queryset=Driver.objects.filter(user__profile__role="Driver").order_by("full_name"),
        empty_label="Select a driver",
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Driver",
    )
    receipt_image = forms.FileField(
        required=False,
        label="Receipt image",
        widget=forms.FileInput(attrs={
            "class": "form-control",
            "accept": "image/jpeg,image/png,image/webp",
        }),
    )
    receipt_total = forms.DecimalField(
        required=False,
        label="Total paid (RM)",
        max_digits=10,
        decimal_places=2,
        min_value=0.01,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
    )

    class Meta(FuelForm.Meta):
        fields = [
            "vehicle", "fuel_type", "refill_date", "refill_time", "assigned_driver",
            "litres", "price_per_litre", "receipt_total", "fuel_station", "mileage", "remarks",
        ]
