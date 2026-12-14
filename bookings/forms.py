from django import forms
from django.utils import timezone


class BookingCreationForm(forms.Form):
	check_in = forms.DateField(
		widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
	)
	check_out = forms.DateField(
		widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
	)
	guests = forms.IntegerField(
		min_value=1,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
		error_messages={'min_value': 'Guest count must be at least 1.'},
	)

	def __init__(self, *args, room, **kwargs):
		super().__init__(*args, **kwargs)
		self.room = room
		self.fields['check_in'].widget.attrs['min'] = timezone.localdate().isoformat()

	def clean(self):
		cleaned_data = super().clean()
		check_in = cleaned_data.get('check_in')
		check_out = cleaned_data.get('check_out')
		guests = cleaned_data.get('guests')

		if check_in and check_in < timezone.localdate():
			self.add_error('check_in', 'Check-in cannot be in the past.')

		if check_in and check_out and check_out <= check_in:
			self.add_error('check_out', 'Check-out must be later than check-in.')

		if guests is not None and guests > self.room.capacity:
			self.add_error('guests', f'This room accommodates at most {self.room.capacity} guests.')

		return cleaned_data