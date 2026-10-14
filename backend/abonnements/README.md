# Abonnements et captures de paiement

Les sept premiers jours sont gratuits à partir de la finalisation du salon. Les deux offres sont fixées côté serveur : **10 000 CDF pour un mois**, **100 000 CDF pour un an (12 mois)**. L’offre annuelle économise 20 000 CDF par rapport à douze mensualités.

Le propriétaire choisit l’offre et l’opérateur, copie le numéro, effectue le transfert puis dépose une capture PNG/JPEG/WebP (8 Mo et 12 millions de pixels maximum).

| Opérateur | Numéro de transfert |
| --- | --- |
| Airtel Money | 0980519886 |
| Orange Money | 0893569641 |
| M-Pesa | 0819863993 |

Le bénéficiaire attendu est **MAPENDO FRANCIS** ; **FRANCIS MAPENDO** est également accepté. Les frais de l’opérateur sont distincts du montant de l’abonnement. `SALONPRO_PAYMENT_INSTRUCTIONS` est un complément facultatif ; le formulaire et les numéros restent disponibles quand cette variable est vide.

## Lecture de la capture

Les tarifs USD sont **5 $ pour un mois** et **50 $ pour douze mois**. Les reçus en USD sont acceptés avec les mêmes contrôles que les reçus CDF. Un versement inférieur à 5 $ reste à compléter ; 2 $ + 3 $ active un mois. Les cumuls sont séparés par salon et par devise : aucun transfert USD n’est ajouté au solde CDF, et aucun taux de change du salon n’est utilisé pour ces tarifs fixes. La devise vient du montant principal lu dans le reçu, pas d’un montant ou d’une devise fournis par le navigateur. Le bouton global USD/CDF adapte les instructions et les prix présentés. La migration `abonnements.0004` ajoute les montants USD et la devise ; les anciens paiements restent en CDF.

La durée dépend du cumul des transferts conformes encore inutilisés : **10 000 ≤ cumul < 100 000 CDF** donne un mois ; **cumul ≥ 100 000 CDF** donne douze mois. L’offre sélectionnée sert à présenter les instructions, mais le cumul détermine l’offre activée. Les frais et soldes sont exclus. Le montant réellement lu est conservé dans l’analyse et dans `montant_recu_cdf` (décimal, quatre chiffres après la virgule), puis affiché même après activation ; le tarif de référence reste 10 000 ou 100 000 CDF.

Un reçu conforme avec un montant positif inférieur à 10 000 CDF est accepté en `A_COMPLETER`, sans prolonger l’abonnement. Le propriétaire voit son crédit et le complément à envoyer, puis peut ajouter le reçu du prochain transfert. Les crédits sont propres au salon, même lorsque ses transferts utilisent différents opérateurs. Chaque image et référence ne compte qu’une fois. Les captures refusées ou illisibles ne créent aucun crédit.

L’ajout est atomique avec verrouillage du salon et des transferts. Lorsque le cumul suffit, tous les crédits concernés sont consommés (`utilise_le`) et marqués confirmés, avec une trace du paiement qui a activé l’abonnement. Ils ne sont jamais repris pour un renouvellement ultérieur. Le cumul entier sert à cette activation, conformément à la règle des seuils : 4 000 + 6 000 CDF donne un mois, 9 000 + 91 000 CDF donne un an. Aucun crédit n’est inventé pour les anciens dépôts sans montant validé. Appliquer la migration `abonnements.0003`.

Le propriétaire voit immédiatement les raisons précises du refus : format non reconnu, mauvais bénéficiaire ou numéro, devises ambiguës, montant illisible ou ambigu, référence/date/heure absentes, SMS entrant, plusieurs transferts, transfert échoué ou capture trop peu lisible. Un montant insuffisant pour activer immédiatement demande un complément au lieu d’être refusé. Les refus historiques affichent également leurs raisons enregistrées dans l’analyse. Les captures refusées à l’envoi ne sont pas conservées.

L’OCR fonctionne localement, sans envoyer les captures à un service externe. Il recherche la référence du transfert, le nom dans un contexte destinataire, le montant CDF, la date et l’heure du transfert, l’opérateur, son numéro et un état de paiement réussi. Les dates numériques françaises, ISO et les mois français sont pris en charge ; les heures acceptent les secondes, « h » et AM/PM. La date et l’heure proviennent du reçu, sans inventer un fuseau ni utiliser l’horloge du téléphone. Une information manquante ou plusieurs valeurs différentes entraînent un rejet demandant une capture conforme. De 10 000 à moins de 100 000 CDF indique un mois ; à partir de 100 000 CDF indique douze mois. Les frais et soldes ne sont pas pris pour le montant transféré. Les résultats sont « conforme », « incomplet », « incohérent » ou « indisponible ».

