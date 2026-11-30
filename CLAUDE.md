# Contexte du projet pour Claude

Application de gestion de l'état civil (actes de naissance et de mariage) en Python : Django 5.2 et DRF.
Projet de groupe n° 84 (ENSPD) : KOM (backend, API), NLEND (frontend, UX), SIDJE (base de données, administration, intégration).
Cheffe de groupe : NLEND Marthy. Cycle de vie itératif : phase initiale (16-22 nov.) puis 3 itérations (23-29 nov., 30 nov.-6 déc., 7-13 déc.).
Référence fonctionnelle : rapport « Rappel de la V2 et diagrammes UML » (BF1 à BF9, RG1 à RG12).
Échéance : dimanche 13 décembre 2026. La lecture de `README.md` est obligatoire : architecture, emplacement des règles RG et routes.

## Règles de travail

- **Langue** : tout en français (code métier, messages, commentaires, interface). Dates au format JJ/MM/AAAA, heure sur 24 h.
- **La logique métier vit dans `apps/*/services.py`**, jamais dans les vues ou l'API. Une nouvelle règle = une fonction de service + un test dans `tests/`.
- Lancer `python manage.py test tests` avant chaque commit. Tous les tests doivent passer.
- Aucune gestion de paiement (hors périmètre).
- Toute action d'un agent ou du super administrateur qui modifie des données appelle `journal.services.journaliser` (RG12).
- Toute action d'un agent vérifie sa permission avec `registre.services.exiger_permission` (RG11).
- Erreurs : `ErreurSaisie` pour une erreur affichée sous le champ, `RegleMetierErreur` pour une erreur affichée dans une modale (`apps/comptes/exceptions.py`).

## Décisions UX de l'équipe (à respecter dans toute nouvelle page)

- Pas de page d'erreur. Les erreurs bloquantes et les confirmations d'actions irréversibles s'affichent dans une **modale** (`EC.modale`, `EC.confirmer`), les succès dans un **toast** (`EC.toast`), et les erreurs de saisie **sous le champ** (`EC.afficherErreur(err, form)`).
- Chaque modale d'erreur est enregistrée dans le **centre de notifications**. Les notifications côté serveur passent par `notifications.services.notifier`.
- Les formulaires longs sont **en étapes** (`EC.Stepper`), avec un récapitulatif modifiable et un brouillon sauvegardé.
- **Mobile d'abord pour le citoyen**, **bureau d'abord pour l'agent et l'administrateur**. Points de rupture : 600, 840 et 1200 px. Cibles tactiles de 44 px au minimum, contraste d'au moins 4,5:1, statut jamais signalé par la couleur seule.
- Les justificatifs de décès et de divorce sont **déposés en ligne** par le citoyen (scan PDF, JPG ou PNG ≤ 5 Mo), puis validés ou rejetés avec motif par un agent autorisé (BF8, RG9 à RG11). Ce choix suit le rapport V2 et remplace la décision du 26 nov.
- Le super administrateur consulte **deux journaux** en lecture seule : celui des agents et celui de ses propres actions (BF9, RG12).
- Design system « Clean Lavender » : variables CSS dans `static/css/app.css`.

## Règles de gestion

- RG1 : mot de passe généré par le système.
- RG2 : référence unique ; acte visible seulement après validation et établissement.
- RG3 : accès aux actes réservé aux personnes concernées et aux parents.
- RG4 : aucun paiement.
- RG5 : homme en monogamie déjà marié : refus.
- RG6 : femme déjà mariée : refus.
- RG7 : polygamie limitée à 4 mariages en cours.
- RG8 : un mariage n'est jamais supprimé.
- RG9 : justificatif de décès validé : compte du défunt inactif, mariage dissous par décès, survivant libéré.
- RG10 : justificatif de divorce validé : mariage dissous par divorce, deux anciens conjoints libérés.
- RG11 : seuls les agents autorisés (`VALIDER_JUSTIFICATIF`) valident les justificatifs.
- RG12 : journal immuable.

## Commandes

```
python manage.py runserver
python manage.py peupler          # comptes de démonstration, mot de passe Demo#2026
python manage.py test tests
python manage.py makemigrations && python manage.py migrate
```
