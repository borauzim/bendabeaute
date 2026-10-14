from django.urls import path
from .coiffeurs import AffectationCommandeView, CommandesCoiffeurView, CommandeCoiffeurDetailView
from .views import CommandeClientView, CommandesOwnerView, CommandeDetailView, SuiviCommandeClientView
app_name = 'commandes'
urlpatterns = [path('proprietaire/', CommandesOwnerView.as_view()),
               path('client/<uuid:pk>/', SuiviCommandeClientView.as_view()),
               path('proprietaire/<uuid:pk>/affectation/', AffectationCommandeView.as_view()),
               path('proprietaire/<uuid:pk>/', CommandeDetailView.as_view()),
               path('coiffeur/', CommandesCoiffeurView.as_view()),
               path('coiffeur/<uuid:pk>/', CommandeCoiffeurDetailView.as_view()),
               path('salon/<slug:slug>/', CommandeClientView.as_view())]
