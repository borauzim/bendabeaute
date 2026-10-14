# BENDA BEAUTÉ

## Espace propriétaire : gestion quotidienne

L’espace coiffeur est maintenant disponible ; son parcours et ses API sont décrits dans la section « Espace coiffeur » ci-dessous. Le propriétaire peut attribuer une commande reçue à un membre actif de son équipe dans la rubrique Commandes, puis suivre ses changements de statut. La rubrique Équipe affiche le numéro WhatsApp du coiffeur et un lien de contact.

L’espace `/proprietaire/` comporte neuf rubriques : vue d’ensemble, coiffures et tarifs, commandes clients, abonnement, finances, équipe, salon et QR, paramètres et compte personnel. Sur téléphone, les commandes sont accessibles depuis l’accueil ou « Plus », qui contient aussi l’abonnement, le salon et les paramètres.

- **Coiffures et tarifs** : la configuration initiale sélectionne uniquement les coiffures. Le propriétaire renseigne ensuite les prix dans son catalogue, avec recherche automatique, filtres, enregistrement groupé et suivi des modifications non enregistrées. Chaque prix garde sa propre devise. Un prix vide affiche « Tarif à venir » ; zéro correspond à une prestation gratuite. Les anciens prix conservent la devise du salon lors de la migration.
- **Taux et devises** : le propriétaire définit combien de CDF correspondent à 1 USD. Aucun taux réel n’est inventé ni récupéré automatiquement. La bascule CDF/USD mémorise le choix d’affichage pour ce salon ; elle convertit les champs des tarifs au taux actuel et choisit la devise des nouveaux prix saisis. Les tarifs enregistrés restent inchangés tant qu’ils ne sont pas modifiés. Les écritures financières conservent leur taux historique et leurs montants CDF/USD calculés avec `Decimal` et un arrondi au centième.
- **Dépenses** : alcool/désinfectant, coton, peignes, tondeuse, lames à raser, produits capillaires, matériel, loyer, eau, électricité, transport et autres charges. Des catégories propres au salon peuvent être ajoutées et archivées. Les catégories de base restent communes et ne sont pas modifiables par un propriétaire.
- **Ventes** : saisie manuelle des encaissements, prestation et coiffeur facultatifs, quantité, devise, date, mode de paiement et note. Le prix du catalogue peut préremplir le montant total. Un taux enregistré est requis avant la première vente ou dépense.
- **Journal et rapports** : filtres par date, type, catégorie et texte, pagination, corrections avec contrôle de version, annulation motivée conservée dans l’historique, export CSV. Le tableau de bord présente ventes, dépenses, solde de la période, catégories, activité journalière et ventes par coiffeur. Le solde correspond aux écritures enregistrées, pas à une connexion bancaire.
- **Salon et équipe** : modification des coordonnées, présentation, horaires et logo ; demandes d’adhésion et retrait d’un membre, sans effacer ses ventes passées. Le code d’équipe peut être copié ou partagé via WhatsApp. Les affiches QR PDF incluent les noms et logos de Benda Beauté et du salon et sont téléchargeables en A5, A4, A3, A2 ou A1.
- **Compte** : modification du profil et de la photo du propriétaire, avec les validations existantes.
- **Commandes clients** : le bouton de réception active ou suspend les commandes depuis le QR/lien public. Un taux de change configuré est requis. Les clients sans compte ajoutent les prestations tarifées à leur panier, indiquent nom, téléphone et note, puis transmettent la demande. Le propriétaire retrouve les commandes automatiquement, avec actualisation toutes les 30 secondes lorsque l’onglet est visible, filtres, pagination et statuts reçue/en cours/terminée/refusée/annulée. Le serveur vérifie le catalogue, recalcule les montants et conserve les tarifs et le taux du moment. Le jeton CSRF est obligatoire même sans compte ; un quota persistant par adresse IP limite les envois et la clé d’opération évite les doublons. Une commande terminée ne crée pas un encaissement : la vente se saisit après réception du paiement.
- **Abonnement** : sept jours gratuits à compter de la finalisation du salon, puis **10 000 CDF par mois** ou **100 000 CDF pour un an (12 mois)**. Le bandeau affiche le statut et l’échéance ; l’offre apparaît aussi avant la finalisation. Après expiration, les nouvelles écritures financières, les modifications du catalogue et le traitement/réception des commandes sont bloqués côté serveur ; les données, réglages et demandes de renouvellement restent accessibles. Les salons déjà créés obtiennent sept jours à partir de la migration, sans perdre leurs données. Modifier le catalogue ne redémarre pas l’essai.

Le propriétaire choisit son offre et son opérateur (Airtel Money, Orange Money ou M-Pesa), effectue le transfert au bénéficiaire **MAPENDO FRANCIS / FRANCIS MAPENDO**, puis dépose sa capture. La lecture OCR recherche la référence, le bénéficiaire et le montant. Un reçu conforme active automatiquement un ou douze mois. Les images sans transfert reconnu sont refusées avec une demande de capture conforme. Lorsque l’OCR est indisponible, le dépôt est bloqué sans sauvegarder l’image. Les versements conformes de moins de 10 000 FC sont conservés comme crédit du salon : le formulaire indique le reste à compléter, puis le cumul suffisant active automatiquement l’abonnement une seule fois. Les captures sont privées et les doublons sont bloqués. Les numéros fournis sont intégrés ; aucune configuration de coordonnées supplémentaire n’est requise. Le moteur OCR local reste indisponible sur ce PC (Tesseract absent, script Windows bloqué). Voir [les règles, le parcours administrateur et la configuration OCR](backend/abonnements/README.md).

