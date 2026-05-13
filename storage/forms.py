from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')


class FolderForm(forms.Form):
    name = forms.CharField(max_length=255)


class RenameForm(forms.Form):
    name = forms.CharField(max_length=255)
