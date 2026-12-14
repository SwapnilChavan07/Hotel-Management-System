from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
	list_display = (
		'booking_reference',
		'user',
		'room',
		'check_in',
		'check_out',
		'guests',
		'status',
		'total_amount',
		'created_at',
	)
	search_fields = (
		'booking_reference',
		'user__username',
		'user__email',
		'room__name',
		'room__room_number',
	)
	list_filter = ('status', 'check_in', 'check_out', 'created_at')

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False
