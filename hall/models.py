from django.conf import settings
from django.db import models


class HallType(models.TextChoices):
    LECTURE_HALL = "LECTURE_HALL", "Lecture Hall"
    EXAM_HALL = "EXAM_HALL", "Exam Hall"
    SEMINAR_ROOM = "SEMINAR_ROOM", "Seminar Room"
    EVENT_HALL = "EVENT_HALL", "Event Hall"
    CONFERENCE_HALL = "CONFERENCE_HALL", "Conference Hall"


class Hall(models.Model):
    name = models.CharField(max_length=200)
    hall_type = models.CharField(max_length=30, choices=HallType.choices)
    capacity = models.PositiveIntegerField(default=0)

    faculty = models.CharField(max_length=200)
    building = models.CharField(max_length=200)
    location_description = models.CharField(max_length=255, blank=True)

    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="halls/images/", null=True, blank=True)

    price_per_hour = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["faculty", "building", "name"]

    def __str__(self) -> str:
        return self.name


class HallImage(models.Model):
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE, related_name="gallery_images")
    image = models.ImageField(upload_to="halls/gallery/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"Image for {self.hall.name}"


class Facility(models.Model):
    name = models.CharField(max_length=150, unique=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class HallFacility(models.Model):
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE)
    facility = models.ForeignKey(Facility, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("hall", "facility")

    def __str__(self) -> str:
        return f"{self.hall.name} - {self.facility.name}"


class HallBookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "hall")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user} bookmarked {self.hall}"
