from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rooms.models import Room
from rooms.availability import available_rooms

from .admin import BookingAdmin
from .models import Booking
from .services import create_booking


class BookingCreationTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='booking-customer')
		self.room = Room.objects.create(
			name='Harbor Room',
			room_number='H-401',
			capacity=2,
			price_per_night='125.00',
		)
		self.check_in = timezone.localdate() + timedelta(days=8)
		self.check_out = self.check_in + timedelta(days=3)
		self.create_url = reverse('bookings:create', args=[self.room.pk])

	def form_data(self, **overrides):
		data = {
			'check_in': self.check_in.isoformat(),
			'check_out': self.check_out.isoformat(),
			'guests': '2',
		}
		data.update(overrides)
		return data

	def test_successful_booking_calculates_total_and_saves_price_snapshot(self):
		self.client.force_login(self.user)
		self.room.price_per_night = '140.00'
		self.room.save(update_fields=['price_per_night'])
		response = self.client.post(
			self.create_url,
			self.form_data(price_per_night='0.01', total_amount='0.01', user='someone-else'),
		)

		booking = Booking.objects.get()
		self.assertRedirects(
			response,
			reverse('bookings:confirmation', args=[booking.booking_reference]),
		)
		self.assertEqual(booking.user, self.user)
		self.assertEqual(booking.price_per_night, Decimal('140.00'))
		self.assertEqual(booking.total_amount, Decimal('420.00'))
		self.assertEqual(booking.status, Booking.Status.CONFIRMED)
		self.assertTrue(booking.booking_reference)

		self.room.price_per_night = '200.00'
		self.room.save(update_fields=['price_per_night'])
		booking.refresh_from_db()
		self.assertEqual(booking.price_per_night, Decimal('140.00'))
		self.assertEqual(booking.total_amount, Decimal('420.00'))

	def test_confirmation_displays_booking_summary_and_is_user_scoped(self):
		self.client.force_login(self.user)
		response = self.client.post(self.create_url, self.form_data())
		booking = Booking.objects.get()

		confirmation = self.client.get(response.url)

		self.assertContains(confirmation, str(booking.booking_reference))
		self.assertContains(confirmation, 'Harbor Room')
		self.assertContains(confirmation, '3')
		self.assertContains(confirmation, '$125.00')
		self.assertContains(confirmation, '$375.00')
		self.assertContains(confirmation, 'Confirmed')

		other_user = get_user_model().objects.create_user(username='other-customer')
		self.client.force_login(other_user)
		self.assertEqual(self.client.get(response.url).status_code, 404)

	def test_booking_creation_requires_authentication(self):
		response = self.client.post(self.create_url, self.form_data())

		self.assertRedirects(
			response,
			reverse('accounts:login') + f'?next={self.create_url}',
		)
		self.assertFalse(Booking.objects.exists())

	def test_invalid_dates_are_rejected(self):
		self.client.force_login(self.user)
		past_date = timezone.localdate() - timedelta(days=1)
		response = self.client.post(
			self.create_url,
			self.form_data(check_in=past_date.isoformat()),
		)
		self.assertContains(response, 'Check-in cannot be in the past.')
		self.assertFalse(Booking.objects.exists())

		response = self.client.post(
			self.create_url,
			self.form_data(check_out=self.check_in.isoformat()),
		)
		self.assertContains(response, 'Check-out must be later than check-in.')
		self.assertFalse(Booking.objects.exists())

	def test_capacity_and_minimum_guest_validation(self):
		self.client.force_login(self.user)
		response = self.client.post(self.create_url, self.form_data(guests='3'))
		self.assertContains(response, 'This room accommodates at most 2 guests.')
		self.assertFalse(Booking.objects.exists())

		response = self.client.post(self.create_url, self.form_data(guests='0'))
		self.assertContains(response, 'Guest count must be at least 1.')
		self.assertFalse(Booking.objects.exists())

	def test_total_amount_overflow_is_rejected(self):
		self.client.force_login(self.user)
		self.room.price_per_night = '99999999.99'
		self.room.save(update_fields=['price_per_night'])

		response = self.client.post(self.create_url, self.form_data())

		self.assertContains(response, 'The total amount exceeds the supported booking limit.')
		self.assertFalse(Booking.objects.exists())

	def test_inactive_room_cannot_be_booked(self):
		self.client.force_login(self.user)
		self.room.is_active = False
		self.room.save(update_fields=['is_active'])

		response = self.client.post(self.create_url, self.form_data())

		self.assertRedirects(response, reverse('rooms:list'))
		self.assertFalse(Booking.objects.exists())

	def test_unavailable_room_cannot_be_booked(self):
		self.client.force_login(self.user)
		Booking.objects.create(
			user=self.user,
			room=self.room,
			check_in=self.check_in,
			check_out=self.check_out,
			guests=1,
			price_per_night='125.00',
			total_amount='375.00',
		)

		response = self.client.post(self.create_url, self.form_data())

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'This room is already booked for those dates.')
		self.assertEqual(Booking.objects.count(), 1)

	def test_service_locks_room_before_creating_booking(self):
		with patch(
			'bookings.services.Room.objects.select_for_update',
			wraps=Room.objects.select_for_update,
		) as lock_room:
			create_booking(
				user=self.user,
				room_id=self.room.pk,
				check_in=self.check_in,
				check_out=self.check_out,
				guests=1,
			)

		lock_room.assert_called_once_with()

	def test_booking_admin_does_not_bypass_booking_service(self):
		self.assertFalse(BookingAdmin.has_add_permission(None, None))
		self.assertFalse(BookingAdmin.has_change_permission(None, None))
		self.assertFalse(BookingAdmin.has_delete_permission(None, None))


