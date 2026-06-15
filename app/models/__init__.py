"""
Modèles de base de données pour GestionBois
"""
from app import db, login_manager
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from datetime import datetime, time, date, timezone
from decimal import Decimal

def _now():
    """Retourner l'heure actuelle (remplace datetime.utcnow déprécié)"""
    return datetime.now()

# ===== UTILISATEUR =====
class Utilisateur(UserMixin, db.Model):
    __tablename__ = 'utilisateurs'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False, unique=True, index=True)
    email = db.Column(db.String(120), nullable=True) # Email optional
    role = db.Column(db.String(20), default='user')
    mot_de_passe_hash = db.Column(db.String(255), nullable=False)
    actif = db.Column(db.Boolean, default=True)
    date_creation = db.Column(db.DateTime, default=_now)
    
    # Permissions (JSON stockant les pages autorisées)
    permissions = db.Column(db.JSON, default=list)  # Liste de pages: ['vente', 'devis', 'parametres_articles', etc.]
    
    # Relations
    ventes = db.relationship('Vente', back_populates='utilisateur', lazy='dynamic')
    devis = db.relationship('Devis', backref='utilisateur', lazy='dynamic')
    depenses = db.relationship('Depense', back_populates='utilisateur', lazy='dynamic')
    
    def set_password(self, password):
        self.mot_de_passe_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.mot_de_passe_hash, password)
    
    def has_permission(self, page):
        """Vérifier si l'utilisateur a accès à une page"""
        if self.role == 'admin':
            return True
        return page in (self.permissions or [])
    
    def __repr__(self):
        return f'<Utilisateur {self.nom}>'


@login_manager.user_loader
def load_user(user_id):
    return Utilisateur.query.get(int(user_id))


# ===== ENTREPRISE =====
class Entreprise(db.Model):
    __tablename__ = 'entreprise'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False)
    adresse = db.Column(db.Text)
    telephone = db.Column(db.String(50))
    email = db.Column(db.String(120))
    site_web = db.Column(db.String(200))
    logo_path = db.Column(db.String(255))
    note_pied_page = db.Column(db.Text)
    taxe_active = db.Column(db.Boolean, default=False)
    taux_taxe = db.Column(db.Numeric(5, 2), default=0)
    date_maj = db.Column(db.DateTime, default=_now, onupdate=_now)
    modes_paiement = db.Column(db.JSON, default=list)

    def get_modes_paiement(self):
        """Retourne la liste des modes de paiement configurés."""
        modes = self.modes_paiement
        if modes and isinstance(modes, list) and len(modes) > 0:
            return modes
        return []


# ===== CATÉGORIE =====
class Categorie(db.Model):
    __tablename__ = 'categories'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False, unique=True, index=True)
    type_categorie = db.Column(db.String(20), default='article') # 'article' ou 'service'
    date_creation = db.Column(db.DateTime, default=_now)
    
    # Relations (explicites pour la compatibilité avec le type checker)
    articles = db.relationship('Article', back_populates='categorie', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Categorie {self.nom}>'


# ===== ARTICLE =====
class Article(db.Model):
    __tablename__ = 'articles'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False, index=True)
    categorie_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False, index=True)
    type_article = db.Column(db.String(20), default='article') # 'article' ou 'service'
    prix_achat = db.Column(db.Numeric(20, 2), nullable=False, default=0)
    prix_vente = db.Column(db.Numeric(20, 2), nullable=False, default=0)
    stock = db.Column(db.Integer, default=0)
    stock_minimal = db.Column(db.Integer, default=5)
    code_barre = db.Column(db.String(100), nullable=True, index=True)
    fournisseur = db.Column(db.String(200))
    contact_fournisseur = db.Column(db.String(100))
    actif = db.Column(db.Boolean, default=True)
    image_path = db.Column(db.String(255), nullable=True)
    date_creation = db.Column(db.DateTime, default=_now)
    date_maj = db.Column(db.DateTime, default=_now, onupdate=_now)
    
    # Relations
    categorie = db.relationship('Categorie', back_populates='articles', foreign_keys=[categorie_id])
    lignes_vente = db.relationship('LigneVente', backref='article', lazy='dynamic')
    lignes_devis = db.relationship('LigneDevis', backref='article', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'nom': self.nom,
            'categorie_id': self.categorie_id,
            'categorie_nom': self.categorie.nom if self.categorie else '',
            'type_article': self.type_article,
            'prix_achat': float(self.prix_achat),
            'prix_vente': float(self.prix_vente),
            # Les services n'ont pas de stock (None = non applicable)
            'stock': None if self.type_article == 'service' else self.stock,
            'stock_minimal': None if self.type_article == 'service' else self.stock_minimal,
            'code_barre': self.code_barre,
            'fournisseur': self.fournisseur,
            'contact_fournisseur': self.contact_fournisseur,
            'image_path': self.image_path,
            'actif': self.actif,
            'date_creation': self.date_creation.isoformat() if self.date_creation else None,
            'date_maj': self.date_maj.isoformat() if self.date_maj else None
        }
    
    @property
    def benefice_unitaire(self):
        return self.prix_vente - self.prix_achat
    
    @property
    def marge_pourcentage(self):
        if self.prix_achat > 0:
            return round((float(self.benefice_unitaire) / float(self.prix_achat)) * 100, 2)
        return 0
    
    @property
    def stock_alerte(self):
        """Vérifier si le stock est en alerte"""
        if self.type_article == 'service':
            return False
        return self.stock <= self.stock_minimal
    
    def __repr__(self):
        return f'<Article {self.nom}>'


