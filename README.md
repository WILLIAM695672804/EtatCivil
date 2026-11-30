# État civil en ligne

Application de gestion des actes de naissance et de mariage, réalisée en Python (Django + Django REST Framework).
Projet de groupe n° 84, GIT/GLO 4, ENSPD, novembre-décembre 2026.

Elle permet de :

- **pour le citoyen** : créer son compte, déposer une demande d'acte de naissance ou de mariage, suivre son statut, prendre rendez-vous, télécharger ses actes et ceux de ses enfants en PDF, consulter sa situation matrimoniale et l'historique de ses mariages, et déposer un justificatif de décès ou de divorce scanné ;
- **pour l'agent d'état civil** : traiter les demandes, gérer les créneaux et les rendez-vous, établir les actes, et valider ou rejeter les justificatifs s'il y est autorisé ;
- **pour le super administrateur** : gérer les comptes agents et leurs permissions, et consulter le journal des agents et celui de ses propres actions.

> **Dépôt d'exemple.** L'historique Git de ce dépôt a été reconstitué à des fins pédagogiques : il montre comment trois développeurs travaillent avec des branches et des fusions selon le planning du cahier des charges. Voir la section « Travailler à plusieurs avec Git ».

L'application ne gère aucun paiement : les formalités financières se font en personne.

## Installation (Windows, macOS, Linux)

Il faut Python 3.10 ou plus récent.

```bash
python -m venv .venv
# Windows :
.venv\Scripts\activate
# macOS / Linux :
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env        # Windows (cp sous macOS / Linux)
python manage.py migrate
python manage.py peupler      # données de démonstration (facultatif)
python manage.py runserver
```

Ouvrir ensuite <http://127.0.0.1:8000>.

### Comptes de démonstration

Ils sont créés par `peupler`. Le mot de passe est `Demo#2026` pour tous.

| Identifiant | Rôle |
|---|---|
| ADM-0001 | Super administrateur |
| AGT-0001 | Agent avec toutes les permissions, dont la validation des justificatifs |
| AGT-0002 | Agent : demandes et rendez-vous seulement |
| AGT-0003 | Agent sans permission (pour tester RG11) |
| CIT-10001 | Jean KOM, marié à Marie, 3 demandes en cours |
| CIT-10002 | Marie NLEND, un acte disponible et un justificatif de divorce en attente |

### PostgreSQL

Dans `.env`, renseignez `DB_ENGINE=postgresql` puis `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` et `DB_PORT`, et relancez `python manage.py migrate`.

## Tests

```bash
python manage.py test tests          # 36 tests : règles RG1 à RG12, justificatifs, API et pages
```

Un test de bout en bout dans Chrome est aussi fourni : `scripts/e2e_navigateur.py`. Il nécessite Playwright et un serveur lancé avec les données de démonstration.

## Architecture

```
config/               paramètres, routes (api_urls.py = toutes les routes de l'API)
apps/
  comptes/            Utilisateur (rôle citoyen / agent / super admin), permissions, inscription, RG1, RG11
  registre/           Personne, Mariage, Demande (naissance / mariage), Acte, Justificatif, PDF ; RG2, RG3, RG5 à RG11
  rendezvous/         Créneau, RendezVous (BF4)
  journal/            Journal des actions, immuable (RG12)
  notifications/      Centre de notifications (modales et toasts conservés)
  web/                Pages HTML (une vue par écran), navigation selon le rôle
templates/            Gabarits (public/, citoyen/, agent/, admin/, commun/)
static/css/app.css    Design system « Clean Lavender », responsive (600 / 840 / 1200 px)
static/js/core.js     Appels à l'API, modale, toasts, erreurs sous les champs, formulaire en étapes
tests/                Tests unitaires et d'API
```

Pour chaque module :

- `models.py` contient les données ;
- `services.py` contient **toute la logique métier**, c'est-à-dire les règles de gestion ;
- `api.py` contient les points d'entrée REST, qui restent minces et appellent les services.

Les pages HTML chargent leurs données par l'API, avec `fetch`.

### Règles de gestion et emplacement dans le code

