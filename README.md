# GestionBois - Application de Gestion de Vente de Bois

Application web Flask pour la gestion d'une société de vente et services de bois.

## Fonctionnalités

### 📦 Page 1 : Vente
- Affichage articles par catégories
- Panier de commande avec calcul automatique
- Validation vente (client + mode paiement)
- Génération facture PDF professionnelle
- Partage WhatsApp automatique

### 📝 Page 2 : Devis
- Création et gestion de devis
- Calcul bénéfices
- Transformation devis → vente
- Export PDF

### ⚙️ Page 3 : Paramètres
- Gestion articles et catégories
- Historique des ventes avec filtres
- Calcul bénéfices (article/facture/période)
- Stock avec alertes
- Utilisateurs avec permissions granulaires
- Informations entreprise
- Dépenses/Entrées

## Technologies

- **Backend** : Python Flask
- **Base de données** : MySQL (gestion_bois)
- **Frontend** : Bootstrap 5 (Mobile-First)
- **PDF** : ReportLab
- **Auth** : Flask-Login

## Installation

```bash
# Installer les dépendances
pip install -r requirements.txt

# Configurer .env
cp .env.example .env
# Éditer .env avec vos paramètres MySQL

# Initialiser la base de données
python init_db.py

# Créer un utilisateur admin
python create_admin.py

# Lancer l'application
python run.py
```

## Structure du projet

```
gestiomBois/
├── app/
│   ├── __init__.py
│   ├── models/
│   ├── routes/
│   ├── services/
│   └── templates/
├── static/
├── config.py
├── run.py
└── requirements.txt
```

## Licence

Propriétaire
