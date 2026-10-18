from django.conf import settings
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from salons.models import Salon
from abonnements.logic import subscription_data
from salons.serializers import CoiffureSerializer
from decimal import Decimal, ROUND_HALF_UP
from collections import Counter

@ensure_csrf_cookie
def accueil(request):
    return render(request, 'index.html')

def espace(request, role):
    if not request.user.is_authenticated or not request.user.role:
        return redirect('/')
    if request.user.role != role:
        return redirect('/proprietaire/' if request.user.role == 'PROPRIETAIRE' else '/coiffeur/')
    if not request.user.profil_complet:
        return redirect('/')
    salons = request.user.salons_possedes.filter(configuration_terminee=True, actif=True) if role == 'PROPRIETAIRE' else None
    selected_id = request.session.get('salon_actif_id') if role == 'PROPRIETAIRE' else None
    salon = (salons.filter(pk=selected_id).first() if selected_id else None) if salons is not None else None
    if salons is not None and salon is None:
        salon = salons.order_by('date_creation', 'pk').first()
    if role == 'PROPRIETAIRE' and not salon:
        return redirect('/proprietaire/configuration/')
    folder = 'proprietaire' if role == 'PROPRIETAIRE' else 'coiffeur'
    return render(request, f'{folder}/index.html', {'salon': salon, 'prestations': salon.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure') if salon else []})

@ensure_csrf_cookie
def salon_public(request, slug):
    salon = get_object_or_404(Salon, slug=slug, actif=True, configuration_terminee=True, proprietaire__is_active=True)
    prestations = list(salon.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure'))
    # Rank by the number of times clients requested each hairstyle, counting
    # quantities from every submitted order. Python aggregation also works on
    # the project's SQLite database, where JSON array aggregation is limited.
    commande_counts = Counter()
    for order_lines in salon.commandes.values_list('lignes', flat=True):
        for line in order_lines or []:
            try:
                commande_counts[int(line['prestation'])] += int(line.get('quantite', 1))
            except (KeyError, TypeError, ValueError):
                continue
    prestations.sort(key=lambda row: -commande_counts[row.pk])
    available = bool(salon.commandes_activees and salon.taux_usd_cdf and subscription_data(salon)['actif'])
    services = []
    for row in prestations:
        prices = {'CDF': None, 'USD': None}
        if row.prix is not None and row.devise_prix in prices:
            prices[row.devise_prix] = str(row.prix)
            if salon.taux_usd_cdf:
                other = 'USD' if row.devise_prix == 'CDF' else 'CDF'
                value = row.prix / salon.taux_usd_cdf if other == 'USD' else row.prix * salon.taux_usd_cdf
                prices[other] = str(value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
        services.append({**dict(CoiffureSerializer(row.coiffure).data), 'id': row.pk, 'prix': str(row.prix) if row.prix is not None else None,
                         'devise': row.devise_prix, 'prix_convertis': prices})
    return render(request, 'client/index.html', {'salon': salon,
        'commandes_disponibles': available,
        'commande_catalogue': {'slug': salon.slug, 'taux': str(salon.taux_usd_cdf) if salon.taux_usd_cdf else None,
             'disponible': available, 'services': services},
        'prestations': prestations})

def pwa_file(request, filename):
    mime = 'application/manifest+json' if filename.endswith('.json') else 'application/javascript'
    response = FileResponse((settings.ROOT_DIR / 'frontend' / filename).open('rb'), content_type=mime)
    response['Cache-Control'] = 'no-cache'
    return response

def erreur_csrf(request, reason=''):
    return JsonResponse({'succes': False, 'message': 'Session de sécurité expirée. Rechargez la page.', 'erreur': {'code': 'csrf'}}, status=403)

def erreur_404(request, exception):
    return JsonResponse({'succes': False, 'message': 'Ressource introuvable.', 'erreur': {'code': 'introuvable'}}, status=404)

def erreur_500(request):
    return JsonResponse({'succes': False, 'message': 'Service temporairement indisponible.', 'erreur': {'code': 'erreur_interne'}}, status=500)


@ensure_csrf_cookie
def configuration_salon(request):
    if not request.user.is_authenticated or request.user.role != 'PROPRIETAIRE' or not request.user.profil_complet:
        return redirect('/')
    return render(request, 'proprietaire/configuration.html')
