# NDCC - Network Devices Configuration Check

Application web 100 % Python (NiceGUI) avec base MySQL.

## Installation
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo mysql < schema.sql            # crée la base et l'utilisateur (adapter le mot de passe)
cp .env.example .env               # puis adapter les valeurs
python main.py                     # http://localhost:8080
```
Les tables sont créées automatiquement au démarrage.

## Premier démarrage
Si aucun utilisateur n'existe, un administrateur est créé :
- identifiant : `NDCC_ADMIN_USERNAME` (défaut `admin`)
- mot de passe : `NDCC_ADMIN_PASSWORD`, sinon un mot de passe aléatoire affiché dans la console.

## Rôles
- **Administrateur** : gère les entreprises et les utilisateurs, voit les équipements de toutes les entreprises.
- **Utilisateur** : rattaché à une entreprise, il ne voit que les équipements et configurations de celle-ci.
