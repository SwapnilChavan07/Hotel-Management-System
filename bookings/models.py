import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from rooms.models import Room

MAX_BOOKING_TOTAL = Decimal('99999999.99')


class Booking(models.Model):
	class Status(models.TextChoices):
		CONFIRMED = 'CONFIRMED', 'Confirmed'
		CANCELLED = 'CANCELLED', 'Cancelled'

	booking_reference = models.UUIDField(
		default=uuid.uuid4,
		unique=True,
		editable=False,
	)
	user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
	room = models.ForeignKey(Room, on_delete=models.PROTECT)
	check_in = models.DateField()
	check_out = models.DateField()
	guests = models.PositiveIntegerField()
	price_per_night = models.DecimalField(max_digits=10, decimal_places=2)
	total_amount = models.DecimalField(max_digits=10, decimal_places=2)
	status = models.CharField(
		max_length=10,
		choices=Status.choices,
		default=Status.CONFIRMED,
	)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ('-created_at',)
		constraints = [
			models.CheckConstraint(
				condition=Q(check_in__lt=F('check_out')),
				name='booking_check_in_before_check_out',
			),
		]

	def clean(self):
		errors = {}

		if self.check_in and self.check_out and self.check_in >= self.check_out:
			errors['check_out'] = 'Check-out must be later than check-in.'

		if self.check_in and self.check_in < timezone.localdate():
			errors['check_in'] = 'Check-in cannot be in the past.'

		if self.room_id and self.guests is not None and self.guests > self.room.capacity:
			errors['guests'] = 'Guest count cannot exceed the room capacity.'

		if self.total_amount is not None and self.total_amount > MAX_BOOKING_TOTAL:
			errors['total_amount'] = 'The total amount exceeds the supported booking limit.'

		if errors:
			raise ValidationError(errors)

	def __str__(self):
		return f'{self.booking_reference} - {self.room}'
