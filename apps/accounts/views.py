# Create your views here.
from django.shortcuts import render, redirect, get_object_or_404

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.contrib import messages

from django.db.models import Q
from django.core.paginator import Paginator
from django.core.mail import send_mail
from django.conf import settings
from django.urls import reverse
from django.utils.crypto import get_random_string
from django.contrib.auth.hashers import check_password, make_password
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from datetime import timedelta
import logging
import secrets

from .models import PasswordResetPin, UserProfile
from .forms import (SignupForm, ProfileForm, CustomPasswordChangeForm, ManageUserForm,)
from .decorators import role_required
from django.db import transaction
from apps.customers.models import Customer
from apps.drivers.models import Driver

logger = logging.getLogger(__name__)
PASSWORD_RESET_PIN_LIFETIME = timedelta(minutes=5)
PASSWORD_RESET_RESEND_DELAY = timedelta(seconds=60)
PASSWORD_RESET_MAX_ATTEMPTS = 5


def _send_password_reset_pin(username):
    """Issue or resend a short-lived PIN without revealing whether an account exists."""
    user = User.objects.filter(username=username, is_active=True).first()
    if not user or not user.email:
        return "unavailable"

    now = timezone.now()
    reset_pin, _ = PasswordResetPin.objects.get_or_create(
        user=user,
        defaults={
            "pin_hash": "",
            "expires_at": now,
            "last_sent_at": now - PASSWORD_RESET_RESEND_DELAY,
        },
    )
    if now - reset_pin.last_sent_at < PASSWORD_RESET_RESEND_DELAY:
        return "cooldown"

    pin = f"{secrets.randbelow(1_000_000):06d}"
    reset_pin.pin_hash = make_password(pin)
    reset_pin.expires_at = now + PASSWORD_RESET_PIN_LIFETIME
    reset_pin.last_sent_at = now
    reset_pin.attempts = 0
    reset_pin.save(update_fields=["pin_hash", "expires_at", "last_sent_at", "attempts"])

    try:
        send_mail(
            subject="Your Smart Bus password reset PIN",
            message=(
                f"Your password reset PIN is {pin}. It expires in 5 minutes. "
                "If you did not request this, you can ignore this email."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Could not send a password reset PIN to user %s", user.pk)
        reset_pin.delete()
        return "failed"
    return "sent"


@require_http_methods(["GET", "POST"])
def password_reset_request(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        send_status = _send_password_reset_pin(username) if username else "unavailable"
        request.session["password_reset_username"] = username
        request.session["password_reset_send_status"] = send_status
        return redirect("accounts:password_reset_verify")
    return render(request, "accounts/password_reset_request.html")


@require_http_methods(["GET", "POST"])
def password_reset_verify(request):
    username = request.session.get("password_reset_username", "")
    if not username:
        return redirect("accounts:password_reset_request")

    if request.method == "POST":
        action = request.POST.get("action", "verify")
        if action == "resend":
            send_status = _send_password_reset_pin(username)
            request.session["password_reset_send_status"] = send_status
            return redirect("accounts:password_reset_verify")

        pin = request.POST.get("pin", "").strip()
        password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")
        user = User.objects.filter(username=username, is_active=True).first()
        reset_pin = PasswordResetPin.objects.filter(user=user).first() if user else None

        if not reset_pin:
            messages.error(request, "The PIN is invalid or expired. Request a new PIN.")
        elif timezone.now() >= reset_pin.expires_at:
            reset_pin.delete()
            messages.error(request, "The PIN has expired. Request a new PIN.")
        elif reset_pin.attempts >= PASSWORD_RESET_MAX_ATTEMPTS:
            reset_pin.delete()
            messages.error(request, "Too many attempts. Request a new PIN.")
        else:
            reset_pin.attempts += 1
            reset_pin.save(update_fields=["attempts"])
            if not check_password(pin, reset_pin.pin_hash):
                messages.error(request, "The PIN is incorrect.")
            elif password != confirm_password:
                messages.error(request, "The passwords do not match.")
            else:
                try:
                    validate_password(password, user=user)
                except ValidationError as exc:
                    for error in exc.messages:
                        messages.error(request, error)
                else:
                    user.set_password(password)
                    user.save(update_fields=["password"])
                    reset_pin.delete()
                    request.session.pop("password_reset_username", None)
                    messages.success(request, "Your password has been reset. You can now log in.")
                    return redirect("accounts:login")

    send_status = request.session.pop("password_reset_send_status", None)
    if send_status == "failed":
        messages.error(request, "The email service could not send the PIN. Please contact the administrator.")
    elif send_status == "cooldown":
        messages.info(request, "Please wait one minute before requesting another PIN.")
    elif send_status in {"sent", "unavailable"}:
        messages.info(request, "If an active account uses that username, a PIN has been sent to its registered email. Check your inbox and spam folder.")
    return render(request, "accounts/password_reset_verify.html", {"username": username})

def login_view(request):

    if request.user.is_authenticated:
        return redirect("dashboard")
    
    if request.method == "POST":

        username = request.POST.get("username")

        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user:

            login(request, user)

            if hasattr(user, "profile") and user.profile.must_change_password:
                messages.warning(
                    request,
                    "You must change your temporary password before continuing."
                )
                return redirect("accounts:change_password")

            messages.success(
                request,
                "Login successful."
            )

            return redirect("dashboard")

        messages.error(
            request,
            "Invalid username or password."
        )

    return render(
        request,
        "accounts/login.html"
    )

def signup_view(request):

    if request.method == "POST":

        form = SignupForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                user = User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    password=form.cleaned_data["password"]
                )

                Customer.objects.create(
                    user=user,
                    first_name=user.first_name or user.username,
                    last_name=user.last_name or "",
                    email=user.email,
                    phone=None,
                )

            # UserProfile is automatically created by signals.py

            login(request, user)

            messages.success(
                request,
                "Registration successful."
            )

            return redirect("dashboard")

    else:

        form = SignupForm()

    return render(
        request,
        "accounts/signup.html",
        {
            "form": form
        }
    )


def logout_view(request):

    logout(request)

    return redirect("accounts:login")

@login_required
def profile(request):

    return render(
        request,
        "accounts/profile.html",
    )

@login_required(login_url="accounts:login")
def edit_profile(request):

    profile = request.user.profile

    if request.method == "POST":

        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=profile,
            user=request.user
        )

        if form.is_valid():

            form.save(user=request.user)

            messages.success(
                request,
                "Profile updated successfully."
            )

            return redirect("accounts:profile")

    else:

        form = ProfileForm(
            instance=profile,
            user=request.user
        )

    return render(
        request,
        "accounts/edit_profile.html",
        {
            "form": form
        }
    )

@login_required
def change_password(request):
    if request.method == "POST":
        form = CustomPasswordChangeForm(
            request.user,
            request.POST
        )

        if form.is_valid():
            user = form.save()

            # Mark temporary password as changed
            if hasattr(user, "profile"):
                user.profile.must_change_password = False
                user.profile.save(
                    update_fields=["must_change_password"]
                )

            messages.success(
                request,
                "Your password has been changed successfully."
            )

            return redirect("dashboard")

    else:
        form = CustomPasswordChangeForm(request.user)

    return render(
        request,
        "accounts/change_password.html",
        {
            "form": form,
            "force_change": getattr(
                request.user.profile,
                "must_change_password",
                False
            ),
        }
    )

@login_required
def user_list(request):

    current_role = request.user.profile.role

    # ---------------------------------
    # Permission
    # ---------------------------------
    if current_role not in [
        UserProfile.OWNER,
        UserProfile.ADMIN,
    ]:
        messages.error(
            request,
            "You do not have permission to access user management."
        )
        return redirect("dashboard")

    # ---------------------------------
    # Roles this user is allowed to see
    # ---------------------------------
    if current_role == UserProfile.OWNER:
        allowed_roles = [
            UserProfile.OWNER,
            UserProfile.ADMIN,
            UserProfile.DRIVER,
            UserProfile.CUSTOMER,
        ]
    else:
        allowed_roles = [
            UserProfile.DRIVER,
            UserProfile.CUSTOMER,
        ]

    # ---------------------------------
    # Filter
    # ---------------------------------
    user_type = request.GET.get("type", "all").lower()

    if user_type == "staff":

        filter_roles = [
            role for role in [
                UserProfile.OWNER,
                UserProfile.ADMIN,
                UserProfile.DRIVER,
            ]
            if role in allowed_roles
        ]

    elif user_type == "customers":

        filter_roles = [UserProfile.CUSTOMER]

    else:

        user_type = "all"
        filter_roles = allowed_roles

    # ---------------------------------
    # Users
    # ---------------------------------
    users = (
        User.objects
        .select_related("profile")
        .filter(profile__role__in=filter_roles)
        .order_by("username")
    )

    # ---------------------------------
    # Search
    # ---------------------------------
    search = request.GET.get("search", "").strip()

    if search:

        users = users.filter(
            Q(username__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search)
        )

    # ---------------------------------
    # Counts
    # ---------------------------------
    all_count = (
        User.objects
        .filter(profile__role__in=allowed_roles)
        .count()
    )

    staff_count = (
        User.objects
        .filter(
            profile__role__in=[
                role for role in [
                    UserProfile.OWNER,
                    UserProfile.ADMIN,
                    UserProfile.DRIVER,
                ]
                if role in allowed_roles
            ]
        )
        .count()
    )

    customer_count = (
        User.objects
        .filter(
            profile__role=UserProfile.CUSTOMER
        )
        .count()
    )

    # ---------------------------------
    # Pagination
    # ---------------------------------
    paginator = Paginator(users, 10)

    page_number = request.GET.get("page")

    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "accounts/user_list.html",
        {
            "users": page_obj,
            "page_obj": page_obj,
            "search": search,
            "role": current_role,
            "user_type": user_type,

            "all_count": all_count,
            "staff_count": staff_count,
            "customer_count": customer_count,

            "is_paginated": page_obj.has_other_pages(),
        }
    )

