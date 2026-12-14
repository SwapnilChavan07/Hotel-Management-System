from django.core.management.base import BaseCommand

from rooms.models import Room


class Command(BaseCommand):
	help = 'Create numbered hotel rooms.'

	def add_arguments(self, parser):
		parser.add_argument('--start', type=int, default=101)
		parser.add_argument('--count', type=int, default=10)
		parser.add_argument('--capacity', type=int, default=2)
		parser.add_argument('--price', type=float, default=100.00)

	def handle(self, *args, **options):
		start = options['start']
		count = options['count']
		capacity = options['capacity']
		price = options['price']

		if count < 1:
			self.stderr.write(self.style.ERROR('--count must be at least 1'))
			return
		if capacity < 1:
			self.stderr.write(self.style.ERROR('--capacity must be at least 1'))
			return
		if price < 0:
			self.stderr.write(self.style.ERROR('--price cannot be negative'))
			return

		created = 0
		skipped = 0

		for room_number in range(start, start + count):
			room_number_text = str(room_number)
			_, was_created = Room.objects.get_or_create(
				room_number=room_number_text,
				defaults={
					'name': f'Room {room_number_text}',
					'capacity': capacity,
					'price_per_night': price,
					'is_active': True,
				},
			)
			if was_created:
				created += 1
			else:
				skipped += 1

		self.stdout.write(
			self.style.SUCCESS(
				f'Created {created} room(s); skipped {skipped} existing room(s).'
			)
		)
