from django.urls import path
from . import views
from . import gestion
from . import coiffeurs
app_name = 'salons'
urlpatterns = [
    path('coiffeur/espace/', coiffeurs.CoiffeurEspaceView.as_view()),
    path('coiffeur/catalogue/', coiffeurs.CoiffeurCatalogueView.as_view()),
    path('coiffeur/activite/', coiffeurs.CoiffeurActiviteView.as_view()),
    path('proprietaire/', gestion.GestionSalonView.as_view()),
    path('proprietaire/salons/', gestion.SalonsProprietaireView.as_view()),
    path('proprietaire/selection/', gestion.SelectionSalonView.as_view()),
    path('proprietaire/creer/', gestion.CreerSalonView.as_view()),
    path('proprietaire/logo/', gestion.GestionLogoView.as_view()),
    path('proprietaire/catalogue/', gestion.GestionCatalogueView.as_view()),
    path('proprietaire/equipe/<int:membre_id>/', gestion.RetirerMembreView.as_view()),
    path('proprietaire/equipe/<int:membre_id>/activite/', coiffeurs.ActiviteMembreProprietaireView.as_view()),
    path('configuration/', views.ConfigurationSalonView.as_view()),
    path('configuration/logo/', views.LogoConfigurationView.as_view()),
    path('configuration/qr/', views.QrSalonView.as_view()),
    path('configuration/code/renouveler/', views.RenouvelerCodeView.as_view()),
    path('adhesion/', views.AdhesionCoiffeurView.as_view()),
    path('equipe/', views.EquipeSalonView.as_view()),
    path('equipe/demandes/<uuid:demande_id>/', views.DecisionAdhesionView.as_view()),
    path('<slug:slug>/logo/', views.LogoPublicView.as_view()),
    path('<slug:slug>/', views.SalonPublicView.as_view()),
]
