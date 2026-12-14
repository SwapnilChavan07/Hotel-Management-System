from django.urls import path

from .views import (
	CustomerLoginView,
	customer_logout,
	guest_create,
	guest_delete,
	guest_detail,
	guest_edit,
	guest_list,
	register,
)

app_name = 'accounts'

urlpatterns = [
    path('register/', register, name='register'),
    path('login/', CustomerLoginView.as_view(), name='login'),
    path('logout/', customer_logout, name='logout'),
    path('guests/', guest_list, name='guest-list'),
    path('guests/add/', guest_create, name='guest-create'),
    path('guests/<int:guest_id>/', guest_detail, name='guest-detail'),
    path('guests/<int:guest_id>/edit/', guest_edit, name='guest-edit'),
    path('guests/<int:guest_id>/delete/', guest_delete, name='guest-delete'),
]