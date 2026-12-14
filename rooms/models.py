from django.core.validators import MinValueValidator
from django.db import models


class Room(models.Model):
	name = models.CharField(max_length=150)
	room_number = models.CharField(max_length=30, unique=True)
	description = models.TextField(blank=True)
	capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
	price_per_night = models.DecimalField(max_digits=10, decimal_places=2)
	image = models.ImageField(upload_to='rooms/', blank=True, null=True)
	is_active = models.BooleanField(default=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ('name', 'room_number')
		constraints = [
			models.CheckConstraint(
				condition=models.Q(capacity__gte=1),
				name='room_capacity_at_least_one',
			),
		]

	def __str__(self):
		return f'{self.name} ({self.room_number})'
