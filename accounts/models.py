from django.db import models



class Guest(models.Model):
	full_name = models.CharField(max_length=150)
	phone = models.CharField(max_length=20, unique=True)
	email = models.EmailField(blank=True)
	id_proof = models.CharField(max_length=100, blank=True)
	address = models.TextField(blank=True)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ('full_name', 'phone')

	def __str__(self):
		return f'{self.full_name} ({self.phone})'