# ===== CLIENT =====
class Client(db.Model):
    __tablename__ = 'clients'
    
    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(200), nullable=False, index=True)
    telephone = db.Column(db.String(50))
    email = db.Column(db.String(120))
    adresse = db.Column(db.Text)
    cni = db.Column(db.String(100))
    actif = db.Column(db.Boolean, default=True)
    date_creation = db.Column(db.DateTime, default=_now)
    
    # Relations
    ventes = db.relationship('Vente', back_populates='client', lazy='dynamic')
    devis = db.relationship('Devis', backref='client', lazy='dynamic')

    def __init__(self, nom=None, telephone=None, email=None,
                 adresse=None, cni=None, actif=True, **kwargs):
        self.nom = nom
        self.telephone = telephone
        self.email = email
        self.adresse = adresse
        self.cni = cni
        self.actif = actif
    
    def __repr__(self):
        return f'<Client {self.nom}>'


# ===== VENTE =====
class Vente(db.Model):
    __tablename__ = 'ventes'
    
    id = db.Column(db.Integer, primary_key=True)
    numero_facture = db.Column(db.String(50), unique=True, nullable=False, index=True)
    date_vente = db.Column(db.DateTime, default=_now, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), index=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateurs.id'), nullable=False, index=True)
    mode_paiement = db.Column(db.String(100), nullable=False)
    total_ht = db.Column(db.Numeric(20, 2), default=0)
    total_ttc = db.Column(db.Numeric(20, 2), default=0)
    benefice_total = db.Column(db.Numeric(20, 2), default=0)
    montant_pret = db.Column(db.Numeric(20, 2), default=0)  # Montant restant dû (mode Prêt)
    taux_taxe_applique = db.Column(db.Numeric(5, 2), default=0)
    montant_taxe = db.Column(db.Numeric(20, 2), default=0)
    fichier_pdf = db.Column(db.String(255))
    devis_id = db.Column(db.Integer, db.ForeignKey('devis.id'))
    
    # Relations
    client = db.relationship('Client', back_populates='ventes', foreign_keys=[client_id])
    utilisateur = db.relationship('Utilisateur', back_populates='ventes', foreign_keys=[utilisateur_id])
    lignes = db.relationship('LigneVente', backref='vente', lazy='dynamic', cascade='all, delete-orphan')
    paiements = db.relationship('PaiementVente', backref='vente', lazy='dynamic', cascade='all, delete-orphan')

    def __init__(self, numero_facture=None, date_vente=None, client_id=None,
                 utilisateur_id=None, mode_paiement=None, total_ht=0,
                 total_ttc=0, benefice_total=0, montant_pret=0,
                 taux_taxe_applique=0, montant_taxe=0,
                 fichier_pdf=None, devis_id=None, **kwargs):
        self.numero_facture = numero_facture
        self.date_vente = date_vente
        self.client_id = client_id
        self.utilisateur_id = utilisateur_id
        self.mode_paiement = mode_paiement
        self.total_ht = total_ht
        self.total_ttc = total_ttc
        self.benefice_total = benefice_total
        self.montant_pret = montant_pret
        self.taux_taxe_applique = taux_taxe_applique
        self.montant_taxe = montant_taxe
        self.fichier_pdf = fichier_pdf
        self.devis_id = devis_id
    
    def calculer_totaux(self):
        """Calculer les totaux de la vente"""
        self.total_ht = sum(float(ligne.sous_total) for ligne in self.lignes)
        self.total_ttc = float(self.total_ht) + float(self.montant_taxe or 0)
        self.benefice_total = sum(float(ligne.benefice) for ligne in self.lignes)
    
    def __repr__(self):
        return f'<Vente {self.numero_facture}>'


