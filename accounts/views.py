from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import Q
from django.db.models import Sum
from django.utils import timezone
from decimal import Decimal

from bookings.models import Booking
from rooms.models import Room
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CustomerAuthenticationForm, GuestForm, RegistrationForm
from .models import Guest


def home(request):
	today = timezone.localdate()
	active_rooms = Room.objects.filter(is_active=True)
	confirmed = Booking.objects.filter(status=Booking.Status.CONFIRMED)
	upcoming = confirmed.filter(check_in__gte=today)
	total_revenue = confirmed.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
	recent_bookings = Booking.objects.select_related('room', 'user').order_by('-created_at')[:5]

	occupied_bookings = confirmed.filter(
		check_in__lte=today,
		check_out__gt=today,
	).select_related('room').order_by('-check_out')

	occupied_by_room = {}
	for booking in occupied_bookings:
		if booking.room_id not in occupied_by_room:
			occupied_by_room[booking.room_id] = booking

	booked_room_count = len(occupied_by_room)
	active_room_count = active_rooms.count()
	available_today = active_room_count - booked_room_count

	room_page = Paginator(active_rooms.order_by('room_number', 'name'), 6).get_page(
		request.GET.get('page')
	)
	for room in room_page.object_list:
		booking = occupied_by_room.get(room.pk)
		room.dashboard_status = 'Booked' if booking else 'Available'
		room.booking_end_date = booking.check_out if booking else None
		room.occupying_guest = booking.user if booking else None

	context = {
		'today': today,
		'active_room_count': active_room_count,
		'available_room_count': available_today,
		'booked_room_count': booked_room_count,
		'confirmed_booking_count': confirmed.count(),
		'upcoming_booking_count': upcoming.count(),
		'today_checkin_count': confirmed.filter(check_in=today).count(),
		'total_revenue': total_revenue,
		'recent_bookings': recent_bookings,
		'room_page': room_page,
	}
	return render(request, 'home.html', context)


def register(request):
	if request.user.is_authenticated:
		return redirect('home')

	form = RegistrationForm(request.POST or None)
	if request.method == 'POST':
		if form.is_valid():
			try:
				with transaction.atomic():
					user = form.save()
			except IntegrityError:
				user_model = get_user_model()
				if user_model.objects.filter(email__iexact=form.cleaned_data['email']).exists():
					form.add_error('email', 'An account with this email address already exists.')
				elif user_model.objects.filter(username=form.cleaned_data['username']).exists():
					form.add_error('username', 'A user with that username already exists.')
				else:
					raise
			else:
				login(request, user)
				messages.success(request, 'Your account has been created.')
				return redirect('home')
		messages.error(request, 'Please correct the errors below.')

	return render(request, 'accounts/register.html', {'form': form})


class CustomerLoginView(LoginView):
	authentication_form = CustomerAuthenticationForm
	template_name = 'accounts/login.html'
	redirect_authenticated_user = True

	def form_valid(self, form):
		messages.success(self.request, 'You are now logged in.')
		return super().form_valid(form)

	def form_invalid(self, form):
		messages.error(self.request, 'The username or password is incorrect.')
		return super().form_invalid(form)


@login_required
@require_POST
def customer_logout(request):
	logout(request)
	messages.info(request, 'You have been logged out.')
	return redirect('home')


def guest_list(request):
	query = request.GET.get('q', '').strip()
	guests = Guest.objects.all()
	if query:
		guests = guests.filter(
			Q(full_name__icontains=query)
			| Q(phone__icontains=query)
			| Q(email__icontains=query)
			| Q(id_proof__icontains=query)
		)

	page_obj = Paginator(guests, 10).get_page(request.GET.get('page'))
	query_params = request.GET.copy()
	query_params.pop('page', None)
	return render(request, 'accounts/guests/list.html', {
		'page_obj': page_obj,
		'query': query,
		'query_string': query_params.urlencode(),
	})


def guest_create(request):
	form = GuestForm(request.POST or None)
	if request.method == 'POST':
		if form.is_valid():
			guest = form.save()
			messages.success(request, f'Guest "{guest.full_name}" created successfully.')
			return redirect('accounts:guest-detail', guest_id=guest.pk)
		messages.error(request, 'Please correct the guest details below.')
	return render(request, 'accounts/guests/form.html', {
		'form': form,
		'title': 'Add guest',
		'submit_label': 'Create guest',
	})


def guest_detail(request, guest_id):
	guest = get_object_or_404(Guest, pk=guest_id)
	return render(request, 'accounts/guests/detail.html', {'guest': guest})


def guest_edit(request, guest_id):
	guest = get_object_or_404(Guest, pk=guest_id)
	form = GuestForm(request.POST or None, instance=guest)
	if request.method == 'POST':
		if form.is_valid():
			form.save()
			messages.success(request, f'Guest "{guest.full_name}" updated successfully.')
			return redirect('accounts:guest-detail', guest_id=guest.pk)
		messages.error(request, 'Please correct the guest details below.')
	return render(request, 'accounts/guests/form.html', {
		'form': form,
		'title': f'Edit {guest.full_name}',
		'submit_label': 'Save changes',
		'guest': guest,
	})


@require_POST
def guest_delete(request, guest_id):
	guest = get_object_or_404(Guest, pk=guest_id)
	name = guest.full_name
	guest.delete()
	messages.success(request, f'Guest "{name}" deleted successfully.')
	return redirect('accounts:guest-list')
