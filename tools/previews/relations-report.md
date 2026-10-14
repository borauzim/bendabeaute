# Vérification des relations SalonPro

Audit effectué le 5 octobre 2026 sur la configuration SQLite locale.

## Résultat

La suite complète compte 220 tests : 218 réussis et 2 tests de concurrence PostgreSQL ignorés sous SQLite. Quinze nouveaux tests d'intégration utilisent plusieurs sessions indépendantes et une base de test isolée. Aucun compte, paiement, abonnement ou réglage du salon réel n'a été modifié.

Le journal final est disponible dans [relations-full-final.log](relations-full-final.log). Les refus HTTP 400, 403, 404 et 409 présents dans ce journal sont attendus dans les scénarios de protection et de conflit.

## Parcours vérifiés

| Relation | Vérification |
| --- | --- |
| Authentification → propriétaire | OTP, choix du rôle, identité et photo, configuration, publication et téléchargement du QR PDF. |
| Propriétaire → coiffeur | Code du salon, demande d'adhésion, confirmation obligatoire avant tout accès aux commandes. |
| Client → salon | Consultation sans compte depuis la page du QR, commande pour soi et un proche, noms et quantités transmis. |
| Propriétaire → commande | Réception, attribution, réattribution, conflits de révision et changement de statut. |
| Coiffeur → client | Traitement de la commande attribuée ; suivi client et liste propriétaire affichent les mêmes statuts. |
| Commande → caisse | Terminer une commande ne crée pas de recette fictive ; une vente effectivement enregistrée apparaît dans l'activité du coiffeur. |
| Caisse → historique | Annulation retirée des totaux, conversions historiques préservées après changement du taux et des prix. |
| Équipe → accès | Retrait immédiat des accès ; commandes ouvertes libérées ; commandes terminées et ventes conservées. |
| Changement de salon | Le coiffeur ne retrouve ni commandes ni encaissements de son ancien salon. |
| Réception ON/OFF | OFF bloque les nouvelles commandes, tout en autorisant le traitement des commandes existantes et la confirmation d'une retransmission identique. |
| Abonnement | Expiration bloque les nouvelles opérations ; lecture et suivi restent accessibles ; renouvellement rétablit l'activité. |
| Isolation | Autres salons, autres rôles, sessions clientes étrangères et relations falsifiées refusés. |

## Problèmes corrigés

1. **Retrait d'un coiffeur :** ses commandes en attente ou en cours restaient attribuées à un membre sans accès. Elles sont désormais désattribuées dans la même transaction, avec incrément de révision pour empêcher une action devenue périmée. L'historique terminé reste intact.
2. **Retransmission financière :** après le retrait d'un coiffeur ou l'archivage d'une coiffure, une tentative identique échouait. La clé d'opération retrouve désormais l'écriture originale avant la validation des relations historiques. Modifier le montant ou les relations reste refusé ; une nouvelle opération utilisant une relation indisponible reste refusée.
3. **Expiration pendant une requête :** l'autorisation pouvait avoir été obtenue avant l'expiration. L'abonnement est revérifié après verrouillage du salon pour le statut propriétaire, les écritures financières et les tarifs.
4. **Actualisation propriétaire :** un changement d'équipe déclenche immédiatement le rechargement des commandes, sans attendre le rafraîchissement périodique.

Ces corrections sont couvertes par des tests permanents dans [test_relations.py](../../backend/commandes/test_relations.py).

## Interface et contrôles complémentaires

Les scripts des interfaces sont exécutés sur un DOM simulé avec des données fictives : 58 vérifications propriétaire, 22 coiffeur, 30 client (dont brouillon familial restauré et réception fermée), et 7 authentification coiffeur, soit 117 vérifications réussies. Les vérifications Django, la cohérence des migrations et le contrôle statique des fichiers passent.

## Limites

- Le DOM simulé vérifie les interactions JavaScript, pas le rendu CSS ni le scan physique du QR sur un téléphone. Une vérification visuelle sur de vrais téléphones reste nécessaire.
- Les deux tests spécifiques aux verrous PostgreSQL ne sont pas exécutés avec SQLite.
- Google, SMTP et les transferts Mobile Money ne sont pas appelés réellement. Le parcours OTP utilise la messagerie de test ; les tests de paiement utilisent des fixtures. La reconnaissance d'une capture réelle n'est pas certifiée par cet audit.

## Reproduire

Depuis la racine du projet :

```powershell
.venv\Scripts\python.exe backend\manage.py test commandes.test_relations --noinput
.venv\Scripts\python.exe backend\manage.py test --noinput
.venv\Scripts\python.exe backend\manage.py check
.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
.venv\Scripts\python.exe tools\check_static.py
```
