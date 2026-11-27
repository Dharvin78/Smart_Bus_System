from django.urls import path

from . import receipt_views, views

app_name = "maintenance"

urlpatterns = [
    path("my-receipts/", receipt_views.driver_receipts, name="driver_receipts"),
    path("receipts/upload/<str:kind>/<int:pk>/", receipt_views.upload_receipt, name="receipt_upload"),
    path("receipts/<int:pk>/preview/", receipt_views.receipt_preview, name="receipt_preview"),
    path("receipts/<int:pk>/", receipt_views.review_receipt, name="receipt_review"),
    path("receipts/<int:pk>/return/", receipt_views.reject_receipt, name="receipt_reject"),
    path("receipts/<int:pk>/image/", receipt_views.receipt_image, name="receipt_image"),

    path(
        "",
        views.maintenance_list,
        name="maintenance_list",
    ),

    path(
        "add/",
        views.maintenance_create,
        name="maintenance_create",
    ),

    path(
        "edit/<int:pk>/",
        views.maintenance_update,
        name="maintenance_update",
    ),

    path(
        "delete/<int:pk>/",
        views.maintenance_delete,
        name="maintenance_delete",
    ),

]
