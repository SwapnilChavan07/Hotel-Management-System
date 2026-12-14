from django import forms
from django.utils import timezone


class RoomAvailabilitySearchForm(forms.Form):
	check_in = forms.DateField(
		required=False,
		widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
	)
	check_out = forms.DateField(
		required=False,
		widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
	)
	search = forms.CharField(
		required=False,
		widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Name or room number'}),
	)
	capacity = forms.IntegerField(
		required=False,
		min_value=1,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'placeholder': 'Any'}),
	)
	max_price = forms.DecimalField(
		required=False,
		min_value=0,
		decimal_places=2,
		widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01', 'placeholder': 'No limit'}),
	)

	def clean(self):
		cleaned_data = super().clean()
		check_in = cleaned_data.get('check_in')
		check_out = cleaned_data.get('check_out')

		if bool(check_in) != bool(check_out):
			raise forms.ValidationError('Enter both check-in and check-out dates.')

		if check_in and check_in < timezone.localdate():
			self.add_error('check_in', 'Check-in cannot be in the past.')

		if check_in and check_out and check_out <= check_in:
			self.add_error('check_out', 'Check-out must be later than check-in.')

		return cleaned_data