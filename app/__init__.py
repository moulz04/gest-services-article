"""
Factory de l'application Flask
"""
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from config import config

# Extensions
db = SQLAlchemy()
login_manager = LoginManager()


def _create_default_admin():
    """Créer l'administrateur système par défaut (Moulaye) s'il n'existe pas.
    
    Cet utilisateur est le super-admin système, invisible dans la liste des
    utilisateurs de l'interface. Il est recréé automatiquement à chaque
    démarrage si supprimé accidentellement.
    """
    from app.models import Utilisateur
    from werkzeug.security import generate_password_hash

    admin = Utilisateur.query.filter_by(nom='Moulaye').first()
    if not admin:
        admin = Utilisateur(  # type: ignore[call-arg]
            nom='Moulaye',
            email='admin@gestionbois.local',
            role='admin',
            mot_de_passe_hash=generate_password_hash('135002'),
            actif=True,
            permissions='vente,devis,parametres,admin'
        )
        db.session.add(admin)
        try:
            db.session.commit()
            print("✅ Administrateur système 'Moulaye' créé avec succès.")
        except Exception as e:
            db.session.rollback()
            print(f"⚠️  Erreur lors de la création de l'admin par défaut: {e}")

def create_app(config_name='default'):
    """Créer et configurer l'application Flask"""
    app = Flask(__name__)
    
    # Configuration
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)
    
    # Initialiser extensions
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Veuillez vous connecter pour accéder à cette page.'

    # Créer les tables et l'utilisateur administrateur par défaut
    with app.app_context():
        db.create_all()
        _create_default_admin()
    
    # Enregistrer blueprints
    from app.routes.auth import auth_bp
    from app.routes.vente import vente_bp
    from app.routes.devis import devis_bp
    from app.routes.parametres import parametres_bp
    
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(vente_bp, url_prefix='/vente')
    app.register_blueprint(devis_bp, url_prefix='/devis')
    app.register_blueprint(parametres_bp, url_prefix='/parametres')
    
    # Route par défaut
    from app.routes import main_bp
    app.register_blueprint(main_bp)

    # Filtre de formatage monétaire
    @app.template_filter('format_currency')
    def format_currency(value):
        try:
            return "{:,.0f}".format(float(value)).replace(',', ' ')
        except (ValueError, TypeError):
            return value
    
    # Désactiver le cache du navigateur en mode développement
    @app.after_request
    def add_no_cache_headers(response):
        """Ajouter des headers pour éviter le cache du navigateur"""
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '-1'
        return response
    
    return app
