from django.urls import path
from .views import PhotoCoiffureView

app_name = 'services'
urlpatterns = [path('coiffures/<int:pk>/photo/', PhotoCoiffureView.as_view())]
