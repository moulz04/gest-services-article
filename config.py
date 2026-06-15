"""
Configuration de l'application GestionBois
"""
import os
from dotenv import load_dotenv

# Charger les variables d'environnement
basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, '.env'))

class Config:
    """Configuration de base"""
    
    # Flask
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    
    # Base de données PostgreSQL
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_PORT = os.environ.get('DB_PORT', '5432')
    DB_USER = os.environ.get('DB_USER', 'postgres')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', 'passer')
    DB_NAME = os.environ.get('DB_NAME', 'gestionbois')
    
    SQLALCHEMY_DATABASE_URI = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }
    
    # Application
    APP_NAME = os.environ.get('APP_NAME', 'GestionBois')
    
    # Entreprise
    ENTREPRISE_NOM = os.environ.get('ENTREPRISE_NOM', 'Mon Entreprise')
    ENTREPRISE_ADRESSE = os.environ.get('ENTREPRISE_ADRESSE', '')
    ENTREPRISE_TEL = os.environ.get('ENTREPRISE_TEL', '')
    ENTREPRISE_EMAIL = os.environ.get('ENTREPRISE_EMAIL', '')
    ENTREPRISE_SITE = os.environ.get('ENTREPRISE_SITE', '')
    
    # Upload
    UPLOAD_FOLDER = os.path.join(basedir, 'app', os.environ.get('UPLOAD_FOLDER', 'static/uploads'))
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))  # 16MB
    
    # Pagination
    ITEMS_PER_PAGE = int(os.environ.get('ITEMS_PER_PAGE', 20))
    
    # Chemins
    FACTURES_FOLDER = os.path.join(UPLOAD_FOLDER, 'factures')
    DEVIS_FOLDER = os.path.join(UPLOAD_FOLDER, 'devis')
    AGENTS_FOLDER = os.path.join(UPLOAD_FOLDER, 'agents')
    
    @staticmethod
    def init_app(app):
        """Initialiser l'application"""
        # Créer les dossiers nécessaires
        os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(Config.FACTURES_FOLDER, exist_ok=True)
        os.makedirs(Config.DEVIS_FOLDER, exist_ok=True)
        os.makedirs(Config.AGENTS_FOLDER, exist_ok=True)


class DevelopmentConfig(Config):
    """Configuration de développement"""
    DEBUG = True


class ProductionConfig(Config):
    """Configuration de production"""
    DEBUG = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