Les API de gestion sont réservées au propriétaire actif du salon concerné. Les écritures exigent une session et le jeton CSRF. Une clé d’opération évite la création en double lors d’une retransmission, et chaque correction conserve sa version précédente. Les écritures annulées sont exclues des totaux.

| API | Usage |
| --- | --- |
| `GET/PATCH /api/salons/proprietaire/` | Identité, horaires, taux et membres du salon |
| `POST /api/salons/proprietaire/logo/` | Logo JPEG, PNG ou WebP, 5 Mo maximum |
| `GET/PATCH /api/salons/proprietaire/catalogue/` | Tarifs et devises des prestations sélectionnées |
| `DELETE /api/salons/proprietaire/equipe/{id}/` | Retrait d’un membre |
| `GET/POST /api/finances/categories/` | Liste et création de catégories |
| `PATCH /api/finances/categories/{id}/` | Modification ou archivage d’une catégorie personnelle |
| `GET/POST /api/finances/mouvements/` | Journal paginé et création d’une vente ou dépense |
| `PATCH/DELETE /api/finances/mouvements/{uuid}/` | Correction ou annulation avec numéro de révision |
| `GET /api/finances/rapport/` | Rapports de période, totaux CDF/USD et répartition |
| `GET /api/finances/export/` | Export CSV correspondant aux filtres du journal |
| `GET/PATCH /api/commandes/proprietaire/` | Commandes paginées, compteur et activation de la réception |
| `PATCH /api/commandes/proprietaire/{uuid}/` | Changement de statut avec contrôle de révision |
| `POST /api/commandes/salon/{slug}/` | Commande client publique avec CSRF et quota |
| `GET /api/abonnements/{uuid}/preuve/` | Capture privée du propriétaire ou de l’administration |
| `GET/POST /api/abonnements/` | Offres, opérateurs, échéance et dépôt multipart de capture |

Les migrations de gestion et les nouvelles migrations `salons.0004/0005`, `commandes.0001/0002` et `abonnements.0001/0002/0003/0004` sont appliquées dans la base locale. Sur une autre installation, exécuter `.\.venv\Scripts\python.exe backend\manage.py migrate` avant de démarrer. Le lanceur de tests inclut aussi `services`, `finances`, `commandes` et `abonnements`.

Les contrôles JavaScript supplémentaires utilisent des données fictives : `tools/owner_browser_check.py` génère une page de contrôle pour un navigateur ; `tools/owner_dom_check.js` exécute les interactions dans un DOM simulé lorsque le lancement d’un navigateur est indisponible. Ce dernier contrôle ne valide pas la mise en page visuelle.
`tools/client_order_check.py` génère également la fixture du panier client ; la passer en argument à `tools/owner_dom_check.js` pour vérifier la sélection par personne, les totaux, le double clic, la reprise réseau, le jeton CSRF et le suivi, sans compte ni donnée réelle. Les modes `--mode restored` et `--mode closed` génèrent les cas de reprise du panier et de réception désactivée.

Fondation d'un SaaS pour les salons de coiffure. Backend Python/Django/DRF, SQLite (SQL), frontend HTML/CSS/JavaScript vanilla et Fetch API. Interface française, mobile-first, identité orange. Aucun framework JavaScript ni mot de passe de connexion.

## État de cette livraison

- Environnement `.venv` créé avec Python 3.14.8.
- Backend, modèles, migrations initiales, parcours OTP/Google, interface et PWA préparés dans ce workspace.
- `.env` local créé avec une clé Django aléatoire, sans afficher le secret. SMTP et Google restent à renseigner pour les services externes ; aucun identifiant de base de données nécessaire.
- Les dépendances sont désormais installées dans `.venv` (Django 5.2.17, DRF 3.16.1). Le blocage réseau initial ne décrit plus l'état actuel de l'environnement. `pip check` ne signale aucun conflit.
- Syntaxe Python, références d'assets HTML, manifest et intégrité/dimensions des icônes contrôlables sans dépendances. Le script donne le résultat et le nombre de tests présents.
- `manage.py check` réussi ; `makemigrations --check --dry-run` ne détecte aucun changement ; toutes les migrations sont appliquées dans `backend/db.sqlite3`. La suite complète de 205 cas est passée : 203 réussis et 2 spécifiques à PostgreSQL ignorés. Les interactions sont contrôlées sur un DOM simulé : 7 vérifications d’authentification coiffeur, 22 de son espace, 57 de l’espace propriétaire et 30 du parcours client, y compris reprise du brouillon et réception désactivée. Le rendu CSS sur navigateur réel reste à vérifier. Le lanceur de tests cible les applications actives même depuis la racine du workspace.
- PostgreSQL/`psql` non détecté lors de l'inspection de l'environnement. Aucun serveur, compte, mot de passe SMTP ou identifiant Google n'a été inventé.

