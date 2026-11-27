from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("maintenance", "0008_vehiclereceipt_driver_mileage"),
    ]

    operations = [
        migrations.AddField(
            model_name="maintenance",
            name="next_service_mileage",
            field=models.PositiveIntegerField(
                blank=True,
                null=True,
                help_text="Optional odometer reading when the next service is due (km)",
            ),
        ),
    ]