# ===== PAIEMENT VENTE (tranches) =====
class PaiementVente(db.Model):
    """Tranche de paiement pour une vente (paiement fractionné)"""
    __tablename__ = 'paiements_vente'

    id = db.Column(db.Integer, primary_key=True)
    vente_id = db.Column(db.Integer, db.ForeignKey('ventes.id'), nullable=False, index=True)
    mode = db.Column(db.String(50), nullable=False)
    montant = db.Column(db.Numeric(20, 2), nullable=False)

    def __repr__(self):
        return f'<PaiementVente {self.mode} {self.montant}>'


# ===== LIGNE VENTE =====
class LigneVente(db.Model):
    __tablename__ = 'lignes_vente'
    
    id = db.Column(db.Integer, primary_key=True)
    vente_id = db.Column(db.Integer, db.ForeignKey('ventes.id'), nullable=False, index=True)
    article_id = db.Column(db.Integer, db.ForeignKey('articles.id'), nullable=False, index=True)
    quantite = db.Column(db.Integer, nullable=False)
    prix_unitaire = db.Column(db.Numeric(20, 2), nullable=False)
    prix_vente_original = db.Column(db.Numeric(20, 2), nullable=True)
    prix_achat = db.Column(db.Numeric(20, 2), nullable=False)

    def __init__(self, vente_id=None, article_id=None, quantite=None,
                 prix_unitaire=None, prix_vente_original=None, prix_achat=None, **kwargs):
        self.vente_id = vente_id
        self.article_id = article_id
        self.quantite = quantite
        self.prix_unitaire = prix_unitaire
        self.prix_vente_original = prix_vente_original if prix_vente_original is not None else prix_unitaire
        self.prix_achat = prix_achat
    
    @property
    def sous_total(self):
        return self.prix_unitaire * self.quantite
    
    @property
    def benefice(self):
        return (self.prix_unitaire - self.prix_achat) * self.quantite


# ===== DEVIS =====
class Devis(db.Model):
    __tablename__ = 'devis'
    
    id = db.Column(db.Integer, primary_key=True)
    numero_devis = db.Column(db.String(50), unique=True, nullable=False, index=True)
    date_creation = db.Column(db.DateTime, default=_now, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), nullable=False, index=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateurs.id'), nullable=False, index=True)
    statut = db.Column(db.String(20), default='brouillon')
    total_ht = db.Column(db.Numeric(20, 2), default=0)
    total_ttc = db.Column(db.Numeric(20, 2), default=0)
    benefice_total = db.Column(db.Numeric(20, 2), default=0)
    taux_taxe_applique = db.Column(db.Numeric(5, 2), default=0)
    montant_taxe = db.Column(db.Numeric(20, 2), default=0)
    fichier_pdf = db.Column(db.String(255))
    date_confirmation = db.Column(db.DateTime)
    
    # Relations
    lignes = db.relationship('LigneDevis', backref='devis', lazy='dynamic', cascade='all, delete-orphan')
    vente = db.relationship('Vente', backref='devis_original', uselist=False)

    def __init__(self, numero_devis=None, client_id=None, utilisateur_id=None,
                 statut='brouillon', total_ht=0, total_ttc=0,
                 benefice_total=0, taux_taxe_applique=0, montant_taxe=0, 
                 fichier_pdf=None, date_confirmation=None, **kwargs):
        self.numero_devis = numero_devis
        self.client_id = client_id
        self.utilisateur_id = utilisateur_id
        self.statut = statut
        self.total_ht = total_ht
        self.total_ttc = total_ttc
        self.benefice_total = benefice_total
        self.taux_taxe_applique = taux_taxe_applique
        self.montant_taxe = montant_taxe
        self.fichier_pdf = fichier_pdf
        self.date_confirmation = date_confirmation
    
    def calculer_totaux(self):
        """Calculer les totaux du devis"""
        self.total_ht = sum(float(ligne.sous_total) for ligne in self.lignes)
        self.total_ttc = float(self.total_ht) + float(self.montant_taxe or 0)
        self.benefice_total = sum(float(ligne.benefice) for ligne in self.lignes)
    
    def __repr__(self):
        return f'<Devis {self.numero_devis}>'