def sync_driver_record(user, cleaned_data):
    if cleaned_data["role"] != UserProfile.DRIVER:
        return

    full_name = (
        f"{user.first_name} {user.last_name}".strip()
        or user.username
    )

    Driver.objects.update_or_create(
        user=user,
        defaults={
            "full_name": full_name,
            "phone": cleaned_data.get("phone") or "",
            "email": user.email,
            "license_expiry": cleaned_data["driver_license_expiry"],
            "status": cleaned_data["driver_status"],
        }
    )


def sync_customer_record(user, cleaned_data):
    if cleaned_data["role"] != UserProfile.CUSTOMER:
        return

    Customer.objects.update_or_create(
        user=user,
        defaults={
            "first_name": user.first_name or user.username,
            "last_name": user.last_name or "",
            "email": user.email,
            "phone": None,
            "address": "",
            "city": "",
            "state": "",
            "postcode": "",
            "gender": "",
        },
    )


@login_required
def user_create(request):
    current_role = request.user.profile.role

    if current_role not in [UserProfile.OWNER, UserProfile.ADMIN]:
        messages.error(
            request,
            "You do not have permission to create users."
        )
        return redirect("dashboard")

    if request.method == "POST":
        form = ManageUserForm(
            request.POST,
            user=request.user
        )

        if form.is_valid():
            temporary_password = get_random_string(length=12)

            login_url = request.build_absolute_uri(
                reverse("accounts:login")
            )

            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    user.set_password(temporary_password)
                    user.save()

                    UserProfile.objects.update_or_create(
                        user=user,
                        defaults={
                            "role": form.cleaned_data["role"],
                            "phone": form.cleaned_data["phone"],
                            "must_change_password": True,
                        }
                    )

                    # Create linked Driver record when applicable.
                    sync_driver_record(user, form.cleaned_data)
                    # Booking features require a linked Customer record.
                    sync_customer_record(user, form.cleaned_data)

                    subject = (
                        "Smart Bus Management System - Account Created"
                    )

                    message = f"""
Hello {user.first_name or user.username},

Your account has been created for the Smart Bus Management System.

Account Details
----------------
Username: {user.username}
Temporary Password: {temporary_password}
Role: {form.cleaned_data["role"]}

Login here:
{login_url}

IMPORTANT:
This is a temporary password.

You will be required to change your password when you first log in.

Please do not share your login credentials with anyone.

Regards,
Smart Bus Management System
"""

                    send_mail(
                        subject,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [user.email],
                        fail_silently=False,
                    )

            except Exception:
                logger.exception("Failed to create user account or send credentials email")
                messages.error(
                    request,
                    "Account creation failed. The account was not saved. "
                    "Check the server log for the exact error. If it mentions "
                    "email or SMTP, verify EMAIL_HOST_USER, "
                    "EMAIL_HOST_PASSWORD, and DEFAULT_FROM_EMAIL."
                )
            else:
                messages.success(
                    request,
                    f"User '{user.username}' created successfully. "
                    "Login credentials have been sent to their email."
                )
                return redirect("accounts:user_list")

    else:
        form = ManageUserForm(user=request.user)

    return render(
        request,
        "accounts/user_form.html",
        {
            "form": form,
            "title": "Add User",
            "role": current_role,
        }
    )