Les informations détectées sont visibles au propriétaire et à l’administrateur. Une image sans SMS de transfert reconnu est refusée avec un avertissement demandant une capture conforme : les photos de personnes, d’animaux ou d’objets ne sont pas des reçus. Les captures incomplètes ou incohérentes sont également refusées (HTTP 422). Aucune image refusée n’est enregistrée, et le propriétaire peut corriger son choix puis réessayer.

Un reçu complet au format reconnu avec tous les contrôles positifs active automatiquement un ou douze mois une seule fois. Le contrôle porte sur la structure textuelle des SMS de référence, indépendamment des couleurs et du thème du téléphone. Il ne classe pas les objets photographiés et ne garantit pas la détection des falsifications. Une capture et l’OCR **ne prouvent pas l’arrivée des fonds** : aucune connexion aux API de paiement des opérateurs n’est configurée. L’analyse conserve `activation=AUTOMATIQUE_OCR` pour distinguer cette activation d’une vérification manuelle.

## Confirmation par l’administration

Dans `/admin/` → **Demande paiements** :

1. Ouvrir le paiement et sa capture privée.
2. Vérifier le transfert réellement reçu sur le compte de l’opérateur.
3. Renseigner `reference_verifiee`, `montant_verifie_cdf` et `beneficiaire_verifie`, puis enregistrer.
4. Sélectionner le paiement et utiliser **Confirmer les transferts vérifiés et activer l’offre choisie**.

Le serveur contrôle les seuils du montant envoyé, le bénéficiaire et l’unicité globale de la référence pour cet opérateur. La confirmation accorde un ou douze mois une seule fois. Le calendrier gère les fins de mois et années bissextiles ; un paiement anticipé prolonge la période encore active, un paiement après expiration commence à la confirmation. Les transferts non vérifiés peuvent être refusés.

Une même image est détectée par son empreinte de pixels. Les retransmissions identiques du même propriétaire sont idempotentes. Une seule capture peut être en attente par salon. Un quota persistant limite à dix envois par propriétaire et par heure. Les références détectées empêchent de présenter le même transfert depuis plusieurs salons.

## Stockage privé

Les captures sont enregistrées dans `backend/private_payments/`, ignoré par Git et **hors du répertoire média public**. Seule l’API authentifiée `GET /api/abonnements/{uuid}/preuve/` les sert au propriétaire concerné ou à un administrateur autorisé, sans cache. Sauvegarder ce répertoire avec la base et ne pas le publier via le serveur web.

`POST /api/abonnements/` attend un formulaire multipart avec `offre` (`MENSUEL`/`ANNUEL`), `operateur` (`AIRTEL`/`ORANGE`/`MPESA`) et `preuve`. Les prix, durées, champs OCR et états de confirmation transmis par le navigateur ne sont pas acceptés comme preuve de paiement.

## Configuration OCR

Les exemples de `referencecapture/` ont servi à adapter les références `TID`/`Ref` contenant des points et coupées sur plusieurs lignes, ainsi que la date M-Pesa précédée de « le ». Les tests utilisent des transcriptions de ces formats, pas une reconnaissance des images réelles. Le montant principal est séparé des frais et du solde ; un SMS entrant ou plusieurs transferts sur la même capture sont signalés comme incohérents. Les montants USD sont lus et traités dans leur propre devise, aux tarifs de 5 $ et 50 $, sans conversion CDF. Une référence pouvant ressembler à une date ne remplace pas une date explicitement inscrite dans le reçu, et l'horloge du téléphone est ignorée.

`SALONPRO_OCR_ENGINE=auto` choisit Tesseract s’il est disponible, sinon le moteur Windows sur Windows. Pour un serveur Linux, installer [Tesseract et les langues nécessaires](https://tesseract-ocr.github.io/tessdoc/Installation.html), puis configurer :

```dotenv
SALONPRO_OCR_ENGINE=tesseract
TESSERACT_CMD=tesseract
TESSERACT_LANG=fra+eng
```

`TESSERACT_CMD` peut aussi être le chemin complet de l’exécutable. Le moteur utilise la [sortie TSV de Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html) et son niveau de confiance. Le moteur Windows utilise [Windows.Media.Ocr](https://github.com/microsoft/Windows-universal-samples/blob/main/Samples/OCR/cs/OcrFileImage.xaml.cs). `SALONPRO_OCR_ENGINE=none` désactive la lecture : les nouveaux dépôts sont alors bloqués (HTTP 503), sans sauvegarde ni activation. Les anciens dépôts restent consultables par les personnes autorisées.

Sur le PC de développement actuel, la politique Windows refuse le script OCR et Tesseract est absent. La lecture renvoie « indisponible » : le site informe le propriétaire et bloque le dépôt sans prétendre que sa capture est incorrecte. Un moteur OCR opérationnel est nécessaire pour accepter les nouveaux reçus. Aucune politique Windows n’a été modifiée. Les tests valident les règles de paiement et l’extraction simulée, sans prouver la reconnaissance de captures réelles sur cette machine.
