from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from .admin import RoomAdmin
from .models import Room
from bookings.models import Booking


class CreateRoomsCommandTests(TestCase):
	def test_create_rooms_command_creates_ten_numbered_rooms(self):
		call_command('create_rooms')

		room_numbers = list(
			Room.objects.filter(room_number__in=[str(number) for number in range(101, 111)])
			.values_list('room_number', flat=True)
		)

		self.assertEqual(len(room_numbers), 10)
		self.assertCountEqual(room_numbers, [str(number) for number in range(101, 111)])

	def test_create_rooms_command_is_safe_to_run_again(self):
		call_command('create_rooms')
		call_command('create_rooms')

		self.assertEqual(Room.objects.filter(room_number__in=[str(number) for number in range(101, 111)]).count(), 10)


class RoomBrowsingTests(TestCase):
	def setUp(self):
		self.active_room = Room.objects.create(
			name='Garden Suite',
			room_number='G-101',
			description='A quiet suite overlooking the courtyard.',
			capacity=2,
			price_per_night='145.00',
			is_active=True,
		)
		self.inactive_room = Room.objects.create(
			name='Closed Wing Room',
			room_number='C-201',
			description='Currently unavailable.',
			capacity=3,
			price_per_night='95.00',
			is_active=False,
		)

	def test_listing_shows_active_rooms_only(self):
		response = self.client.get(reverse('rooms:list'))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Garden Suite')
		self.assertNotContains(response, 'Closed Wing Room')

	def test_listing_is_accessible_without_authentication(self):
		response = self.client.get(reverse('rooms:list'))

		self.assertEqual(response.status_code, 200)

	def test_listing_shows_friendly_empty_state(self):
		Room.objects.all().delete()

		response = self.client.get(reverse('rooms:list'))

		self.assertContains(response, 'There are no rooms available just yet.')

	def test_room_filters_by_name_room_number_capacity_and_price(self):
		Room.objects.create(
			name='Ocean Suite',
			room_number='501',
			capacity=4,
			price_per_night='220.00',
		)
		Room.objects.create(
			name='Garden Room',
			room_number='202',
			capacity=2,
			price_per_night='90.00',
		)

		response = self.client.get(reverse('rooms:list'), {
			'search': '501',
			'capacity': '3',
			'max_price': '250',
		})

		self.assertContains(response, 'Ocean Suite')
		self.assertNotContains(response, 'Garden Room')

	def test_room_filter_by_max_price_excludes_expensive_rooms(self):
		expensive = Room.objects.create(
			name='Royal Suite',
			room_number='701',
			capacity=4,
			price_per_night='500.00',
		)

		response = self.client.get(reverse('rooms:list'), {'max_price': '200'})

		self.assertNotContains(response, expensive.name)

	def test_listing_is_paginated(self):
		for room_number in range(3, 12):
			Room.objects.create(
				name=f'Room {room_number}',
				room_number=f'P-{room_number}',
				capacity=2,
				price_per_night='100.00',
			)

		response = self.client.get(reverse('rooms:list'))

		self.assertEqual(response.context['page_obj'].paginator.num_pages, 2)
		self.assertLessEqual(len(response.context['page_obj'].object_list), 6)
		self.assertContains(response, 'Next')

	def test_room_detail_displays_room_information(self):
		response = self.client.get(reverse('rooms:detail', args=[self.active_room.pk]))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Garden Suite')
		self.assertContains(response, 'G-101')
		self.assertContains(response, 'A quiet suite overlooking the courtyard.')
		self.assertContains(response, '2 guests')
		self.assertContains(response, '$145.00')

	def test_inactive_room_detail_returns_404(self):
		response = self.client.get(reverse('rooms:detail', args=[self.inactive_room.pk]))

		self.assertEqual(response.status_code, 404)

	def test_invalid_room_id_returns_404(self):
		response = self.client.get(reverse('rooms:detail', args=[999999]))

		self.assertEqual(response.status_code, 404)

	def test_room_admin_is_registered_with_requested_controls(self):
		self.assertIsInstance(admin.site._registry[Room], RoomAdmin)
		self.assertIn('is_active', RoomAdmin.list_display)
		self.assertIn('name', RoomAdmin.search_fields)
		self.assertIn('room_number', RoomAdmin.search_fields)
		self.assertIn('is_active', RoomAdmin.list_filter)
		self.assertIn('capacity', RoomAdmin.list_filter)

	def test_room_capacity_must_be_at_least_one(self):
		room = Room(
			name='Zero Capacity Room',
			room_number='Z-000',
			capacity=0,
			price_per_night='100.00',
		)
		with self.assertRaises(ValidationError):
			room.full_clean()

		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				room.save()


