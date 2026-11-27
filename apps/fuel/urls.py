from django.urls import path

from . import views

app_name = "fuel"

urlpatterns = [
    path("trip/<int:booking_id>/refill/", views.add_trip_refill, name="add_trip_refill"),

    path(
        "",
        views.fuel_list,
        name="fuel_list",
    ),

    path(
        "add/",
        views.fuel_create,
        name="fuel_create",
    ),

    path(
        "delete/<int:pk>/",
        views.fuel_delete,
        name="fuel_delete",
    ),

]
