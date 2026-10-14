"""Fondation métier interne. Aucune API d'adhésion arbitraire par ID."""
import secrets
from datetime import timedelta
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from utilisateurs.models import Utilisateur
from utilisateurs.security import digest
from .models import Salon, InvitationSalon, MembreSalon

def creer_invitation(*, proprietaire, salon, email):
    if not proprietaire.is_active or proprietaire.role != 'PROPRIETAIRE' or salon.proprietaire_id != proprietaire.pk:
        raise PermissionDenied('Vous ne pouvez pas inviter dans ce salon.')
    token = secrets.token_urlsafe(32)
    invitation = InvitationSalon(salon=salon, email=email.strip().lower(),
        token_hash=digest(token, 'invitation-salon'), expire_le=timezone.now() + timedelta(days=2))
    invitation.full_clean()
    invitation.save()
    return invitation, token  # À transmettre par email uniquement lors de la future intégration.

@transaction.atomic
def accepter_invitation(*, coiffeur, token):
    user = Utilisateur.objects.select_for_update().get(pk=coiffeur.pk)
    if not user.is_active or user.role != 'COIFFEUR':
        raise PermissionDenied('Cette invitation est réservée aux coiffeurs.')
    invitation = InvitationSalon.objects.select_for_update().filter(token_hash=digest(token, 'invitation-salon')).first()
    if not invitation or invitation.acceptee_le or invitation.expire_le <= timezone.now() or invitation.email != user.email:
        raise ValidationError('Invitation invalide ou expirée.')
    salon = Salon.objects.select_for_update().get(pk=invitation.salon_id)
    if not salon.actif or not salon.proprietaire.is_active:
        raise ValidationError('Ce salon est indisponible.')
    if MembreSalon.objects.filter(coiffeur=user).exists():
        raise ValidationError('Vous appartenez déjà à un salon.')
    member = MembreSalon.objects.create(salon=salon, coiffeur=user)
    invitation.acceptee_le = timezone.now()
    invitation.save(update_fields=['acceptee_le'])
    return member
