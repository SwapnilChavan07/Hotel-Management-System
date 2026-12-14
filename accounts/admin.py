from django.contrib import admin

# Register your models here.
from django.contrib import admin

from .models import Guest


@admin.register(Guest)
class GuestAdmin(admin.ModelAdmin):
	list_display = ('full_name', 'phone', 'email', 'id_proof', 'created_at')
	search_fields = ('full_name', 'phone', 'email', 'id_proof')
	list_filter = ('created_at',)
