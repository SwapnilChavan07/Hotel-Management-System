from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from .models import Guest

from rooms.models import Room
from bookings.models import Booking


class DashboardTests(TestCase):
	def test_home_displays_modern_dashboard_statistics(self):
		room = Room.objects.create(
			name='Aurelia Suite',
			room_number='801',
			capacity=2,
			price_per_night='180.00',
		)
		user = get_user_model().objects.create_user(username='dashboardguest')
		Booking.objects.create(
			user=user,
			room=room,
			check_in=timezone.localdate(),
			check_out=timezone.localdate() + timedelta(days=2),
			guests=2,
			price_per_night='180.00',
			total_amount='360.00',
			status=Booking.Status.CONFIRMED,
		)

		response = self.client.get(reverse('home'))

		self.assertContains(response, 'Hotel overview')
		self.assertContains(response, 'Available rooms')
		self.assertContains(response, 'Recent bookings')
		self.assertContains(response, 'dashboardguest')
		self.assertContains(response, 'Booked rooms')

	def test_dashboard_shows_exactly_six_room_cards_per_page(self):
		for room_number in range(101, 113):
			Room.objects.create(
				name=f'Room {room_number}',
				room_number=str(room_number),
				capacity=2,
				price_per_night='100.00',
			)

		first_page = self.client.get(reverse('home'))
		second_page = self.client.get(reverse('home'), {'page': 2})

		self.assertEqual(len(first_page.context['room_page'].object_list), 6)
		self.assertEqual(len(second_page.context['room_page'].object_list), 6)
		self.assertContains(first_page, 'Next')
		self.assertContains(second_page, 'Previous')

	def test_dashboard_counts_occupied_rooms_and_shows_booking_end_date(self):
		room = Room.objects.create(
			name='Occupied Suite',
			room_number='901',
			capacity=3,
			price_per_night='200.00',
		)
		available_room = Room.objects.create(
			name='Available Room',
			room_number='902',
			capacity=2,
			price_per_night='120.00',
		)
		user = get_user_model().objects.create_user(username='stayguest')
		check_out = timezone.localdate() + timedelta(days=3)
		Booking.objects.create(
			user=user,
			room=room,
			check_in=timezone.localdate() - timedelta(days=1),
			check_out=check_out,
			guests=2,
			price_per_night='200.00',
			total_amount='600.00',
			status=Booking.Status.CONFIRMED,
		)

		response = self.client.get(reverse('home'))

		self.assertEqual(response.context['available_room_count'], 1)
		self.assertEqual(response.context['booked_room_count'], 1)
		self.assertContains(response, 'Occupied Suite')
		self.assertContains(response, 'Available Room')
		self.assertContains(response, 'Booking ends')
		self.assertContains(response, check_out.strftime('%b').strip())

User = get_user_model()


class GuestManagementTests(TestCase):
	def setUp(self):
		self.list_url = reverse('accounts:guest-list')

	def test_guest_create_form_creates_guest(self):
		response = self.client.post(reverse('accounts:guest-create'), {
			'full_name': 'Aarav Sharma',
			'phone': '+91 98765 43210',
			'email': 'aarav@example.com',
			'id_proof': 'AADHAAR-1234',
			'address': 'Pune',
		})

		guest = Guest.objects.get(phone='+91 98765 43210')
		self.assertRedirects(response, reverse('accounts:guest-detail', args=[guest.pk]))

	def test_guest_search_filters_by_name_or_phone(self):
		Guest.objects.create(full_name='Aarav Sharma', phone='9876543210')
		Guest.objects.create(full_name='Maya Patel', phone='9000000000')

		response = self.client.get(self.list_url, {'q': 'Maya'})

		self.assertContains(response, 'Maya Patel')
		self.assertNotContains(response, 'Aarav Sharma')

	def test_duplicate_phone_is_rejected(self):
		Guest.objects.create(full_name='Existing Guest', phone='9876543210')

		response = self.client.post(reverse('accounts:guest-create'), {
			'full_name': 'Duplicate Guest',
			'phone': '9876543210',
		})

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'Guest with this Phone already exists.')

	def test_guest_edit_updates_record(self):
		guest = Guest.objects.create(full_name='Old Name', phone='9876543210')

		response = self.client.post(reverse('accounts:guest-edit', args=[guest.pk]), {
			'full_name': 'New Name',
			'phone': '9876543210',
			'email': 'new@example.com',
			'id_proof': '',
			'address': '',
		})

		guest.refresh_from_db()
		self.assertRedirects(response, reverse('accounts:guest-detail', args=[guest.pk]))
		self.assertEqual(guest.full_name, 'New Name')

	def test_guest_delete_requires_post_and_removes_record(self):
		guest = Guest.objects.create(full_name='Delete Me', phone='9876543210')

		get_response = self.client.get(reverse('accounts:guest-delete', args=[guest.pk]))
		self.assertEqual(get_response.status_code, 405)
		post_response = self.client.post(reverse('accounts:guest-delete', args=[guest.pk]))

		self.assertRedirects(post_response, self.list_url)
		self.assertFalse(Guest.objects.filter(pk=guest.pk).exists())


