from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from rooms.models import Room

from .forms import BookingCreationForm
from .models import Booking
from .services import (
	BookingCancellationError,
	RoomUnavailableError,
	cancel_booking,
	create_booking,
)


@login_required
def booking_create(request, room_id):
	room = get_object_or_404(Room, pk=room_id)
	if not room.is_active:
		messages.error(request, 'This room is no longer available.')
		return redirect('rooms:list')

	initial = {
		'check_in': request.GET.get('check_in'),
		'check_out': request.GET.get('check_out'),
	}
	form = BookingCreationForm(
		request.POST or None,
		room=room,
		initial=initial if request.method == 'GET' else None,
	)

	if request.method == 'POST':
		if form.is_valid():
			try:
				booking = create_booking(
					user=request.user,
					room_id=room.pk,
					check_in=form.cleaned_data['check_in'],
					check_out=form.cleaned_data['check_out'],
					guests=form.cleaned_data['guests'],
				)
			except RoomUnavailableError as exc:
				messages.error(request, str(exc))
			except ValidationError as exc:
				if hasattr(exc, 'error_dict'):
					for field, errors in exc.error_dict.items():
						form.add_error(field if field in form.fields else None, errors)
				else:
					form.add_error(None, exc)
				messages.error(request, 'Please correct the booking details below.')
			else:
				messages.success(request, 'Your room booking is confirmed.')
				return redirect('bookings:confirmation', booking_reference=booking.booking_reference)
		else:
			messages.error(request, 'Please correct the booking details below.')

	return render(request, 'bookings/create.html', {'form': form, 'room': room})


@login_required
def booking_confirmation(request, booking_reference):
	booking = get_object_or_404(
		Booking.objects.select_related('room'),
		booking_reference=booking_reference,
		user=request.user,
	)
	return render(request, 'bookings/confirmation.html', {
		'booking': booking,
		'number_of_nights': (booking.check_out - booking.check_in).days,
	})


@login_required
def booking_history(request):
	today = timezone.localdate()
	page_obj = Paginator(
		Booking.objects.filter(user=request.user)
		.select_related('room', 'user')
		.order_by('-created_at', '-pk'),
		10,
	).get_page(request.GET.get('page'))
	bookings = page_obj.object_list
	return render(request, 'bookings/history.html', {
		'page_obj': page_obj,
		'today': today,
		'upcoming_bookings': [
			booking for booking in bookings
			if booking.status == Booking.Status.CONFIRMED and booking.check_in >= today
		],
		'past_bookings': [
			booking for booking in bookings
			if booking.status == Booking.Status.CONFIRMED and booking.check_in < today
		],
		'cancelled_bookings': [
			booking for booking in bookings
			if booking.status == Booking.Status.CANCELLED
		],
	})


@login_required
@require_POST
def booking_cancel(request, booking_id):
	try:
		cancel_booking(booking_id=booking_id, user=request.user)
	except Booking.DoesNotExist as exc:
		raise Http404 from exc
	except BookingCancellationError as exc:
		messages.error(request, str(exc))
	else:
		messages.success(request, 'Your booking has been cancelled.')
	return redirect('bookings:history')
