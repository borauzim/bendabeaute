from django.urls import path
from . import views

app_name = 'administration'
urlpatterns = [
    path('tableau-de-bord/', views.TableauDeBordView.as_view()),
    path('salons/', views.ListeSalonsView.as_view()),
    path('paiements/', views.PaiementsAbonnementView.as_view()),
    path('salons/<uuid:salon_id>/abonnement/', views.AbonnementSalonView.as_view()),
    path('coiffeurs/', views.ListeCoiffeursView.as_view()),
    path('depenses/', views.DepensesView.as_view()),
    path('depenses/<uuid:depense_id>/', views.DepenseDetailView.as_view()),
    path('journal/', views.JournalActionsView.as_view()),
]