## Architecture

```text
SalonPro/
├── backend/
│   ├── manage.py
│   ├── config/              # Paramètres, routes, erreurs JSON, sécurité
│   ├── utilisateurs/        # Utilisateur personnalisé, OTP, Google, rôles
│   ├── salons/              # Salon, équipe, invitations internes
│   ├── services/
│   ├── commandes/
│   ├── paiements/
│   ├── finances/
│   ├── stocks/
│   ├── avis/
│   └── abonnements/
├── frontend/
│   ├── index.html           # Connexion unique et premier choix de rôle
│   ├── proprietaire/        # Page d'accueil protégée, sans dashboard métier
│   ├── coiffeur/            # Rattachement, activité, commandes, catalogue et profil
│   ├── client/              # Page publique de salon, sans compte
│   ├── assets/{css,js,images}/
│   ├── manifest.json
│   └── service-worker.js
├── tools/                   # Initialisation locale et vérifications statiques
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

Améliorations par rapport à l'arborescence proposée : ajout de `tools/`, d'une configuration de tests isolée et d'une couche métier d'invitations. Le frontend est servi par Django : une seule origine, donc pas de CORS nécessaire. Les chemins physiques `frontend/proprietaire/index.html` ne sont pas servis comme fichiers publics ; les routes Django vérifient la session et le rôle.

Un squelette préexistant `SalonPro/manage.py` et son sous-dossier de configuration, ainsi qu'une capture d'écran à la racine, sont conservés. **Le projet actif est `backend/manage.py`**, pas ce squelette historique. Aucun Git n'a été initialisé ni aucun fichier existant supprimé.

## Installation Windows / PowerShell

Depuis `C:\Users\UJISHA\Desktop\SalonPro` :

```powershell
# Uniquement si .venv n'existe pas ; chemin réel de Python détecté sur cette machine.
& 'C:\Users\UJISHA\AppData\Local\Programs\Python\Python314\python.exe' -m venv .venv

# Aucun besoin d'activer le venv ni de modifier la politique PowerShell.
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools\init_env.py
```

L'installation nécessite que ce terminal ait accès à PyPI. Avec un réseau hors ligne, fournir un dossier de wheels **compatible avec Python 3.14 et Windows** pour toutes les dépendances et utiliser `pip install --no-index --find-links <dossier> -r requirements.txt`. Les contraintes `requirements.txt` ciblent les branches compatibles ; après une installation réussie, produire un verrouillage des versions réellement installées avec `pip freeze` pour le déploiement.

Sur un autre système : `python -m venv .venv`, puis `.venv/bin/python` à la place de `.venv\Scripts\python.exe`.

## Base SQL : SQLite

Le projet utilise désormais SQLite, inclus dans Python. Aucun serveur ni compte de base de données à installer. La commande `manage.py migrate` crée le fichier **`backend/db.sqlite3`** ; ce fichier est ignoré par Git.

La configuration PostgreSQL et la dépendance `psycopg` ont été retirées. Les anciennes variables `DB_*` ne sont plus utilisées et ont été retirées du `.env` local sans modifier les autres paramètres. Aucune donnée existante n'a été transférée depuis PostgreSQL.

SQLite utilise le mode de transaction `IMMEDIATE` et un délai d'attente de 20 secondes pour sérialiser les écritures des OTP, quotas et invitations. Il convient aux essais locaux ; la charge concurrente d'un SaaS devra être évaluée avant une mise en production. Les anciens tests spécifiques à PostgreSQL sont conservés pour une éventuelle évolution et sont ignorés sous SQLite.

## Vérifier, migrer et lancer

Après installation des paquets et initialisation de `.env` :

```powershell
.\.venv\Scripts\python.exe backend\manage.py check
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend\manage.py migrate --plan
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py test --settings=config.test_settings
.\.venv\Scripts\python.exe backend\manage.py runserver
```

Ouvrir **http://127.0.0.1:8000/** pour le frontend. Ne pas ouvrir `frontend/index.html` avec `file://` : Fetch, sessions, CSRF et PWA nécessitent l'origine Django. En développement `runserver` sert `/assets/` via `django.contrib.staticfiles`.

Le backend console défini dans `.env.example` affiche l'email OTP dans le terminal **uniquement en développement**. Utiliser le code de cet email, y compris ses éventuels zéros initiaux. Le code n'est jamais renvoyé dans l'API.

### Tests

```powershell
# Contrôles sans dépendances, possibles immédiatement
.\.venv\Scripts\python.exe -m compileall -q backend tools
.\.venv\Scripts\python.exe tools\check_static.py

# Tests Django isolés : SQLite mémoire + emails en mémoire, sans modifier la base locale
.\.venv\Scripts\python.exe backend\manage.py check --settings=config.test_settings
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run --settings=config.test_settings
.\.venv\Scripts\python.exe backend\manage.py test --settings=config.test_settings

# Avec la configuration SQLite du projet (tests PostgreSQL ignorés)
.\.venv\Scripts\python.exe backend\manage.py test
```

