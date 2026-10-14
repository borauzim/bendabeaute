from django.urls import path
from . import views
app_name = 'utilisateurs'
urlpatterns = [
    path('configuration/', views.ConfigurationView.as_view()),
    path('otp/demander/', views.DemanderOTPView.as_view()),
    path('otp/verifier/', views.VerifierOTPView.as_view()),
    path('google/', views.GoogleView.as_view()),
    path('moi/', views.MoiView.as_view()),
    path('role/', views.RoleView.as_view()),
    path('profil/', views.ProfilProprietaireView.as_view()),
    path('profil/coiffeur/', views.ProfilCoiffeurView.as_view()),
    path('profil/photo/', views.PhotoProfilView.as_view()),
    path('deconnexion/', views.DeconnexionView.as_view()),
]
