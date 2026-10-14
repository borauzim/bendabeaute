from django.urls import path
from . import views
app_name = 'finances'
urlpatterns = [
    path('categories/', views.CategoriesView.as_view()),
    path('categories/<int:pk>/', views.CategorieDetailView.as_view()),
    path('mouvements/', views.MouvementsView.as_view()),
    path('mouvements/<uuid:pk>/', views.MouvementDetailView.as_view()),
    path('rapport/', views.RapportView.as_view()),
    path('export/', views.ExportView.as_view()),
]
