from django.urls import include, path
from django.contrib import admin
from . import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('administration/', include('administration.page_urls')),
    path('api/administration/', include('administration.urls')),
    path('', views.accueil),
    path('proprietaire/configuration/', views.configuration_salon),
    path('proprietaire/', views.espace, {'role': 'PROPRIETAIRE'}),
    path('coiffeur/', views.espace, {'role': 'COIFFEUR'}),
    path('salon/<slug:slug>', views.salon_public),
    path('manifest.json', views.pwa_file, {'filename': 'manifest.json'}),
    path('service-worker.js', views.pwa_file, {'filename': 'service-worker.js'}),
    path('api/auth/', include('utilisateurs.urls')),
    path('api/salons/', include('salons.urls')),
    path('api/services/', include('services.urls')),
    path('api/commandes/', include('commandes.urls')),
    path('api/paiements/', include('paiements.urls')),
    path('api/finances/', include('finances.urls')),
    path('api/stocks/', include('stocks.urls')),
    path('api/avis/', include('avis.urls')),
    path('api/abonnements/', include('abonnements.urls')),
]
handler404 = 'config.views.erreur_404'
handler500 = 'config.views.erreur_500'
