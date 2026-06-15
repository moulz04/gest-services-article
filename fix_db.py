import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import create_app, db
from app.models import LigneVente, LigneDevis
from sqlalchemy import text

app = create_app()

with app.app_context():
    print(f"Table for LigneVente: {LigneVente.__table__.name}")
    print(f"Table for LigneDevis: {LigneDevis.__table__.name}")
    
    t_vente = LigneVente.__table__.name
    try:
        # Tenter d'ajouter la colonne dynamiquement avec le bon nom
        db.session.execute(text(f"ALTER TABLE {t_vente} ADD COLUMN prix_vente_original NUMERIC(20, 2)"))
        db.session.execute(text(f"UPDATE {t_vente} SET prix_vente_original = prix_unitaire WHERE prix_vente_original IS NULL"))
        print(f"Update for {t_vente} done.")
    except Exception as e:
        print(f"Error {t_vente}: {e}")
        db.session.rollback()
        
    t_devis = LigneDevis.__table__.name
    try:
        db.session.execute(text(f"ALTER TABLE {t_devis} ADD COLUMN prix_vente_original NUMERIC(20, 2)"))
        db.session.execute(text(f"UPDATE {t_devis} SET prix_vente_original = prix_unitaire WHERE prix_vente_original IS NULL"))
        print(f"Update for {t_devis} done.")
    except Exception as e:
        print(f"Error {t_devis}: {e}")
        db.session.rollback()
        
    db.session.commit()