# ===== LIGNE DEVIS =====
class LigneDevis(db.Model):
    __tablename__ = 'lignes_devis'
    
    id = db.Column(db.Integer, primary_key=True)
    devis_id = db.Column(db.Integer, db.ForeignKey('devis.id'), nullable=False, index=True)
    article_id = db.Column(db.Integer, db.ForeignKey('articles.id'), nullable=False, index=True)
    quantite = db.Column(db.Integer, nullable=False)
    prix_unitaire = db.Column(db.Numeric(20, 2), nullable=False)
    prix_vente_original = db.Column(db.Numeric(20, 2), nullable=True)
    prix_achat = db.Column(db.Numeric(20, 2), nullable=False)

    def __init__(self, devis_id=None, article_id=None, quantite=None,
                 prix_unitaire=None, prix_vente_original=None, prix_achat=None, **kwargs):
        self.devis_id = devis_id
        self.article_id = article_id
        self.quantite = quantite
        self.prix_unitaire = prix_unitaire
        self.prix_vente_original = prix_vente_original if prix_vente_original is not None else prix_unitaire
        self.prix_achat = prix_achat
    
    @property
    def sous_total(self):
        return self.prix_unitaire * self.quantite
    
    @property
    def benefice(self):
        return (self.prix_unitaire - self.prix_achat) * self.quantite


# ===== DÉPENSE =====
class Depense(db.Model):
    __tablename__ = 'depenses'
    
    id = db.Column(db.Integer, primary_key=True)
    motif = db.Column(db.String(200), nullable=False)
    montant = db.Column(db.Numeric(20, 2), nullable=False)
    type_operation = db.Column(db.String(20), nullable=False, index=True)
    date_operation = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey('utilisateurs.id'), nullable=False, index=True)
    
    # Relations
    utilisateur = db.relationship('Utilisateur', back_populates='depenses', foreign_keys=[utilisateur_id])
    
    def __repr__(self):
        return f'<Depense {self.motif} - {self.montant}>'


# ===== AGENT =====
class Agent(db.Model):
    __tablename__ = 'agents'
    
    id = db.Column(db.Integer, primary_key=True)
    nom_complet = db.Column(db.String(100), nullable=False)
    telephone = db.Column(db.String(20))
    adresse = db.Column(db.String(200))
    specialite = db.Column(db.String(100))
    photo_path = db.Column(db.String(200))
    code_barre = db.Column(db.String(50), unique=True, index=True)
    actif = db.Column(db.Boolean, default=True)
    date_creation = db.Column(db.DateTime, default=_now)
    
    # Nouveaux champs pour planning
    heure_arrivee_prevue = db.Column(db.Time, default=time(8, 0))
    heure_depart_prevu = db.Column(db.Time, default=time(17, 0))
    jours_travail = db.Column(db.String(50), default="0,1,2,3,4,5")
    
    # Relations (explicites pour la compatibilité avec le type checker)
    pointages = db.relationship('Pointage', back_populates='agent', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Agent {self.nom_complet}>'


# ===== POINTAGE =====
class Pointage(db.Model):
    __tablename__ = 'pointages'
    
    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id'), nullable=False, index=True)
    date = db.Column(db.Date, default=date.today, index=True)
    heure_arrivee = db.Column(db.DateTime, index=True)
    heure_depart = db.Column(db.DateTime, index=True)
    statut = db.Column(db.String(20), default='present')
    heures_travaillees = db.Column(db.Float, default=0.0)
    heures_supplementaires = db.Column(db.Float, default=0.0)
    retard_minutes = db.Column(db.Integer, default=0)
    depart_anticipe_minutes = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text)
    
    # Relation explicite (le backref 'agent' est déclaré sur Agent.pointages)
    agent = db.relationship('Agent', back_populates='pointages', foreign_keys=[agent_id])

    def __repr__(self):
        nom = self.agent.nom_complet if self.agent else f"agent_id={self.agent_id}"
        return f'<Pointage {nom} - {self.date}>'


# ===== CONGÉ =====
class Conge(db.Model):
    __tablename__ = 'conges'
    
    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id'), nullable=False, index=True)
    date_debut = db.Column(db.Date, nullable=False)
    date_fin = db.Column(db.Date, nullable=False)
    motif = db.Column(db.String(200))
    date_enregistrement = db.Column(db.DateTime, default=_now)
    
    agent = db.relationship('Agent', backref=db.backref('conges', lazy='dynamic'))
    
    def __repr__(self):
        return f'<Conge {self.agent_id} - {self.date_debut}>'
