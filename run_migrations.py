import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import create_app, db
from app.models import Entreprise, LigneVente, LigneDevis
from sqlalchemy import text, inspect

def run_migrations():
    app = create_app()
    with app.app_context():
        inspector = inspect(db.engine)
        
        # Migrer LigneVente
        t_vente = LigneVente.__table__.name
        columns_vente = [col['name'] for col in inspector.get_columns(t_vente)]
        if 'prix_vente_original' not in columns_vente:
            try:
                print(f"Ajout de la colonne 'prix_vente_original' à la table '{t_vente}'...")
                db.session.execute(text(f"ALTER TABLE {t_vente} ADD COLUMN prix_vente_original NUMERIC(20, 2)"))
                
                # Initialisation des anciennes données pour qu'il n'y ait pas de vide
                db.session.execute(text(f"UPDATE {t_vente} SET prix_vente_original = prix_unitaire WHERE prix_vente_original IS NULL"))
                db.session.commit()
                print(f"✅ Migration de {t_vente} terminée avec succès.")
            except Exception as e:
                db.session.rollback()
                print(f"❌ Erreur lors de la migration de {t_vente}: {e}")
        else:
            print(f"✔️ La table '{t_vente}' est déjà à jour.")

        # Migrer LigneDevis
        t_devis = LigneDevis.__table__.name
        columns_devis = [col['name'] for col in inspector.get_columns(t_devis)]
        if 'prix_vente_original' not in columns_devis:
            try:
                print(f"Ajout de la colonne 'prix_vente_original' à la table '{t_devis}'...")
                db.session.execute(text(f"ALTER TABLE {t_devis} ADD COLUMN prix_vente_original NUMERIC(20, 2)"))
                
                # Initialisation des anciennes données
                db.session.execute(text(f"UPDATE {t_devis} SET prix_vente_original = prix_unitaire WHERE prix_vente_original IS NULL"))
                db.session.commit()
                print(f"✅ Migration de {t_devis} terminée avec succès.")
            except Exception as e:
                db.session.rollback()
                print(f"❌ Erreur lors de la migration de {t_devis}: {e}")
        else:
            print(f"✔️ La table '{t_devis}' est déjà à jour.")

        # Migrer Entreprise
        t_entreprise = Entreprise.__table__.name
        columns_entreprise = [col['name'] for col in inspector.get_columns(t_entreprise)]
        if 'modes_paiement' not in columns_entreprise:
            try:
                print(f"Ajout de la colonne 'modes_paiement' à la table '{t_entreprise}'...")
                db.session.execute(text(f"ALTER TABLE {t_entreprise} ADD COLUMN modes_paiement JSON DEFAULT '[]'"))
                db.session.commit()
                print(f"✅ Migration de {t_entreprise} terminée avec succès.")
            except Exception as e:
                db.session.rollback()
                print(f"❌ Erreur lors de la migration de {t_entreprise}: {e}")
        else:
            print(f"✔️ La table '{t_entreprise}' est déjà à jour.")

if __name__ == '__main__':
    print("Démarrage des migrations de la base de données...")
    run_migrations()
    print("Terminé.")
