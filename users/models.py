from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    STAFF = "STAFF", "Staff"
    STUDENT = "STUDENT", "Student"
    EXTERNAL = "EXTERNAL", "External"


class User(AbstractUser):
    # Keep username for compatibility with Django admin; enforce unique email too.
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=30, blank=True)
    role = models.CharField(max_length=20, choices=UserRole.choices, default=UserRole.EXTERNAL)
    department = models.CharField(max_length=200, blank=True)
    profile_image = models.ImageField(upload_to="users/profiles/", blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False, help_text="Blocked users cannot make reservations.")

    def __str__(self) -> str:
        return self.get_username() or self.email