class RoomAvailabilitySearchTests(TestCase):
	def setUp(self):
		self.room = Room.objects.create(
			name='Available Suite',
			room_number='A-301',
			capacity=2,
			price_per_night='160.00',
		)
		self.user = get_user_model().objects.create_user(username='guest')
		self.check_in = timezone.localdate() + timedelta(days=10)
		self.check_out = self.check_in + timedelta(days=3)
		self.url = reverse('rooms:list')

	def create_booking(self, check_in, check_out, status=Booking.Status.CONFIRMED):
		return Booking.objects.create(
			user=self.user,
			room=self.room,
			check_in=check_in,
			check_out=check_out,
			guests=1,
			price_per_night='160.00',
			total_amount='480.00',
			status=status,
		)

	def search(self, check_in=None, check_out=None):
		params = {}
		if check_in is not None:
			params['check_in'] = check_in.isoformat() if hasattr(check_in, 'isoformat') else check_in
		if check_out is not None:
			params['check_out'] = check_out.isoformat() if hasattr(check_out, 'isoformat') else check_out
		return self.client.get(self.url, params)

	def room_ids(self, response):
		return {room.pk for room in response.context['page_obj'].object_list}

	def test_confirmed_overlapping_booking_makes_room_unavailable(self):
		self.create_booking(self.check_in, self.check_in + timedelta(days=2))

		response = self.search(self.check_in + timedelta(days=1), self.check_out)

		self.assertNotIn(self.room.pk, self.room_ids(response))

	def test_cancelled_booking_does_not_block_availability(self):
		self.create_booking(
			self.check_in,
			self.check_out,
			status=Booking.Status.CANCELLED,
		)

		response = self.search(self.check_in, self.check_out)

		self.assertIn(self.room.pk, self.room_ids(response))

	def test_non_overlapping_booking_does_not_block_availability(self):
		self.create_booking(self.check_in, self.check_out)

		response = self.search(
			self.check_out + timedelta(days=1),
			self.check_out + timedelta(days=3),
		)

		self.assertIn(self.room.pk, self.room_ids(response))

	def test_same_day_checkout_and_next_checkin_is_available(self):
		self.create_booking(self.check_in, self.check_out)

		response = self.search(
			self.check_out,
			self.check_out + timedelta(days=2),
		)

		self.assertIn(self.room.pk, self.room_ids(response))

	def test_room_without_bookings_is_available(self):
		response = self.search(self.check_in, self.check_out)

		self.assertIn(self.room.pk, self.room_ids(response))

	def test_both_dates_are_required_together(self):
		response = self.search(check_in=self.check_in)

		self.assertContains(response, 'Enter both check-in and check-out dates.')
		self.assertEqual(response.context['search_form']['check_in'].value(), self.check_in.isoformat())

	def test_past_checkin_is_rejected(self):
		past_date = timezone.localdate() - timedelta(days=1)

		response = self.search(past_date, past_date + timedelta(days=2))

		self.assertContains(response, 'Check-in cannot be in the past.')

	def test_checkout_must_be_later_than_checkin(self):
		response = self.search(self.check_in, self.check_in)

		self.assertContains(response, 'Check-out must be later than check-in.')

	def test_no_available_rooms_shows_helpful_message_and_preserves_dates(self):
		self.create_booking(self.check_in, self.check_out)

		response = self.search(self.check_in, self.check_out)

		self.assertContains(response, 'No rooms are available for those dates.')
		self.assertEqual(response.context['search_form']['check_in'].value(), self.check_in.isoformat())
		self.assertEqual(response.context['search_form']['check_out'].value(), self.check_out.isoformat())
