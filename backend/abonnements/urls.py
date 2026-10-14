from django.urls import path
from .views import AbonnementView, PreuveView
app_name = 'abonnements'
urlpatterns = [path('', AbonnementView.as_view(), name='abonnement'),
               path('<uuid:pk>/preuve/', PreuveView.as_view(), name='preuve')]
