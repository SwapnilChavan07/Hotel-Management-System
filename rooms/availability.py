from bookings.models import Booking

from .models import Room


def available_rooms(check_in, check_out):
	confirmed_overlaps = Booking.objects.filter(
		status=Booking.Status.CONFIRMED,
		check_in__lt=check_out,
		check_out__gt=check_in,
	).values('room_id')

	return Room.objects.filter(is_active=True).exclude(pk__in=confirmed_overlaps)