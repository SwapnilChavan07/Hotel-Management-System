from django.urls import path

from . import views

app_name = 'bookings'

urlpatterns = [
	path('rooms/<int:room_id>/create/', views.booking_create, name='create'),
	path('confirmation/<uuid:booking_reference>/', views.booking_confirmation, name='confirmation'),
	path('mine/', views.booking_history, name='history'),
	path('<int:booking_id>/cancel/', views.booking_cancel, name='cancel'),
]