class CustomerAuthenticationTests(TestCase):
	password = 'RoomPass!2026Secure'

	def setUp(self):
		self.register_url = reverse('accounts:register')
		self.login_url = reverse('accounts:login')
		self.logout_url = reverse('accounts:logout')

	def registration_data(self, **overrides):
		data = {
			'username': 'newcustomer',
			'email': 'newcustomer@example.com',
			'password1': self.password,
			'password2': self.password,
		}
		data.update(overrides)
		return data

	def test_successful_registration_creates_hashed_password_and_logs_in(self):
		response = self.client.post(self.register_url, self.registration_data())

		self.assertRedirects(response, reverse('home'))
		user = User.objects.get(username='newcustomer')
		self.assertEqual(user.email, 'newcustomer@example.com')
		self.assertTrue(user.check_password(self.password))
		self.assertNotEqual(user.password, self.password)
		self.assertIn('_auth_user_id', self.client.session)

	def test_duplicate_username_is_rejected(self):
		User.objects.create_user(username='newcustomer', password=self.password)

		response = self.client.post(self.register_url, self.registration_data())

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'A user with that username already exists.')
		self.assertEqual(User.objects.filter(username='newcustomer').count(), 1)

	def test_duplicate_email_is_rejected_case_insensitively(self):
		User.objects.create_user(
			username='existing',
			email='newcustomer@example.com',
			password=self.password,
		)

		response = self.client.post(
			self.register_url,
			self.registration_data(email='NEWCUSTOMER@example.com'),
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'An account with this email address already exists.')
		self.assertEqual(User.objects.count(), 1)

	def test_database_rejects_case_insensitive_duplicate_email(self):
		User.objects.create_user(
			username='existing',
			email='guest@example.com',
			password=self.password,
		)

		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				User.objects.create_user(
					username='duplicate-email',
					email='GUEST@example.com',
					password=self.password,
				)

	def test_password_mismatch_is_rejected(self):
		response = self.client.post(
			self.register_url,
			self.registration_data(password2='DifferentPass!2026'),
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "The two password fields didn’t match.")
		self.assertFalse(User.objects.filter(username='newcustomer').exists())

	def test_password_validators_reject_weak_password(self):
		response = self.client.post(
			self.register_url,
			self.registration_data(password1='123', password2='123'),
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'This password is too short.')
		self.assertFalse(User.objects.filter(username='newcustomer').exists())

	def test_successful_login(self):
		User.objects.create_user(username='customer', password=self.password)

		response = self.client.post(
			self.login_url,
			{'username': 'customer', 'password': self.password},
		)

		self.assertRedirects(response, reverse('home'))
		self.assertIn('_auth_user_id', self.client.session)

	def test_login_redirects_to_safe_next_url(self):
		User.objects.create_user(username='customer', password=self.password)

		response = self.client.post(
			f'{self.login_url}?next=/admin/',
			{'username': 'customer', 'password': self.password},
		)

		self.assertRedirects(response, '/admin/', fetch_redirect_response=False)

	def test_login_rejects_external_next_url(self):
		User.objects.create_user(username='customer', password=self.password)

		response = self.client.post(
			f'{self.login_url}?next=https://example.com/',
			{'username': 'customer', 'password': self.password},
		)

		self.assertRedirects(response, reverse('home'))

	def test_incorrect_password_is_rejected(self):
		User.objects.create_user(username='customer', password=self.password)

		response = self.client.post(
			self.login_url,
			{'username': 'customer', 'password': 'wrong-password'},
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'The username or password is incorrect.')
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_logout_requires_authenticated_post_and_clears_session(self):
		User.objects.create_user(username='customer', password=self.password)
		self.client.login(username='customer', password=self.password)

		response = self.client.post(self.logout_url)

		self.assertRedirects(response, reverse('home'))
		self.assertNotIn('_auth_user_id', self.client.session)

	def test_logout_rejects_get(self):
		User.objects.create_user(username='customer', password=self.password)
		self.client.login(username='customer', password=self.password)

		response = self.client.get(self.logout_url)

		self.assertEqual(response.status_code, 405)

	def test_logout_requires_authentication(self):
		response = self.client.post(self.logout_url)

		self.assertRedirects(
			response,
			f'{self.login_url}?next={self.logout_url}',
		)

	def test_authenticated_users_are_redirected_from_auth_pages(self):
		User.objects.create_user(username='customer', password=self.password)
		self.client.login(username='customer', password=self.password)

		self.assertRedirects(self.client.get(self.register_url), reverse('home'))
		self.assertRedirects(self.client.get(self.login_url), reverse('home'))