| Règle | Où |
|---|---|
| RG1 : mot de passe généré par le système | `comptes/services.py`, `generer_mot_de_passe` |
| RG2 : référence unique ; acte visible seulement une fois rendu disponible | `registre/services.py`, `rendre_acte_disponible` et `peut_consulter_acte` |
| RG3 : accès aux actes réservé aux personnes concernées et aux parents | `registre/services.py`, `peut_consulter_acte` et `actes_accessibles` |
| RG5 à RG7 : contrôle de la situation matrimoniale | `registre/services.py`, `verifier_personne` |
| RG8 : un mariage n'est jamais supprimé | `registre/models.py`, `Mariage.delete` |
| RG4 : aucun paiement | hors périmètre : aucun modèle ni écran de paiement ; rappel sur la page de connexion |
| RG9 et RG10 : validation d'un justificatif de décès ou de divorce | `registre/services_justificatifs.py`, `valider_justificatif` |
| RG11 : seuls les agents autorisés valident les justificatifs | `comptes/models.py`, `Utilisateur.a_permission`, et `registre/services.py`, `exiger_permission` |
| RG12 : journal immuable | `journal/models.py` et `journal/services.py` |

### Format des erreurs de l'API

- Erreur de saisie (400), affichée sous le champ concerné : `{"type": "saisie", "champs": {"pere.nom": ["…"]}}`.
- Refus d'une règle (403 / 409), affiché dans une modale : `{"type": "regle_metier", "titre", "detail", "marche_a_suivre", "regle"}`.

### Principales routes de l'API

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/api/auth/inscription/`, `/api/auth/connexion/`, `/api/auth/deconnexion/` | public |
| GET, PATCH | `/api/auth/moi/` | connecté |
| GET | `/api/demandes/?q=&statut=&type=&tri=` | citoyen (ses demandes), agent (toutes) |
| POST | `/api/demandes/naissance/`, `/api/demandes/mariage/` | citoyen |
| POST | `/api/demandes/<ref>/statut/`, `/api/demandes/<ref>/acte/` | agent |
| GET | `/api/actes/`, `/api/actes/<n>/`, `/api/actes/<n>/pdf/` | citoyen (RG3) |
| GET | `/api/situation-matrimoniale/` | citoyen |
| GET, POST | `/api/justificatifs/` (dépôt multipart), `/api/justificatifs/<id>/fichier/` | citoyen (les siens), agent autorisé |
| POST | `/api/justificatifs/<id>/valider/`, `/api/justificatifs/<id>/rejeter/` | agent avec `VALIDER_JUSTIFICATIF` |
| GET, POST | `/api/creneaux/`, `/api/creneaux/generer/`, `/api/rendez-vous/` | citoyen et agent |
| GET, POST | `/api/notifications/`, `/api/notifications/compteur/`, `/api/notifications/tout-lire/` | connecté |
| GET, POST, PUT | `/api/admin/agents/`, `/api/admin/agents/<id>/permissions/`, `/api/admin/journal/`, `/api/admin/journal/mes-actions/` | super admin |

L'API accepte la session du navigateur ou un jeton : en-tête `Authorization: Token <jeton>`, le jeton étant renvoyé par la connexion.

## Choix à faire valider par l'équipe

- **Identifiant d'une personne** : on utilise `id` (clé technique), et `numero_cni` est facultatif mais unique. C'est le choix du dictionnaire de données, car un nouveau-né n'a pas de CNI.
- **RG9** : un justificatif de décès validé dissout *tous* les mariages en cours du défunt (et non seulement celui du déposant) et désactive son compte.
- **Justificatifs (BF8)** : PDF, JPG ou PNG de 5 Mo au plus, contenu vérifié (signature du fichier), nom de stockage aléatoire, téléchargement seulement par le déposant et les agents autorisés. Un seul justificatif en attente par mariage.
- **RG5** : en plus de la règle du diagramme, un homme marié sous le régime de la monogamie ne peut pas contracter de nouveau mariage, même en polygamie, tant que ce mariage n'est pas dissous.
- **Âge minimal** : 18 ans pour s'inscrire et pour se marier. À vérifier avec le Code civil camerounais.
- **Validation d'un mariage** : elle crée l'objet `Mariage` (numéro M-AAAA-NNNNNN). Elle n'est possible qu'après la date de célébration et relance le contrôle RG5 à RG7.
- **Formats** : identifiants CIT-xxxxx et AGT-0001 ; références NAI-AAAA-NNNNNN et MAR-AAAA-NNNNNN ; actes AN-AAAA-NNNNNN et AM-AAAA-NNNNNN.

## Travailler à plusieurs avec Git

Chaque fonctionnalité se développe sur **sa propre branche**, puis on la fusionne dans `main` après relecture. Pour voir l'historique sous forme de graphe :

```bash
git log --graph --oneline --all
```

La démarche, pour chaque membre :

```bash
git clone https://github.com/WILLIAM695672804/EtatCivil.git
cd EtatCivil
git config user.name "Prénom NOM"
git config user.email "adresse-de-votre-compte-github"