Les tests couvrent : cycle OTP, zéros initiaux, expiration, utilisation unique, nombre d'essais, quotas email/IP, renouvellement, échec SMTP, compte inactif, CSRF anonyme, session/déconnexion, unicité email, absence de CLIENT, rôle définitif, validation des jetons Google (mockés, pas de Google réel), salons publics/inactifs, espaces protégés et invitations. Deux tests supplémentaires de concurrence PostgreSQL sont ignorés sous SQLite, qui ne reproduit pas les verrous `SELECT FOR UPDATE`. L'interface n'a pas été testée dans un navigateur ici ; prévoir une vérification mobile et du parcours Google réel après configuration.

## Authentification et API

Les réponses applicatives suivent :

```json
{"succes": true, "message": "Connexion réussie.", "donnees": {}}
```

```json
{"succes": false, "message": "Code invalide ou expiré.", "erreur": {"code": "otp_invalide"}}
```

| Méthode | Route | Données / Usage |
|---|---|---|
| GET | `/api/auth/configuration/` | Jeton CSRF, identifiant Google public, nonce lié à la session |
| POST | `/api/auth/otp/demander/` | `{"email":"vous@exemple.fr"}` → identifiant UUID du challenge |
| POST | `/api/auth/otp/verifier/` | `{"challenge_id":"UUID","code":"000007"}` → session |
| POST | `/api/auth/google/` | `{"credential":"jeton GIS"}` → session |
| GET | `/api/auth/moi/` | Profil minimal de l'utilisateur connecté |
| POST | `/api/auth/role/` | `{"role":"PROPRIETAIRE"}` ou `COIFFEUR` |
| POST | `/api/auth/deconnexion/` | `{}` → destruction de session |
| GET | `/api/salons/{slug}/` | Informations publiques d'un salon actif |
| GET | `/salon/{slug}` | Page publique sans compte ni authentification |

Les préfixes des futurs modules sont inclus, mais ne contiennent encore aucune fonctionnalité métier. DRF exige par défaut une session authentifiée ; seules la configuration, les entrées de connexion et la lecture publique sont anonymes. Toute nouvelle API de gestion de salon doit filtrer ses objets par propriétaire ou appartenance ; l'authentification seule ne suffit pas à autoriser l'accès aux données d'un autre salon.

`AUTH_USER_MODEL = utilisateurs.Utilisateur` est configuré avant les migrations. Email normalisé, UUID, nom/prénom/téléphone/photo, `is_active` (actif), création et `last_login` sont prévus. Les seuls rôles sont `PROPRIETAIRE` et `COIFFEUR` ; chaîne vide = choix initial pas encore effectué. Ni utilisateur Client, ni rôle CLIENT, ni endpoint de mot de passe, ni admin Django avec connexion par mot de passe. Le choix de rôle est verrouillé dans la transaction API et contrôlé lors des sauvegardes du modèle. L'API ne permet pas de le modifier ensuite.

OTP : six chiffres aléatoires via `secrets`, 900 secondes (15 minutes), cinq essais, usage unique, challenge UUID, HMAC-SHA256 lié à l'UUID et au secret Django. Le secret reste séparé de la base ; un simple vol de base ne permet pas de tester les 1 000 000 codes sans lui. Quotas en base dans des transactions SQLite IMMEDIATE : 60 secondes entre demandes par email, 5 demandes/email/heure et 20/IP/heure ; vérification limitée à 60/IP/heure. Les IP/email des quotas sont également pseudonymisés par HMAC. Les erreurs n'annulent pas le compteur d'essais. Nouvelle demande = ancien code invalidé. Les valeurs OTP sont encadrées dans les settings.

En déploiement derrière un proxy, `REMOTE_ADDR` doit refléter la bonne stratégie réseau : actuellement les en-têtes `X-Forwarded-For` non fiables sont ignorés. Faire configurer un proxy de confiance et ses limites, puis adapter la résolution d'IP si nécessaire ; sinon les utilisateurs peuvent partager un quota par IP de proxy. Un endpoint d'envoi OTP reste susceptible d'abus par plusieurs adresses/IP : ajouter des protections de passerelle/anti-bot avant une ouverture publique à grande échelle.

## Google Identity Services

1. Créer/configurer un projet Google Cloud et l'écran de consentement.
2. Créer un identifiant OAuth **Application Web**.
3. Déclarer les origines JavaScript réellement utilisées, notamment `http://127.0.0.1:8000` et/ou `http://localhost:8000` en local, puis votre origine HTTPS en production. Ajouter des utilisateurs de test si l'application est en mode test.
4. Copier l'identifiant public dans `GOOGLE_CLIENT_ID` du `.env`, puis redémarrer Django.

Le flux retenu est GIS popup/callback avec jeton d'identité vérifié par `google-auth`, pas un échange de code d'autorisation. **Aucun secret client Google ni URL de redirection OAuth backend n'est nécessaire à ce flux.** Le bouton officiel GIS reçoit l'identifiant via la configuration publique ; les secrets Django/SMTP/DB ne sortent jamais du serveur. Sans identifiant, le bouton affiche une indisponibilité explicite et l'email reste proposé.