@login_required
def user_update(request, pk):
    current_role = request.user.profile.role

    if current_role not in [UserProfile.OWNER, UserProfile.ADMIN]:
        messages.error(
            request,
            "You do not have permission to edit users."
        )
        return redirect("dashboard")

    target_user = get_object_or_404(
        User.objects.select_related("profile"),
        pk=pk
    )

    target_role = target_user.profile.role

    # Admin restrictions
    if current_role == UserProfile.ADMIN:
        if target_role not in [
            UserProfile.DRIVER,
            UserProfile.CUSTOMER
        ]:
            messages.error(
                request,
                "Admins can only manage Drivers and Customers."
            )
            return redirect("accounts:user_list")

    if request.method == "POST":
        form = ManageUserForm(
            request.POST,
            instance=target_user,
            profile=target_user.profile,
            user=request.user
        )

        if form.is_valid():
            with transaction.atomic():
                updated_user = form.save()
                sync_driver_record(updated_user, form.cleaned_data)

            messages.success(
                request,
                f"User '{target_user.username}' updated successfully."
            )

            return redirect("accounts:user_list")

    else:
        form = ManageUserForm(
            instance=target_user,
            profile=target_user.profile,
            user=request.user
        )

    return render(
        request,
        "accounts/user_form.html",
        {
            "form": form,
            "title": "Edit User",
            "role": current_role,
            "editing_user": target_user,
        }
    )

@login_required
def user_delete(request, pk):

    current_role = request.user.profile.role

    target_user = get_object_or_404(
        User.objects.select_related("profile"),
        pk=pk
    )

    target_role = target_user.profile.role

    if current_role == UserProfile.OWNER:

        allowed_roles = [
            UserProfile.OWNER,
            UserProfile.ADMIN,
            UserProfile.DRIVER,
            UserProfile.CUSTOMER,
        ]

    elif current_role == UserProfile.ADMIN:

        allowed_roles = [
            UserProfile.DRIVER,
            UserProfile.CUSTOMER,
        ]

    else:

        messages.error(
            request,
            "You do not have permission to delete users."
        )

        return redirect("dashboard")

    if target_role not in allowed_roles:

        messages.error(
            request,
            "You do not have permission to delete this user."
        )

        return redirect("accounts:user_list")

    # Prevent deleting yourself
    if target_user == request.user:

        messages.error(
            request,
            "You cannot delete your own account."
        )

        return redirect("accounts:user_list")

    if request.method == "POST":

        target_user.delete()

        messages.success(
            request,
            "User deleted successfully."
        )

        return redirect("accounts:user_list")

    return render(
        request,
        "accounts/user_delete.html",
        {
            "target_user": target_user,
        }
    )
