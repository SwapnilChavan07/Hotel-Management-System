from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from rooms.availability import available_rooms
from rooms.models import Room

from .models import MAX_BOOKING_TOTAL, Booking


class RoomUnavailableError(Exception):
	pass


class BookingCancellationError(Exception):
	pass


def create_booking(*, user, room_id, check_in, check_out, guests):
	if not getattr(user, 'is_authenticated', False):
		raise ValidationError('You must be logged in to create a booking.')

	if not isinstance(check_in, date) or check_in < timezone.localdate():
		raise ValidationError({'check_in': 'Check-in cannot be in the past.'})

	if not isinstance(check_out, date) or check_out <= check_in:
		raise ValidationError({'check_out': 'Check-out must be later than check-in.'})

	if not isinstance(guests, int) or guests < 1:
		raise ValidationError({'guests': 'Guest count must be at least 1.'})

	with transaction.atomic():
		try:
			room = Room.objects.select_for_update().get(pk=room_id)
		except Room.DoesNotExist as exc:
			raise RoomUnavailableError('This room is no longer available.') from exc

		if not room.is_active:
			raise RoomUnavailableError('This room is no longer available.')

		if guests > room.capacity:
			raise ValidationError({
				'guests': f'This room accommodates at most {room.capacity} guests.',
			})

		if not available_rooms(check_in, check_out).filter(pk=room.pk).exists():
			raise RoomUnavailableError('This room is already booked for those dates.')

		nights = (check_out - check_in).days
		total_amount = room.price_per_night * nights
		if total_amount > MAX_BOOKING_TOTAL:
			raise ValidationError({
				'check_out': 'The total amount exceeds the supported booking limit.',
			})

		return Booking.objects.create(
			user=user,
			room=room,
			check_in=check_in,
			check_out=check_out,
			guests=guests,
			price_per_night=room.price_per_night,
			total_amount=total_amount,
			status=Booking.Status.CONFIRMED,
		)


def cancel_booking(*, booking_id, user):
	with transaction.atomic():
		booking = Booking.objects.select_for_update().get(pk=booking_id, user=user)

		if booking.status != Booking.Status.CONFIRMED:
			raise BookingCancellationError('This booking is already cancelled.')

		if booking.check_in < timezone.localdate():
			raise BookingCancellationError('Bookings cannot be cancelled after check-in has passed.')

		booking.status = Booking.Status.CANCELLED
		booking.save(update_fields=['status'])
		return booking