Vérifications côté serveur : signature, audience, expiration par la bibliothèque officielle, émetteur, email vérifié et nonce lié à la session. Le `sub` Google est unique. Les adresses tierces non Gmail et sans domaine Workspace doivent utiliser l'OTP, car Google n'est pas autorité sur leur propriétaire actuel. Une identité déjà liée à une autre adresse ne crée pas de fusion automatique. Les appels de connexion Google sont limités à 30/IP/heure.

## SMTP

Pour envoyer les codes réellement, renseigner :

- `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`
- `EMAIL_USE_TLS=True` pour STARTTLS, généralement port 587
- `DEFAULT_FROM_EMAIL` : adresse d'expédition autorisée par votre fournisseur

Utiliser les paramètres exacts de votre fournisseur, avec vérification de l'expéditeur/domaine si requise. Le code actuel prépare STARTTLS ; pour un fournisseur imposant TLS implicite/465, adapter les settings à `EMAIL_USE_SSL=True` et désactiver STARTTLS. Le backend console est refusé en production (`DJANGO_DEBUG=False`). Ne pas transmettre les identifiants SMTP dans le frontend.

## Salon, équipe et clients

`Salon` contient propriétaire, nom/slug unique, logo, description, adresse, téléphone, horaires JSON, actif et création. Le propriétaire est validé côté modèle. Après son profil, le propriétaire configure son salon dans le parcours décrit ci-dessous.

Fondation retenue : un propriétaire peut posséder plusieurs salons ; un coiffeur appartient à un seul salon via `MembreSalon` et un indicateur d'activité. Les horaires sont un objet JSON à structurer et valider plus finement lorsque l'édition des horaires sera implémentée.

`salons/invitations.py` crée un token aléatoire de 256 bits, conserve uniquement son HMAC, le lie à l'email du coiffeur, expire en 48 heures et vérifie propriétaire, rôle, salon actif et usage unique. Aucun endpoint permettant de rejoindre par ID de salon n'est exposé. L'envoi des invitations et l'interface d'acceptation ne sont pas encore développés.

Les clients accèdent uniquement à `/salon/{slug}`. Aucun modèle de client n'est nécessaire pour cette fondation. Le futur module commandes devra prévoir un UUID et un token de suivi suffisamment aléatoire, stocké sous forme de hash, pour autoriser l'accès sans compte ; un identifiant de commande seul ne devra pas autoriser un paiement ou un suivi privé.

## PWA et exploitation

Manifest français, thème orange, mode standalone, icônes PNG 192/512 et maskable. Régénération : `python tools/generate_icons.py`. Le service worker utilise le réseau en priorité et un cache de secours limité à une liste fermée d'assets. Il ne met en cache ni API, ni navigation HTML, ni session, ni finance, ni média utilisateur. L'application n'offre pas de fonctionnement métier hors ligne. HTTPS est nécessaire pour la PWA hors localhost.

En production : `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS` explicite, `DJANGO_CSRF_TRUSTED_ORIGINS` avec vos origines HTTPS, clé unique, SMTP réel et sauvegardes sécurisées de la base SQLite. Cookies de session HttpOnly/SameSite Lax, cookies sécurisés, redirection HTTPS, HSTS, anti-framing et réponses API `no-store` sont prévus. Configurer votre reverse proxy sans faire confiance aux en-têtes utilisateurs ; si vous terminez TLS au proxy, définir `SECURE_PROXY_SSL_HEADER` uniquement lorsque le proxy supprime et réécrit correctement cet en-tête. Vérifier le périmètre HSTS des sous-domaines avant déploiement.

```powershell
.\.venv\Scripts\python.exe backend\manage.py check --deploy
.\.venv\Scripts\python.exe backend\manage.py collectstatic --noinput
.\.venv\Scripts\python.exe backend\manage.py nettoyer_auth
```

Planifier `nettoyer_auth` quotidiennement sur votre infrastructure pour limiter la conservation des OTP/quotas/invitations expirés. Servir `staticfiles/` avec votre serveur HTTP ; ne pas servir le dossier `frontend/` entier directement, ni exposer les médias personnels sans contrôle. `runserver` est réservé au développement. Le serveur de production, la supervision, les sauvegardes et le déploiement seront configurés dans une étape dédiée.

## Prochaine étape

Lancer Django et vérifier le parcours complet dans un navigateur. Vérifier également la géolocalisation sur HTTPS ou localhost, puis la lecture du QR depuis un téléphone.

