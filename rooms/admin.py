from django.contrib import admin

from .models import Room


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
	list_display = (
		'name',
		'room_number',
		'capacity',
		'price_per_night',
		'is_active',
		'created_at',
	)
	search_fields = ('name', 'room_number', 'description')
	list_filter = ('is_active', 'capacity')
