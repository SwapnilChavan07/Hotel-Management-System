from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.db.models import Q

from .availability import available_rooms
from .forms import RoomAvailabilitySearchForm
from .models import Room


def room_list(request):
	search_form = RoomAvailabilitySearchForm(request.GET)
	rooms = Room.objects.filter(is_active=True)
	searched = any(
		request.GET.get(field)
		for field in ('check_in', 'check_out', 'search', 'capacity', 'max_price')
	)
	search_has_errors = False

	if searched or request.GET:
		if search_form.is_valid():
			check_in = search_form.cleaned_data['check_in']
			check_out = search_form.cleaned_data['check_out']
			if check_in and check_out:
				rooms = available_rooms(check_in, check_out)

			search_text = search_form.cleaned_data['search'].strip()
			capacity = search_form.cleaned_data['capacity']
			max_price = search_form.cleaned_data['max_price']

			if search_text:
				rooms = rooms.filter(
					Q(name__icontains=search_text)
					| Q(room_number__icontains=search_text)
				)
			if capacity:
				rooms = rooms.filter(capacity__gte=capacity)
			if max_price is not None:
				rooms = rooms.filter(price_per_night__lte=max_price)
		else:
			search_has_errors = True

	page_obj = Paginator(rooms, 6).get_page(request.GET.get('page'))
	query_params = request.GET.copy()
	query_params.pop('page', None)
	return render(request, 'rooms/list.html', {
		'page_obj': page_obj,
		'search_form': search_form,
		'searched': searched,
		'search_has_errors': search_has_errors,
		'query_string': query_params.urlencode(),
	})


def room_detail(request, room_id):
	room = get_object_or_404(Room, pk=room_id, is_active=True)
	return render(request, 'rooms/detail.html', {'room': room})