git switch main && git pull              # partir de la dernière version
git switch -c feature/ma-fonctionnalite  # créer sa branche
# ... modifier le code, puis :
python manage.py test tests              # les tests doivent passer
git add .
git commit -m "Ajoute la recherche par référence"
git push -u origin feature/ma-fonctionnalite
```

Ensuite, sur GitHub :

1. Ouvrir une **pull request** de sa branche vers `main`.
2. Un autre membre relit le code et l'approuve.
3. Le coordinateur (SIDJE) fusionne la pull request.
4. Chacun fait `git switch main && git pull` pour récupérer le travail fusionné.

### Historique d'exemple : cycle de vie itératif et incrémental (rapport V2)

Répartition des tâches (cahier des charges) : **KOM** pour le serveur, l'authentification, la logique métier, l'API et la sécurité ; **NLEND** (cheffe de groupe) pour les interfaces, l'espace citoyen, les formulaires et la consultation ; **SIDJE** pour la base de données, les demandes et rendez-vous, l'administration, l'intégration et la coordination.

| Étape | Branches | Contenu |
|---|---|---|
| Phase initiale (16-22 nov.), étiquette `phase-initiale` | `main` | Dépôt, structure Django (SIDJE), architecture du serveur (KOM), icônes (NLEND) |
| Itération 1 (23-29 nov.), étiquette `iteration-1` | `feature/base-de-donnees`, `feature/authentification`, `feature/interfaces-socle` | Modèle de données, comptes, statut actif ou inactif et rôles (BF1, BF7), connexion, inscription, espace citoyen |
| Itération 2 (30 nov.-6 déc.), étiquette `iteration-2` | `feature/demandes-controle-matrimonial`, `feature/formulaires-demandes`, `feature/rendez-vous` | Demandes avec référence unique (RG2), contrôle matrimonial (RG5 à RG7), formulaires, suivi, rendez-vous (BF4) |
| Itération 3 (7-13 déc.), **préparée, à fusionner** | `iteration-3/1-…` à `iteration-3/5-…` | Administration et actes, puis justificatifs, journaux et historique (BF6, BF8, BF9, RG8 à RG12) |

L'itération 2 a été intégrée en avance, le 30 novembre. L'itération 3 est prête sur cinq branches **empilées** : chacune part de la précédente. Pendant l'itération 3, fusionnez-les dans `main` **dans l'ordre**, par une pull request chacune, relue par un autre membre :

1. `iteration-3/1-traitement-dossiers` (SIDJE) : espace agent, traitement des demandes, rendez-vous et disponibilités.
2. `iteration-3/2-actes-pdf` (KOM, NLEND) : actes en PDF, contrôle d'accès (RG2, RG3), consultation des actes.
3. `iteration-3/3-journaux` (KOM, SIDJE) : traçabilité des agents et du super administrateur (RG12).
4. `iteration-3/4-historique-justificatifs` (KOM, SIDJE, NLEND) : historique des mariages (RG8), justificatifs (BF8, RG9 à RG11).
5. `iteration-3/5-super-administration` (SIDJE) : écrans du super administrateur et tests de bout en bout.

Chaque étape de l'historique démarre et passe ses tests : on peut se placer sur n'importe quelle étiquette ou branche avec `git switch --detach iteration-1`, puis lancer `python manage.py test tests`.
