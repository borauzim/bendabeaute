from django.urls import path
from .views import espace

urlpatterns = [path('', espace, name='espace-administrateur')]
