# Application Odoo

Application web pour interagir avec Odoo via XML-RPC.

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Créer un fichier `.env` avec :

```
ODOO_URL=http://localhost:8069
ODOO_DB=odoo
ODOO_USERNAME=admin
ODOO_PASSWORD=admin
```

## Lancement

```bash
python main.py
```

L'application est accessible sur http://localhost:8000

## Fonctionnalités

- Liste des produits depuis Odoo
- Création de commandes dans Odoo
- Suivi de l'état des commandes