Références officielles : [Django 5.2 et Python](https://docs.djangoproject.com/en/5.2/releases/5.2/), [checklist de déploiement Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/), [sessions et CSRF DRF](https://www.django-rest-framework.org/api-guide/authentication/), [vérification des jetons Google](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token).

## Espace client : une visite pour soi et ses proches

Le QR existant ouvre directement `/salon/{slug}`, sans connexion ni création de compte. Le client arrive sur les coiffures sélectionnées par ce salon : photographies disponibles, agrandissement du modèle dans une fenêtre de détail, recherche automatique, filtres par catégorie et par public (femmes, hommes, filles, garçons). La devise FC/USD actualise les prix et le récapitulatif au taux configuré par le salon. Sans taux, les prix gardent leur devise d’origine. Les coiffures sans prix restent visibles et ne sont pas commandables.

La sélection est organisée par personne : « Moi », puis les proches ajoutés par leur nom. Le client choisit les coiffures pour la personne active ; chaque modèle peut être choisi une fois par personne. Jusqu’à 10 personnes et 10 prestations différentes peuvent être regroupées dans une commande. Le panier présente les coiffures de chacun, permet la modification et le retrait d’un choix ou d’un proche, et affiche le total estimé. Un nom identique doit être précisé pour distinguer les personnes. Le brouillon est conservé dans `sessionStorage`, séparément pour chaque salon et onglet, et supprimé après succès. Une tentative de paiement en ligne n’est pas créée : le paiement se fait au salon.

Pour transmettre sa sélection, le client fournit son nom, un téléphone de contact et une note facultative. Le serveur valide les prestations de ce salon, les bénéficiaires, les quantités, la réception activée et l’abonnement, puis calcule et conserve les prix et conversions avec `Decimal`. Les noms des bénéficiaires sont ajoutés aux lignes de la commande, visibles par le propriétaire et le coiffeur attribué. Les anciens envois avec seulement des quantités restent compatibles. Les doubles clics sont bloqués et une nouvelle tentative après erreur réseau réutilise la même clé si le contenu est identique. Le CSRF et le quota IP restent obligatoires.

Le reçu indique la référence et les coiffures de chacun. Le suivi lit les statuts reçue, en cours, terminée, refusée ou annulée et s’actualise toutes les 20 secondes sur la rubrique Commande lorsque l’onglet est visible. Le serveur autorise uniquement les commandes enregistrées dans la session du navigateur ; connaître l’UUID d’une commande ne suffit pas. Les 20 dernières commandes sont mémorisées côté session, tandis que l’interface affiche la dernière commande de ce salon dans l’onglet. La perte de la session empêche ce suivi ; l’utilisateur peut contacter le salon avec sa référence. Une demande ne constitue pas une réservation d’horaire : le salon organise la visite avec le client.

Quand le propriétaire désactive la réception ou que l’abonnement expire, le catalogue et les informations de contact restent visibles ; l’envoi est bloqué côté serveur. Les anciennes commandes restent consultables dans la session tant que le salon est actif. Les nouvelles interfaces ne modifient pas les affiches QR existantes.

| API | Usage |
| --- | --- |
| `POST /api/commandes/salon/{slug}/` | Commande sans compte avec `cle_operation`, coordonnées et lignes ; `beneficiaires` est une liste facultative de noms, de longueur égale à `quantite` |
| `GET /api/commandes/client/{uuid}/` | Suivi limité aux commandes enregistrées dans la session du navigateur, sans exposer les coordonnées du client ou l’identité du coiffeur |

Les données des bénéficiaires sont conservées dans les lignes JSON existantes : aucune migration supplémentaire n’est nécessaire. L’interface est dans `frontend/client/index.html`, avec `client.css` et `client-orders.js`. Les tests backend vérifient les personnes, l’idempotence, les prix et l’isolation des sessions ; les fixtures de DOM simulé vérifient le choix en famille, la navigation, les devises, le reçu, le suivi, la reprise du brouillon et le catalogue fermé. Le contrôle simulé ne remplace pas une vérification visuelle dans un navigateur réel.

## Espace coiffeur

Après authentification par code email ou Google, le nouveau compte choisit définitivement « Je suis coiffeur ». Le formulaire demande photo, nom, post-nom, prénom, date de naissance et **un numéro WhatsApp principal**. La photo est obligatoire au premier enregistrement (JPEG, PNG ou WebP, 5 Mo et 12 millions de pixels maximum). Un numéro congolais `0812345678` devient `+243812345678` ; les autres numéros doivent avoir leur indicatif. Cette validation contrôle le format, sans vérifier l’existence du compte WhatsApp.

Le coiffeur arrive ensuite dans `/coiffeur/` et saisit le code privé `SP-XXXX-XXXX-XXXX` fourni par le propriétaire. Une demande ne donne aucun accès aux données du salon avant confirmation dans « Mon équipe ». L’écran indique l’attente, permet l’annulation d’une demande envoyée au mauvais salon et s’ouvre automatiquement après confirmation. Une demande refusée permet une nouvelle saisie. Un coiffeur ne peut appartenir qu’à un salon.

Une fois confirmé, il retrouve cinq rubriques adaptées au téléphone et à l’ordinateur : activité personnelle, coiffures du salon avec recherche et filtre, commandes attribuées, encaissements personnels par période et profil modifiable. La bascule FC/USD actualise les montants d’affichage ; les ventes et commandes gardent leurs conversions historiques. Les nouveaux prix du catalogue utilisent le taux courant du salon. Si aucun taux n’est disponible, le catalogue garde la devise d’origine au lieu d’inventer une conversion.

Le coiffeur peut commencer puis terminer ses commandes attribuées, avec contrôle de révision pour empêcher l’écrasement d’une modification concurrente. Le propriétaire reste responsable de l’attribution et de l’encaissement réel. Terminer une commande ne crée aucune écriture financière. Les encaissements affichés sont exclusivement les recettes non annulées enregistrées par le propriétaire à son nom dans son salon actuel ; ils ne constituent pas un salaire ou une commission. Les dépenses et les ventes des autres employés restent privées.

L’espace vérifie les changements toutes les 20 secondes lorsque l’onglet est visible. Le retrait de l’équipe bloque immédiatement les API du salon, conserve l’historique des commandes et ventes, puis ramène l’interface à la saisie du code lors de l’actualisation. Un abonnement expiré conserve la consultation et bloque le traitement des commandes côté serveur.

| API | Usage |
| --- | --- |
| `POST /api/auth/profil/coiffeur/` | Identités, numéro WhatsApp et photo ; multipart ou JSON sans nouvelle photo |
| `GET /api/salons/coiffeur/espace/` | Profil, salon confirmé et état de la demande |
| `POST/DELETE /api/salons/adhesion/` | Demander le rattachement par code ou annuler sa demande |
| `GET /api/salons/coiffeur/catalogue/` | Prestations actives et tarifs du salon actuel |
| `GET /api/salons/coiffeur/activite/?debut=AAAA-MM-JJ&fin=AAAA-MM-JJ&page=1` | Ventes personnelles, totaux et pagination, période de 366 jours maximum |
| `GET /api/commandes/coiffeur/?statut=EN_COURS&page=1` | Commandes personnelles ; `actives=true` limite aux commandes ouvertes |
| `PATCH /api/commandes/coiffeur/{uuid}/` | Commencer ou terminer avec `statut` et `revision` |
| `PATCH /api/commandes/proprietaire/{uuid}/affectation/` | Attribution par le propriétaire avec UUID `coiffeur` ou `null` et `revision` |

Les écritures exigent la session et le jeton CSRF. Les migrations `commandes.0002` et `salons.0005` ajoutent l’attribution des commandes et l’annulation des demandes. `salons/test_coiffeurs.py` couvre le parcours et l’isolation des données. `tools/coiffeur_browser_check.py` génère un aperçu avec données fictives dans `tools/previews/coiffeur-browser.html`, utilisable aussi avec `tools/owner_dom_check.js`. `tools/coiffeur_auth_check.py` génère `tools/previews/coiffeur-auth.html` pour le parcours code email → rôle → profil WhatsApp. Le contrôle de DOM simulé valide les interactions, sans valider le rendu CSS dans un navigateur réel.

## Profil du propriétaire

Après validation du code email ou de la connexion Google, le choix du rôle propriétaire ouvre le formulaire de profil avant le tableau de bord. Un propriétaire existant au profil incomplet retrouve cette étape à sa reconnexion.

Le formulaire enregistre la photo, le nom, le post-nom, le prénom, la date de naissance et de 1 à 10 numéros de téléphone. Tous ces renseignements sont obligatoires pour terminer le profil. La photo accepte JPEG, PNG et WebP jusqu’à 5 Mo. La date de naissance ne peut pas être future. Les numéros sont normalisés, vérifiés et ne peuvent pas être dupliqués ; le premier reste le numéro principal du champ historique `telephone`.

`POST /api/auth/profil/` accepte une requête multipart avec les champs `nom`, `post_nom`, `prenom`, `date_naissance` (AAAA-MM-JJ), `telephones` (liste JSON) et `photo` (fichier). L’API est réservée au propriétaire connecté et exige le jeton CSRF. `GET /api/auth/profil/photo/` sert uniquement la photo du compte connecté, sans cache ; les médias de profil ne sont pas publics et ne sont pas mis en cache par la PWA. Les réponses de session comportent `profil_requis` pour guider le parcours.

## Administration Django

Le projet actif est `backend/manage.py`. Le dossier `SalonPro/manage.py` correspond à un ancien squelette et à une autre base SQLite ; ne l’utilisez pas pour gérer les comptes de l’application.

Les comptes ordinaires utilisent les codes email ou Google. Les administrateurs ont `is_staff=True` et peuvent se connecter par email et mot de passe à `http://127.0.0.1:8000/admin/`. Un compte administrateur utilise cet espace pour se connecter ; OTP et Google ne remplacent pas son mot de passe.

Pour créer un nouvel administrateur avec saisie masquée du mot de passe :

```powershell
.\.venv\Scripts\python.exe backend\manage.py createsuperuser
```

Pour définir ou changer le mot de passe d’un administrateur déjà créé :

```powershell
.\.venv\Scripts\python.exe backend\manage.py changepassword mapendoborauzima@gmail.com
```

Un administrateur créé sans mot de passe a un mot de passe inutilisable jusqu’à cette étape. L’administration permet de consulter et gérer les utilisateurs ; la création de comptes administrateurs se fait par `createsuperuser`.

## Email de connexion

Les codes de connexion sont envoyés par `utilisateurs/emails.py` sous forme d’un email transactionnel avec une version texte et une version HTML. Les templates se trouvent dans `backend/utilisateurs/templates/utilisateurs/emails/`. Le logo PNG de l’application est intégré au message par Content-ID, sans URL distante. Le code reste du texte copiable ; il n’est pas inclus dans l’objet de l’email.

La validité affichée correspond à `OTP_TTL_SECONDS`. Le message rappelle l’usage unique, la priorité du dernier code reçu et la marche à suivre pour une demande non sollicitée. Un retour d’envoi nul du backend est considéré comme un échec et invalide le challenge, comme une exception SMTP.

Un aperçu local avec une adresse et un code fictifs est disponible dans `tools/previews/email-connexion.html`. Le rendu réel dépend de la messagerie du destinataire ; les tests vérifient la composition MIME, les alternatives HTML/texte et le logo intégré, sans envoi SMTP réel.

## Configuration guidée du salon

Après son profil, le propriétaire rejoint `/proprietaire/configuration/`. Le parcours sauvegarde cinq étapes : logo (JPEG, PNG ou WebP, 5 Mo maximum), nom, adresse saisie ou position GPS avec autorisation, sélection des coiffures et prix, puis confirmation. Une reprise de session retrouve l’étape enregistrée. Le salon reste privé jusqu’à la confirmation finale.

Le catalogue initial comporte 12 coiffures, administrables dans Django. Le propriétaire sélectionne ses prestations et indique uniquement leur prix dans la monnaie choisie (CDF, USD ou EUR). Le catalogue public affiche ces prestations et leurs prix. Aucun prix du catalogue général n’est imposé.

La dernière étape affiche un QR téléchargeable ouvrant le catalogue public et un code privé `SP-XXXX-XXXX-XXXX` pour les coiffeurs. Un coiffeur connecté saisit ce code dans son espace ; le propriétaire accepte ou refuse sa demande dans « Mon équipe ». Le rattachement au salon intervient uniquement après acceptation. Le propriétaire peut renouveler le code pour invalider le précédent. Le code privé n’est jamais inclus dans le QR ou le catalogue public.

`GET/POST /api/salons/configuration/` charge et sauvegarde le parcours. Les endpoints privés `/configuration/qr/`, `/configuration/code/renouveler/`, `/adhesion/`, `/equipe/` et `/equipe/demandes/{uuid}/` sont préfixés par `/api/salons/`. Les écritures exigent la session et le jeton CSRF.

Pour utiliser le QR depuis un autre appareil, renseigner `BENDABEAUTE_PUBLIC_URL` dans `backend/.env` avec l’origine accessible de l’application (par exemple https://bendabeaute.com). Sans cette variable, l’URL utilise l’adresse de la requête ; `localhost` désigne l’appareil qui lit le QR. La position GPS ne remplit pas automatiquement une adresse postale ; elle enregistre les coordonnées et permet de les consulter sur une carte.

Les QR sont générés localement avec [QR Code generator de Project Nayuki](https://github.com/nayuki/QR-Code-generator), sous licence MIT conservée dans `backend/salons/vendor/qrcodegen.py`. Aucun service externe ne reçoit les codes privés.

## Catalogue photographique des coiffures

Le manifeste `tools/catalogue/coiffures-400.json` décrit 400 modèles : 100 femmes adultes, 100 filles, 100 hommes adultes, 100 garçons. Chaque groupe décline 20 familles de coiffures en cinq variantes. `tools/build_hair_catalogue.py` permet de reproduire ce manifeste et ses prompts. Les 12 prestations générales historiques sont conservées.

Importer les fiches, de façon idempotente : `.\.venv\Scripts\python.exe backend\manage.py importer_catalogue`. Associer une photo générée : ajouter `--code CODE --source CHEMIN_IMAGE`. Les fichiers sont convertis en WebP (768 pixels maximum) dans `backend/media/catalogue/coiffures/` et servis par `/api/services/coiffures/{id}/photo/`. L’import des fiches seul ne crée pas de photos. Le champ `photo_generee` signale les visuels synthétiques.

La sélection du propriétaire affiche les photos disponibles, un filtre par public et une recherche par nom. Le catalogue public affiche les photos des prestations sélectionnées avec leurs prix ; les photos illustrent les modèles et ne représentent pas des réalisations réelles du salon. La génération utilise l’outil intégré image_gen, avec un appel par photo ; les prompts exacts sont conservés dans le manifeste.

L’état du catalogue se contrôle avec `.\.venv\Scripts\python.exe backend\manage.py verifier_catalogue`. Ajouter `--complet` exige les 400 photos et vérifie les fichiers WebP, leurs dimensions et l’absence de doublons exacts. Le journal `tools/catalogue/generation-journal.json` conserve les sources des lots importés.

Un propriétaire dont le salon est déjà créé retrouve les modèles dans « Mon salon → Choisir mes coiffures et leurs prix ». Cette édition actualise les prestations et les prix sans changer le lien du salon ni son code d’inscription.


### Audit des relations entre les trois espaces

Quinze tests d?int?gration suppl?mentaires v?rifient le parcours propri?taire ? coiffeur ? client, le retrait et le changement d??quipe, les retransmissions financi?res, l?isolation des salons et l?expiration des abonnements pendant les ?critures. Les corrections et les limites sont d?taill?es dans [le rapport de v?rification](tools/previews/relations-report.md).
