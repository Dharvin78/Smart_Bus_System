from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("drivers", "0006_alter_driver_status"),
        ("fuel", "0003_fuelassignment_booking"),
    ]

    operations = [
        migrations.AddField(
            model_name="fuel",
            name="refill_time",
            field=models.TimeField(blank=True, null=True),
        ),
    ]
