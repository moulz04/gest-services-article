"""
Point d'entrée de l'application GestionBois
"""
import os
from app import create_app

# Créer l'application
app = create_app(os.getenv('FLASK_ENV', 'development'))

if __name__ == '__main__':
    # Insérer l'utilisateur moulaye au démarrage si possible
    try:
        from insert_moulaye import insert_moulaye
        insert_moulaye()
    except Exception as e:
        print(f"Avertissement: Impossible d'insérer l'utilisateur moulaye: {e}")

    app.run(
        host='0.0.0.0',
        port=5000,
        debug=app.config['DEBUG']
    )