class BookingHistoryAndCancellationTests(TestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(username='history-customer')
		self.other_user = get_user_model().objects.create_user(username='other-history-customer')
		self.room = Room.objects.create(
			name='Courtyard Room',
			room_number='C-502',
			capacity=2,
			price_per_night='110.00',
		)
		self.today = timezone.localdate()
		self.future_check_in = self.today + timedelta(days=12)
		self.future_check_out = self.future_check_in + timedelta(days=2)
		self.history_url = reverse('bookings:history')

	def create_booking(
		self,
		*,
		user=None,
		check_in=None,
		check_out=None,
		status=Booking.Status.CONFIRMED,
	):
		check_in = check_in or self.future_check_in
		check_out = check_out or check_in + timedelta(days=2)
		return Booking.objects.create(
			user=user or self.user,
			room=self.room,
			check_in=check_in,
			check_out=check_out,
			guests=1,
			price_per_night='110.00',
			total_amount='220.00',
			status=status,
		)

	def cancel_url(self, booking):
		return reverse('bookings:cancel', args=[booking.pk])

	def test_history_shows_only_current_customers_bookings(self):
		self.client.force_login(self.user)
		own_booking = self.create_booking()
		other_booking = self.create_booking(user=self.other_user)

		response = self.client.get(self.history_url)

		self.assertContains(response, str(own_booking.booking_reference))
		self.assertContains(response, 'Guest:')
		self.assertContains(response, 'history-customer')
		self.assertNotContains(response, str(other_booking.booking_reference))
		self.assertEqual(response.context['page_obj'].paginator.count, 1)

	def test_history_orders_bookings_newest_first(self):
		self.client.force_login(self.user)
		older = self.create_booking()
		newer = self.create_booking(check_in=self.future_check_in + timedelta(days=5))
		Booking.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=2))
		Booking.objects.filter(pk=newer.pk).update(created_at=timezone.now())

		response = self.client.get(self.history_url)

		ordered = list(response.context['page_obj'].object_list)
		self.assertEqual([booking.pk for booking in ordered], [newer.pk, older.pk])

	def test_history_separates_upcoming_and_past_bookings(self):
		self.client.force_login(self.user)
		upcoming = self.create_booking()
		past = self.create_booking(
			check_in=self.today - timedelta(days=4),
			check_out=self.today - timedelta(days=2),
		)

		response = self.client.get(self.history_url)

		self.assertEqual([booking.pk for booking in response.context['upcoming_bookings']], [upcoming.pk])
		self.assertEqual([booking.pk for booking in response.context['past_bookings']], [past.pk])
		self.assertContains(response, 'Upcoming stays')
		self.assertContains(response, 'Past or started stays')

	def test_successful_cancellation_updates_status_and_message(self):
		self.client.force_login(self.user)
		booking = self.create_booking()

		response = self.client.post(self.cancel_url(booking), follow=True)

		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.Status.CANCELLED)
		self.assertRedirects(response, self.history_url)
		self.assertContains(response, 'Your booking has been cancelled.')

	def test_another_customer_cannot_cancel_booking(self):
		self.client.force_login(self.other_user)
		booking = self.create_booking()

		response = self.client.post(self.cancel_url(booking))

		self.assertEqual(response.status_code, 404)
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.Status.CONFIRMED)

	def test_already_cancelled_booking_cannot_be_cancelled_again(self):
		self.client.force_login(self.user)
		booking = self.create_booking(status=Booking.Status.CANCELLED)

		response = self.client.post(self.cancel_url(booking), follow=True)

		self.assertContains(response, 'This booking is already cancelled.')
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.Status.CANCELLED)

	def test_cancelled_future_booking_appears_in_cancelled_section(self):
		self.client.force_login(self.user)
		booking = self.create_booking(status=Booking.Status.CANCELLED)

		response = self.client.get(self.history_url)

		self.assertContains(response, 'Cancelled stays')
		self.assertContains(response, 'Cancelled')
		self.assertNotContains(response, 'Upcoming stays')
		self.assertNotContains(response, 'Cancel booking')

	def test_past_booking_cannot_be_cancelled(self):
		self.client.force_login(self.user)
		booking = self.create_booking(
			check_in=self.today - timedelta(days=2),
			check_out=self.today + timedelta(days=1),
		)

		response = self.client.post(self.cancel_url(booking), follow=True)

		self.assertContains(response, 'Bookings cannot be cancelled after check-in has passed.')
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.Status.CONFIRMED)

	def test_get_request_cannot_cancel_booking(self):
		self.client.force_login(self.user)
		booking = self.create_booking()

		response = self.client.get(self.cancel_url(booking))

		self.assertEqual(response.status_code, 405)
		booking.refresh_from_db()
		self.assertEqual(booking.status, Booking.Status.CONFIRMED)

	def test_cancelled_booking_no_longer_blocks_room_availability(self):
		self.client.force_login(self.user)
		booking = self.create_booking()
		self.assertFalse(
			available_rooms(booking.check_in, booking.check_out).filter(pk=self.room.pk).exists()
		)

		self.client.post(self.cancel_url(booking))

		self.assertTrue(
			available_rooms(booking.check_in, booking.check_out).filter(pk=self.room.pk).exists()
		)

	def test_history_requires_authentication(self):
		response = self.client.get(self.history_url)

		self.assertRedirects(
			response,
			reverse('accounts:login') + f'?next={self.history_url}',
		)

