"""
Routes pour la page PARAMÈTRES - Complètes
"""
from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for, current_app, send_file
from flask_login import login_required, current_user
from app import db
from app.models import Article, Categorie, Vente, LigneVente, Utilisateur, Entreprise, Depense, Client, Devis, LigneDevis, Agent, Pointage, Conge, PaiementVente
from datetime import datetime, timedelta, date, time
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload

import os

parametres_bp = Blueprint('parametres', __name__)

def _get_modes_paiement_configures(entreprise=None):
    entreprise = entreprise or Entreprise.query.first()
    return entreprise.get_modes_paiement() if entreprise else []


def _normaliser_mode_paiement(mode_paiement, modes_paiement):
    return mode_paiement if mode_paiement in modes_paiement else None


def _filtrer_par_mode_paiement(query, mode_paiement):
    paiements_vente_ids = db.session.query(PaiementVente.vente_id).filter(PaiementVente.mode == mode_paiement)
    return query.filter(or_(
        Vente.id.in_(paiements_vente_ids),
        Vente.mode_paiement == mode_paiement,
        Vente.mode_paiement.ilike(f"%{mode_paiement}%")
    ))


@parametres_bp.route('/')
@login_required
def index():
    """Page principale des paramètres"""
    # 1. Filtres et paramètres de pagination
    active_tab = request.args.get('tab', 'articles')
    page_articles = request.args.get('page_articles', 1, type=int)
    page_ventes = request.args.get('page_ventes', 1, type=int)
    page_depenses = request.args.get('page_depenses', 1, type=int)
    page_agents = request.args.get('page_agents', 1, type=int)

    # Filtres communs
    date_debut = request.args.get('date_debut')
    date_fin = request.args.get('date_fin')
    client_id = request.args.get('client_id')
    utilisateur_id = request.args.get('utilisateur_id')
    numero_facture = request.args.get('numero_facture')
    mode_paiement = request.args.get('mode_paiement')
    mode_paiement = _normaliser_mode_paiement(mode_paiement, _get_modes_paiement_configures())

    # 6. Entreprise
    entreprise = Entreprise.query.first() or Entreprise(nom="Nouvelle Entreprise")  # type: ignore
    modes_paiement = _get_modes_paiement_configures(entreprise)
    mode_paiement = _normaliser_mode_paiement(mode_paiement, modes_paiement)

    # 2. Articles & Catégories
    categories = Categorie.query.filter_by(type_categorie='article').order_by(Categorie.nom).all()
    articles_pagination = Article.query.options(joinedload(Article.categorie)).filter_by(actif=True, type_article='article').order_by(Article.nom).paginate(page=page_articles, per_page=50, error_out=False)
    articles = articles_pagination.items
    
    # 2.5 Services
    page_services = request.args.get('page_services', 1, type=int)
    categories_service = Categorie.query.filter_by(type_categorie='service').order_by(Categorie.nom).all()
    services_pagination = Article.query.options(joinedload(Article.categorie)).filter_by(type_article='service').order_by(Article.nom).paginate(page=page_services, per_page=50, error_out=False)
    services = services_pagination.items
    
    # 3. Statistiques & Bénéfices
    stats = calculer_statistiques(
        date_debut, 
        date_fin,
        utilisateur_id,
        client_id,
        mode_paiement,
        modes_paiement
    )
    
    # 4. Historique Ventes (Filtré et Paginné)
    query = Vente.query
    if date_debut:
        query = query.filter(Vente.date_vente >= datetime.strptime(date_debut, '%Y-%m-%d'))
    if date_fin:
        query = query.filter(Vente.date_vente <= datetime.strptime(date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
    if client_id:
        query = query.filter(Vente.client_id == client_id)
    if utilisateur_id:
        query = query.filter(Vente.utilisateur_id == utilisateur_id)
    if numero_facture:
        query = query.filter(Vente.numero_facture.ilike(f"%{numero_facture}%"))
    if mode_paiement:
        query = _filtrer_par_mode_paiement(query, mode_paiement)

    ventes_pagination = query.options(
        joinedload(Vente.client),
        joinedload(Vente.utilisateur)
    ).order_by(Vente.date_vente.desc()).paginate(page=page_ventes, per_page=50, error_out=False)
    ventes = ventes_pagination.items

    # Calcul des totaux pour le filtre actuel
    total_stats = query.with_entities(
        func.sum(Vente.total_ttc),
        func.sum(Vente.benefice_total),
        func.sum(Vente.montant_taxe)
    ).first()
    
    total_ventes = float(total_stats[0] or 0) if total_stats else 0.0
    total_benefice = float(total_stats[1] or 0) if total_stats else 0.0
    total_taxes = float(total_stats[2] or 0) if total_stats else 0.0
    
    # 5. Utilisateurs
    utilisateurs_for_table = Utilisateur.query.filter(
        Utilisateur.nom != 'Moulaye', 
        Utilisateur.actif == True
    ).all()
    utilisateurs_for_filter = Utilisateur.query.filter(Utilisateur.nom != 'Moulaye').all()
    
    # 7. Dépenses (Filtrées et Paginnées)
    depense_date_debut = request.args.get('depense_date_debut')
    depense_date_fin = request.args.get('depense_date_fin')
    depense_utilisateur_id = request.args.get('depense_utilisateur_id')

    depense_query = Depense.query
    if depense_date_debut:
        depense_query = depense_query.filter(Depense.date_operation >= datetime.strptime(depense_date_debut, '%Y-%m-%d'))
    if depense_date_fin:
        depense_query = depense_query.filter(Depense.date_operation <= datetime.strptime(depense_date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
    if depense_utilisateur_id:
        depense_query = depense_query.filter(Depense.utilisateur_id == depense_utilisateur_id)

    depense_query = depense_query.options(joinedload(Depense.utilisateur))
    depenses_pagination = depense_query.order_by(Depense.date_operation.desc()).paginate(page=page_depenses, per_page=50, error_out=False)
    depenses = depenses_pagination.items

    clients = Client.query.all()
    # Exclure l'utilisateur par défaut des filtres
    utilisateurs_for_filter = Utilisateur.query.filter(Utilisateur.nom != 'Moulaye').all()
    
    # 8. Agents
    agents_pagination = Agent.query.filter_by(actif=True).order_by(Agent.nom_complet).paginate(page=page_agents, per_page=50, error_out=False)
    agents = agents_pagination.items
    all_agents_list = Agent.query.filter_by(actif=True).all()

    # Determine active tab (assuming it's passed as a query parameter or needs to be set)
    active_tab = request.args.get('tab', 'articles') # Default to 'articles'

    return render_template('parametres/index.html',
                         active_tab=active_tab,
                         categories=categories,
                         articles=articles,
                         categories_service=categories_service,
                         services=services,
                         services_pagination=services_pagination,
                         clients=clients,
                         utilisateurs_for_filter=utilisateurs_for_filter, # Pass users for filter
                         entreprise=entreprise,
                         ventes=ventes,
                         total_ventes=total_ventes, # Pass totals
                         total_benefice=total_benefice,
                         total_taxes=total_taxes,
                         filtres={
                             'date_debut': date_debut or '',
                             'date_fin': date_fin or '',
                             'client_id': int(client_id) if client_id else '',
                             'utilisateur_id': int(utilisateur_id) if utilisateur_id else '',
                             'numero_facture': numero_facture or '',
                             'mode_paiement': mode_paiement or ''
                         },
                         articles_pagination=articles_pagination,
                         ventes_pagination=ventes_pagination,
                         stats=stats,
                         modes_paiement=modes_paiement,
                         utilisateurs_for_table=utilisateurs_for_table, # Pass original users for table
                         agents=agents,
                         agents_pagination=agents_pagination,
                          all_agents=all_agents_list,
                         now=datetime.now())

@parametres_bp.route('/depenses')
@login_required
def depenses_index():
    page_depenses = request.args.get('page_depenses', 1, type=int)
    depense_date_debut = request.args.get('depense_date_debut')
    depense_date_fin = request.args.get('depense_date_fin')
    depense_utilisateur_id = request.args.get('depense_utilisateur_id')

    depense_query = Depense.query
    if depense_date_debut:
        depense_query = depense_query.filter(Depense.date_operation >= datetime.strptime(depense_date_debut, '%Y-%m-%d'))
    if depense_date_fin:
        depense_query = depense_query.filter(Depense.date_operation <= datetime.strptime(depense_date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
    if depense_utilisateur_id:
        depense_query = depense_query.filter(Depense.utilisateur_id == depense_utilisateur_id)

    depense_query = depense_query.options(joinedload(Depense.utilisateur))
    
    # Calculate totals before pagination
    total_depenses = depense_query.filter(Depense.type_operation == 'depense').with_entities(func.sum(Depense.montant)).scalar() or 0
    total_entrees = depense_query.filter(Depense.type_operation == 'entree').with_entities(func.sum(Depense.montant)).scalar() or 0
    solde = total_entrees - total_depenses

    depenses_pagination = depense_query.order_by(Depense.date_operation.desc()).paginate(page=page_depenses, per_page=50, error_out=False)
    depenses = depenses_pagination.items
    utilisateurs_for_filter = Utilisateur.query.filter(Utilisateur.nom != 'Moulaye').all()

    return render_template('parametres/depenses.html',
                         depenses=depenses,
                         depenses_pagination=depenses_pagination,
                         utilisateurs_for_filter=utilisateurs_for_filter,
                         total_depenses=total_depenses,
                         total_entrees=total_entrees,
                         solde=solde,
                         depense_filtres={
                             'date_debut': depense_date_debut,
                             'date_fin': depense_date_fin,
                             'utilisateur_id': int(depense_utilisateur_id) if depense_utilisateur_id else ''
                         })

# --- ARTICLES & CATÉGORIES ---
@parametres_bp.route('/article/save', methods=['POST'])
@login_required
def save_article():
    if not current_user.has_permission('parametres_articles'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    id = request.form.get('id')
    nom = request.form.get('nom')
    categorie_id = request.form.get('categorie_id')
    
    try:
        prix_achat = float(request.form.get('prix_achat') or 0)
        prix_vente = float(request.form.get('prix_vente') or 0)
        stock_minimal = int(request.form.get('stock_minimal') or 0)
    except ValueError:
        flash("Erreur de saisie : Veuillez entrer des nombres valides pour les prix et les stocks.", "error")
        return redirect(url_for('parametres.index', tab=request.form.get('type_article', 'articles') + 's'))

    code_barre = request.form.get('code_barre')
    fournisseur = request.form.get('fournisseur')
    contact_fournisseur = request.form.get('contact_fournisseur')
    type_article = request.form.get('type_article', 'article')
    
    if id:
        article = Article.query.get_or_404(id)
        article.nom = nom
        article.categorie_id = categorie_id
        article.prix_achat = prix_achat
        article.prix_vente = prix_vente
        # Les services n'ont jamais de stock
        if article.type_article == 'service':
            article.stock_minimal = 0
        else:
            article.stock_minimal = stock_minimal
        article.code_barre = code_barre
        article.fournisseur = fournisseur
        article.contact_fournisseur = contact_fournisseur
        flash(f"{'Service' if article.type_article == 'service' else 'Article'} {nom} modifié", "success")
        tab = 'services' if article.type_article == 'service' else 'articles'
    else:
        stock_initial = int(request.form.get('stock_initial') or 0)
        # Les services n'ont jamais de stock
        if type_article == 'service':
            stock_initial = 0
            stock_minimal = 0
        article = Article(  # type: ignore
            nom=nom,  # type: ignore
            categorie_id=categorie_id,  # type: ignore
            prix_achat=prix_achat,  # type: ignore
            prix_vente=prix_vente,  # type: ignore
            stock_minimal=stock_minimal,  # type: ignore
            stock=stock_initial,  # type: ignore
            code_barre=code_barre,  # type: ignore
            fournisseur=fournisseur,  # type: ignore
            contact_fournisseur=contact_fournisseur,  # type: ignore
            type_article=type_article  # type: ignore
        )
        db.session.add(article)
        db.session.flush() # Pour avoir l'id si besoin
        flash(f"{'Service' if type_article == 'service' else 'Article'} {nom} créé", "success")
        tab = 'services' if type_article == 'service' else 'articles'
        
    # Gestion de l'image
    from werkzeug.utils import secure_filename
    
    if request.form.get('delete_image') == 'on':
        article.image_path = None
        
    image = request.files.get('image')
    if image and image.filename:
        upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'articles')
        if not os.path.exists(upload_dir):
            os.makedirs(upload_dir)
            
        filename = secure_filename(f"art_{datetime.now().strftime('%Y%m%d%H%M%S')}_{image.filename}")
        image.save(os.path.join(upload_dir, filename))
        article.image_path = f"uploads/articles/{filename}"
    
    try:

    
        db.session.commit()

    
    except Exception as e:

    
        db.session.rollback()

    
        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

    
    return redirect(url_for('parametres.index', tab=tab))

@parametres_bp.route('/service/toggle/<int:id>', methods=['POST'])
@login_required
def toggle_service_status(id):
    if not current_user.has_permission('parametres_articles'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    service = Article.query.get_or_404(id)
    if service.type_article != 'service':
        flash("Cet article n'est pas un service.", "error")
        return redirect(url_for('parametres.index', tab='articles'))
        
    service.actif = not service.actif
    db.session.commit()
    
    statut = "activé" if service.actif else "désactivé"
    flash(f"Service {service.nom} {statut} avec succès.", "success")
    return redirect(url_for('parametres.index', tab='services'))

@parametres_bp.route('/article/delete/<int:id>', methods=['POST'])
@login_required
def delete_article(id):
    if not current_user.has_permission('parametres_articles'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    article = Article.query.get_or_404(id)
    type_art = article.type_article
    
    # Check if article has sales or devis associated
    if article.lignes_vente.count() > 0 or article.lignes_devis.count() > 0:
        flash(f"Impossible de supprimer {'le service' if type_art == 'service' else 'l\'article'} {article.nom} car il/elle est lié(e) à des ventes ou devis. Veuillez plutôt le/la désactiver.", "error")
    else:
        db.session.delete(article)
        db.session.commit()
        flash(f"{'Service' if type_art == 'service' else 'Article'} {article.nom} supprimé avec succès.", "success")
        
    tab = 'services' if type_art == 'service' else 'articles'
    return redirect(url_for('parametres.index', tab=tab))

@parametres_bp.route('/categorie/save', methods=['POST'])
@login_required
def save_categorie():
    if not current_user.has_permission('parametres_categories'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    id = request.form.get('id')
    nom = request.form.get('nom')
    type_categorie = request.form.get('type_categorie', 'article')
    
    if id:
        cat = Categorie.query.get_or_404(id)
        cat.nom = nom
        flash(f"Catégorie {nom} modifiée", "success")
        tab = 'services' if cat.type_categorie == 'service' else 'articles'
    else:
        cat = Categorie(nom=nom, type_categorie=type_categorie)  # type: ignore
        db.session.add(cat)
        flash(f"Catégorie {nom} créée", "success")
        tab = 'services' if type_categorie == 'service' else 'articles'
    
    try:

    
        db.session.commit()

    
    except Exception as e:

    
        db.session.rollback()

    
        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

    
    return redirect(url_for('parametres.index', tab=tab))

@parametres_bp.route('/categorie/delete/<int:id>', methods=['POST'])
@login_required
def delete_categorie(id):
    if not current_user.has_permission('parametres_categories'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    cat = Categorie.query.get_or_404(id)
    type_cat = cat.type_categorie
    
    if cat.articles.count() > 0:
        flash(f"Impossible de supprimer la catégorie {cat.nom} car elle contient des {'services' if type_cat == 'service' else 'articles'}.", "error")
    else:
        db.session.delete(cat)
        db.session.commit()
        flash(f"Catégorie {cat.nom} supprimée avec succès.", "success")
        
    tab = 'services' if type_cat == 'service' else 'articles'
    return redirect(url_for('parametres.index', tab=tab))

@parametres_bp.route('/stock/update', methods=['POST'])
@login_required
def update_stock():
    if not current_user.has_permission('parametres_stock'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    id = request.form.get('id')
    nouveau_stock = int(request.form.get('stock'))
    
    article = Article.query.get(id)
    if not article:
        flash("Article introuvable", "error")
        return redirect(url_for('parametres.index'))
    
    # Bloquer la mise à jour de stock pour les services
    if article.type_article == 'service':
        flash(f"Impossible de modifier le stock d'un service ({article.nom})", "error")
        return redirect(url_for('parametres.index'))
    
    article.stock = nouveau_stock
    db.session.commit()
    
    flash(f"Stock mis à jour pour {article.nom}", "success")
    return redirect(url_for('parametres.index'))

# --- ENTREPRISE ---
@parametres_bp.route('/entreprise/update', methods=['POST'])
@login_required
def update_entreprise():
    if not current_user.has_permission('parametres_entreprise'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
    
    entreprise = Entreprise.query.first()
    if not entreprise:
        entreprise = Entreprise()
        db.session.add(entreprise)
    
    entreprise.nom = request.form.get('nom')
    entreprise.adresse = request.form.get('adresse')
    entreprise.telephone = request.form.get('telephone')
    entreprise.email = request.form.get('email')
    entreprise.site_web = request.form.get('site_web')
    entreprise.note_pied_page = request.form.get('note_pied_page')
    entreprise.taxe_active = request.form.get('taxe_active') == '1'
    taux_raw = request.form.get('taux_taxe', '0').replace(',', '.')
    try:
        entreprise.taux_taxe = float(taux_raw)
    except (ValueError, TypeError):
        entreprise.taux_taxe = 0

    # Gestion des modes de paiement
    modes = request.form.getlist('modes_paiement[]')
    # Filtrer les valeurs vides et dédupliquer tout en conservant l'ordre
    seen = set()
    modes_clean = []
    for m in modes:
        m = m.strip()
        if m and m not in seen:
            seen.add(m)
            modes_clean.append(m)
    entreprise.modes_paiement = modes_clean

    # Gestion du logo
    from werkzeug.utils import secure_filename
    logo = request.files.get('logo')
    if logo and logo.filename:
        # Créer le dossier s'il n'existe pas
        upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'entreprise')
        if not os.path.exists(upload_dir):
            os.makedirs(upload_dir)
            
        filename = secure_filename(f"logo_{logo.filename}")
        logo.save(os.path.join(upload_dir, filename))
        entreprise.logo_path = f"uploads/entreprise/{filename}"
    
    db.session.commit()
    flash("Informations entreprise mises à jour", "success")
    return redirect(url_for('parametres.index', tab='entreprise'))


@parametres_bp.route('/modes-paiement', methods=['GET'])
@login_required
def get_modes_paiement():
    """Retourner la liste des modes de paiement au format JSON (utilisé par JS)."""
    entreprise = Entreprise.query.first()
    if not entreprise:
        return jsonify([])
    return jsonify(entreprise.get_modes_paiement())

# --- UTILISATEURS ---
@parametres_bp.route('/save_utilisateur', methods=['POST'])
@login_required
def save_utilisateur():
    if current_user.role != 'admin':
        flash("Accès refusé. Seul l'administrateur peut gérer les utilisateurs.", "error")
        return redirect(url_for('parametres.index', tab='users'))

    from werkzeug.security import generate_password_hash

    id = request.form.get('id')
    nom = request.form.get('nom')
    email = request.form.get('email')
    password = request.form.get('password')
    permissions_list = request.form.getlist('permissions')
    actif = 'actif' in request.form # Checkbox for activation
    
    # Gestion du rôle admin
    role = request.form.get('role')
    if role == 'admin':
        # All permissions for admin
        permissions_list = ['vente', 'devis', 'parametres', 'admin']
    else:
        role = 'user'

    permissions_str = ",".join(permissions_list)

    if id:
        user = Utilisateur.query.get(id)
        if not user:
            flash("Utilisateur introuvable", "error")
            return redirect(url_for('parametres.index', tab='users'))
        
        # Check uniqueness of name if changed
        if user.nom != nom and Utilisateur.query.filter_by(nom=nom).first():
            flash("Ce nom est déjà utilisé", "error")
            return redirect(url_for('parametres.index', tab='users'))

        user.nom = nom
        user.email = email
        user.role = role
        user.permissions = permissions_str
        user.actif = actif
        
        if password:
            user.mot_de_passe_hash = generate_password_hash(password)
            
        flash(f"Utilisateur {nom} modifié", "success")
    else:
        # Check existing name NO LONGER EMAIL
        if Utilisateur.query.filter_by(nom=nom).first():
            flash("Ce nom est déjà utilisé", "error")
            return redirect(url_for('parametres.index', tab='users'))
            
        hashed_pw = generate_password_hash(password) if password else generate_password_hash('123456') # Default
        
        user = Utilisateur(  # type: ignore
            nom=nom,  # type: ignore
            email=email,  # type: ignore
            mot_de_passe_hash=hashed_pw,  # type: ignore
            role=role,  # type: ignore
            permissions=permissions_str,  # type: ignore
            actif=actif  # type: ignore
        )
        db.session.add(user)
        flash(f"Utilisateur {nom} créé", "success")

    try:


        db.session.commit()


    except Exception as e:


        db.session.rollback()


        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")


    return redirect(url_for('parametres.index', tab='users'))

@parametres_bp.route('/user/<int:id>', methods=['GET'])
@login_required
def get_user(id):
    if current_user.role != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
        
    user = Utilisateur.query.get_or_404(id)
    
    # Parse permissions back to list
    perms = user.permissions.split(',') if user.permissions else []
    
    return jsonify({
        'id': user.id,
        'nom': user.nom,
        'email': user.email,
        'role': user.role,
        'permissions': perms,
        'actif': user.actif
    })

@parametres_bp.route('/save_depense', methods=['POST'])
@login_required
def save_depense():
    """Enregistrer une nouvelle dépense ou entrée"""
    motif = request.form.get('motif')
    try:
        montant = request.form.get('montant', 0, type=int)
    except ValueError:
        flash("Erreur de saisie : Le montant doit être un nombre valide.", "error")
        return redirect(url_for('parametres.index', tab='depenses'))
        
    type_op = request.form.get('type_operation')
    
    if not motif or not montant:
        flash("Motif et montant requis", "error")
        return redirect(url_for('parametres.index', tab='depenses'))
        
    depense = Depense(  # type: ignore
        motif=motif,  # type: ignore
        montant=montant,  # type: ignore
        type_operation=type_op,  # type: ignore
        utilisateur_id=current_user.id,  # type: ignore
        date_operation=datetime.utcnow()  # type: ignore
    )
    
    db.session.add(depense)
    db.session.commit()
    
    flash("Opération enregistrée avec succès", "success")
    return redirect(url_for('parametres.depenses_index'))

# --- CLIENTS ---
@parametres_bp.route('/save_client', methods=['POST'])
@login_required
def save_client():
    if not current_user.has_permission('parametres'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index'))
        
    id = request.form.get('id')
    nom = request.form.get('nom')
    telephone = request.form.get('telephone')
    adresse = request.form.get('adresse')
    cni = request.form.get('cni')
    
    if id:
        client = Client.query.get_or_404(id)
        client.nom = nom
        client.telephone = telephone
        client.adresse = adresse
        client.cni = cni
        flash(f"Client {nom} modifié", "success")
    else:
        client = Client(
            nom=nom,
            telephone=telephone,
            adresse=adresse,
            cni=cni
        )
        db.session.add(client)
        flash(f"Client {nom} créé", "success")
        
    try:

        
        db.session.commit()

        
    except Exception as e:

        
        db.session.rollback()

        
        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

        
    return redirect(url_for('parametres.index', tab='clients'))

@parametres_bp.route('/client/<int:id>', methods=['GET'])
@login_required
def get_client(id):
    client = Client.query.get_or_404(id)
    return jsonify({
        'id': client.id,
        'nom': client.nom,
        'telephone': client.telephone,
        'adresse': client.adresse,
        'cni': client.cni
    })

@parametres_bp.route('/client/delete/<int:id>', methods=['POST'])
@login_required
def delete_client(id):
    if current_user.role != 'admin':
        flash("Action réservée aux administrateurs", "error")
        return redirect(url_for('parametres.index', tab='clients'))
        
    client = Client.query.get_or_404(id)
    # Vérifier si le client a des ventes ou devis
    if client.ventes.count() > 0 or client.devis.count() > 0:
        client.actif = False
        flash(f"Client {client.nom} désactivé (possède des transactions)", "warning")
    else:
        db.session.delete(client)
        flash(f"Client {client.nom} supprimé", "success")
        
    db.session.commit()
    try:

        db.session.commit()

    except Exception as e:

        db.session.rollback()

        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

    return redirect(url_for('parametres.index', tab='clients'))

@parametres_bp.route('/utilisateur/delete/<int:id>', methods=['POST'])
@login_required
def delete_utilisateur(id):
    if current_user.role != 'admin':
        flash("Action réservée aux administrateurs", "error")
        return redirect(url_for('parametres.index', tab='users'))
        
    user = Utilisateur.query.get_or_404(id)
    
    # Empecher la suppression de soi-même ou de l'admin par défaut
    if user.id == current_user.id:
        flash("Vous ne pouvez pas supprimer votre propre compte", "error")
        return redirect(url_for('parametres.index', tab='users'))
        
    if user.nom == 'Moulaye':
        flash("Impossible de supprimer l'administrateur par défaut", "error")
        return redirect(url_for('parametres.index', tab='users'))

    # Verify password
    password = request.form.get('password')
    if password != '135002':
        flash("Mot de passe administrateur incorrect", "error")
        return redirect(url_for('parametres.index', tab='users'))
    
    # Smart delete: Check if user has related data
    has_related_data = (
        user.ventes.count() > 0 or 
        user.devis.count() > 0 or 
        user.depenses.count() > 0
    )
    
    if has_related_data:
        # Soft delete (archive)
        user.actif = False
        flash(f"Utilisateur {user.nom} désactivé (possède des données liées)", "warning")
    else:
        # Hard delete (permanent)
        db.session.delete(user)
        flash(f"Utilisateur {user.nom} définitivement supprimé", "success")
    
    try:

    
        db.session.commit()

    
    except Exception as e:

    
        db.session.rollback()

    
        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

    
    return redirect(url_for('parametres.index', tab='users'))

@parametres_bp.route('/reset_data', methods=['POST'])
@login_required
def reset_data():
    if current_user.role != 'admin':
        flash("Action réservée aux administrateurs", "error")
        return redirect(url_for('parametres.index', tab='reset'))
    
    password = request.form.get('password')
    reset_option = request.form.get('reset_option') # 'all' or 'transactions'
    
    if password != '135002':
        flash("Mot de passe de réinitialisation incorrect", "error")
        return redirect(url_for('parametres.index', tab='reset'))
    
    try:
        # 1. Supprimer les transactions toujours (Ordre important pour les clés étrangères)
        LigneVente.query.delete()
        LigneDevis.query.delete()
        PaiementVente.query.delete()
        Vente.query.delete()
        Devis.query.delete()
        Depense.query.delete()
        Client.query.delete()
        
        # 2. Optionnel: Supprimer Produits et Catégories
        if reset_option == 'all':
            Article.query.delete()
            Categorie.query.delete()
            flash("Toutes les données (y compris produits et catégories) ont été supprimées.", "success")
        else:
            flash("Toutes les transactions et clients ont été supprimés. Les produits et catégories ont été conservés.", "success")
            
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        flash(f"Erreur lors de la réinitialisation : {str(e)}", "error")
        
    return redirect(url_for('parametres.index', tab='reset'))

# --- UTILITAIRES ---
def calculer_statistiques(date_debut=None, date_fin=None, utilisateur_id=None, client_id=None, mode_paiement=None, modes_paiement=None):
    """Calculer les stats sur une période avec filtres optionnels"""
    query = Vente.query
    modes_paiement = modes_paiement or _get_modes_paiement_configures()
    mode_paiement = _normaliser_mode_paiement(mode_paiement, modes_paiement)
    
    # Prise en charge des objets datetime ou des chaînes
    def parse_date(d):
        if isinstance(d, str) and d:
            return datetime.strptime(d, '%Y-%m-%d')
        return d

    start = parse_date(date_debut)
    end = parse_date(date_fin)

    if start:
        query = query.filter(Vente.date_vente >= start)
    if end:
        query = query.filter(Vente.date_vente <= end.replace(hour=23, minute=59, second=59))
        
    if utilisateur_id:
        query = query.filter(Vente.utilisateur_id == utilisateur_id)
    if client_id:
        query = query.filter(Vente.client_id == client_id)
    if mode_paiement:
        query = _filtrer_par_mode_paiement(query, mode_paiement)
        
    stats_query = query.with_entities(
        func.sum(Vente.total_ttc).label('total_ventes'),
        func.sum(Vente.benefice_total).label('total_benefices')
    ).first()
    
    total_ventes = float(stats_query.total_ventes or 0) if stats_query else 0.0
    total_benefices = float(stats_query.total_benefices or 0) if stats_query else 0.0
    
    return {
        'total_ventes': total_ventes,
        'total_achats': total_ventes - total_benefices,
        'total_benefices': total_benefices
    }

# --- AGENTS ---
@parametres_bp.route('/agent/save', methods=['POST'])
@login_required
def save_agent():
    if not current_user.has_permission('parametres'):
        flash("Permission refusée", "error")
        return redirect(url_for('parametres.index', tab='agents'))
    
    id = request.form.get('id')
    nom_complet = request.form.get('nom_complet')
    
    if id:
        agent = Agent.query.get(id)
        if not agent:
            flash("Agent non trouvé", "error")
            return redirect(url_for('parametres.index', tab='agents'))
    else:
        agent = Agent(nom_complet=nom_complet)  # type: ignore
        db.session.add(agent)
        db.session.flush()
        agent.code_barre = f"AGT{agent.id:04d}"

    agent.nom_complet = nom_complet
    agent.telephone = request.form.get('telephone')
    agent.adresse = request.form.get('adresse')
    agent.specialite = request.form.get('specialite')
    
    # Nouveaux champs pour planning
    try:
        if request.form.get('heure_arrivee'):
            agent.heure_arrivee_prevue = datetime.strptime(request.form.get('heure_arrivee'), '%H:%M').time()
        if request.form.get('heure_depart'):
            agent.heure_depart_prevu = datetime.strptime(request.form.get('heure_depart'), '%H:%M').time()
    except Exception as e:
        print(f"Erreur conversion heure: {e}")
        
    agent.jours_travail = ",".join(request.form.getlist('jours'))
    
    # Photo upload
    import os
    from werkzeug.utils import secure_filename
    photo = request.files.get('photo')
    if photo and photo.filename:
        filename = secure_filename(f"{agent.id}_{photo.filename}")
        photo.save(os.path.join(current_app.config['AGENTS_FOLDER'], filename))
        agent.photo_path = f"uploads/agents/{filename}"

    db.session.commit()
    flash(f"Agent {agent.nom_complet} enregistré avec succès", "success")
    return redirect(url_for('parametres.index', tab='agents'))

@parametres_bp.route('/agent/delete/<int:id>', methods=['POST'])
@login_required
def delete_agent(id):
    if current_user.role != 'admin':
        flash("Action réservée aux administrateurs", "error")
        return redirect(url_for('parametres.index', tab='agents'))
        
    agent = Agent.query.get_or_404(id)
    if agent.pointages.count() > 0:
        agent.actif = False
        flash(f"Agent {agent.nom_complet} désactivé (historique de pointages existant)", "warning")
    else:
        db.session.delete(agent)
        flash(f"Agent {agent.nom_complet} supprimé", "success")
        
    try:

        
        db.session.commit()

        
    except Exception as e:

        
        db.session.rollback()

        
        flash(f"Une erreur inattendue est survenue lors de l'enregistrement : {str(e)}", "error")

        
    return redirect(url_for('parametres.index', tab='agents'))

@parametres_bp.route('/agent/card/<int:id>')
@login_required
def telecharger_carte_agent(id):
    agent = Agent.query.get_or_404(id)
    
    import os
    from app.services.pdf_service import PDFService
    from flask import send_file
    service = PDFService()
    
    try:
        filepath = service.generer_carte_agent(id)
        filename = os.path.basename(filepath)
        return send_file(filepath, as_attachment=True, download_name=filename)
    except Exception as e:
        flash(f"Erreur lors de la génération de la carte: {str(e)}", "error")
        return redirect(url_for('parametres.index', tab='agents'))

# --- POINTAGE ---
@parametres_bp.route('/pointage')
@login_required
def pointage_interface():
    """Interface de pointage par code-barre"""
    return render_template('parametres/pointage.html', today=date.today().isoformat())

@parametres_bp.route('/pointage/scan', methods=['POST'])
@login_required
def pointage_scan():
    code_barre = request.json.get('code_barre')
    if not code_barre:
        return jsonify({'success': False, 'message': 'Code-barre requis'}), 400
        
    agent = Agent.query.filter_by(code_barre=code_barre, actif=True).first()
    if not agent:
        return jsonify({'success': False, 'message': 'Agent non trouvé ou inactif'}), 404
        
    aujourdhui = date.today()
    pointage = Pointage.query.filter_by(agent_id=agent.id, date=aujourdhui).first()
    
    now = datetime.now()
    message = ""
    # Nouveau : Récupérer le type explicitement envoyé par le client (arrivee ou depart)
    type_action = request.json.get('type') # 'arrivee' ou 'depart'
    
    if type_action == 'arrivee':
        if not pointage:
            pointage = Pointage(  # type: ignore
                agent_id=agent.id,  # type: ignore
                date=aujourdhui,  # type: ignore
                heure_arrivee=now,  # type: ignore
                statut='present'  # type: ignore
            )
            # Gestion du retard basée sur l'heure prévue de l'agent
            heure_prevue = agent.heure_arrivee_prevue or time(8, 30)
            heure_limite = now.replace(hour=heure_prevue.hour, minute=heure_prevue.minute, second=0, microsecond=0)
            
            if now > heure_limite:
                retard = (now - heure_limite).total_seconds() / 60
                pointage.retard_minutes = int(retard)
                pointage.statut = 'retard'
                message = f"ARRIVÉE à {now.strftime('%H:%M')} (Retard de {int(retard)} min)"
            else:
                message = f"ARRIVÉE à {now.strftime('%H:%M')}"
            db.session.add(pointage)
        else:
            # Si on veut autoriser à écraser l'heure d'arrivée si elle existe déjà
            pointage.heure_arrivee = now
            message = f"ARRIVÉE mise à jour à {now.strftime('%H:%M')}"
            
    elif type_action == 'depart':
        if not pointage:
            # Cas où l'agent oublie de pointer l'arrivée
            pointage = Pointage(agent_id=agent.id, date=aujourdhui, heure_depart=now, statut='present')  # type: ignore
            db.session.add(pointage)
            message = f"DESCENTE à {now.strftime('%H:%M')} (Arrivée non pointée)"
        else:
            pointage.heure_depart = now
            
            # Vérifier si départ anticipé
            heure_dep_prevu = agent.heure_depart_prevu or time(17, 0)
            limite_dep = now.replace(hour=heure_dep_prevu.hour, minute=heure_dep_prevu.minute, second=0, microsecond=0)
            
            if now < limite_dep:
                diff_min = int((limite_dep - now).total_seconds() / 60)
                pointage.depart_anticipe_minutes = diff_min
                message = f"DESCENTE ANTICIPÉE à {now.strftime('%H:%M')} ({diff_min} min avant)"
            else:
                message = f"DESCENTE enregistrée à {now.strftime('%H:%M')}"
            
        # Calcul des heures si les deux sont là
        if pointage.heure_arrivee and pointage.heure_depart:
            delta = pointage.heure_depart - pointage.heure_arrivee
            heures = delta.total_seconds() / 3600
            pointage.heures_travaillees = round(heures, 2)
            if heures > 8:
                pointage.heures_supplementaires = round(heures - 8, 2)
    else:
        # Fallback sur l'ancien système si type non précisé
        if not pointage:
            pointage = Pointage(agent_id=agent.id, date=aujourdhui, heure_arrivee=now, statut='present')  # type: ignore
            db.session.add(pointage)
            message = f"Arrivée automatique à {now.strftime('%H:%M')}"
        else:
            pointage.heure_depart = now
            message = f"Descente automatique à {now.strftime('%H:%M')}"
            
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': message,
        'agent': {
            'nom': agent.nom_complet,
            'photo': agent.photo_path or 'static/img/default-avatar.png',
            'specialite': agent.specialite
        }
    })

@parametres_bp.route('/agent/conge/save', methods=['POST'])
@login_required
def save_agent_conge():
    """Enregistrer un congé pour un ou plusieurs agents"""
    agent_ids = request.form.getlist('agent_ids')
    date_debut_str = request.form.get('date_debut')
    date_fin_str = request.form.get('date_fin')
    motif = request.form.get('motif', 'Congé')
    
    if not agent_ids or not date_debut_str or not date_fin_str:
        flash('Veuillez remplir tous les champs obligatoires.', 'danger')
        return redirect(url_for('parametres.index', tab='agents'))
        
    try:
        date_debut = datetime.strptime(date_debut_str, '%Y-%m-%d').date()
        date_fin = datetime.strptime(date_fin_str, '%Y-%m-%d').date()
        
        for agent_id in agent_ids:
            conge = Conge(  # type: ignore
                agent_id=int(agent_id),  # type: ignore
                date_debut=date_debut,  # type: ignore
                date_fin=date_fin,  # type: ignore
                motif=motif  # type: ignore
            )
            db.session.add(conge)
            
            # Optionnel: On peut aussi créer des pointages "CONGE" pour ces jours
            # pour que le rapport actuel les prenne en compte comme "présents" 
            # (ou au moins pas comme absences fautives)
            curr = date_debut
            while curr <= date_fin:
                # Vérifier si un pointage existe déjà
                p = Pointage.query.filter_by(agent_id=int(agent_id), date=curr).first()
                if not p:
                    p = Pointage(agent_id=int(agent_id), date=curr, statut='CONGE', notes=motif)  # type: ignore
                    db.session.add(p)
                else:
                    p.statut = 'CONGE'
                    p.notes = f"{p.notes or ''} (Congé: {motif})".strip()
                curr += timedelta(days=1)
                
        db.session.commit()
        flash(f'Congé enregistré pour {len(agent_ids)} agent(s).', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Erreur : {str(e)}', 'danger')
        
    return redirect(url_for('parametres.index', tab='agents'))

@parametres_bp.route('/agent/conge/list')
@login_required
def agent_conge_list():
    """Lister les congés (historique)"""
    conges = Conge.query.order_by(Conge.date_debut.desc()).all()
    data = []
    for c in conges:
        data.append({
            'id': c.id,
            'agent': c.agent_rel.nom_complet if c.agent_rel else 'Inconnu',
            'date_debut': c.date_debut.strftime('%d/%m/%Y'),
            'date_fin': c.date_fin.strftime('%d/%m/%Y'),
            'motif': c.motif,
            'date_enregistrement': c.date_enregistrement.strftime('%d/%m/%Y %H:%M')
        })
    return jsonify(data)

@parametres_bp.route('/agent/conge/delete/<int:id>', methods=['POST'])
@login_required
def delete_agent_conge(id):
    """Supprimer un congé et remettre les pointages en 'absent' si nécessaire"""
    conge = Conge.query.get_or_404(id)
    try:
        # On remet les pointages de cette période en 'absent'
        Pointage.query.filter(
            Pointage.agent_id == conge.agent_id,
            Pointage.date >= conge.date_debut,
            Pointage.date <= conge.date_fin,
            Pointage.statut == 'CONGE'
        ).update({Pointage.statut: 'absent'})
        
        db.session.delete(conge)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@parametres_bp.route('/agent/conge/update/<int:id>', methods=['POST'])
@login_required
def update_agent_conge(id):
    """Modifier un congé existant"""
    conge = Conge.query.get_or_404(id)
    date_debut_str = request.form.get('date_debut')
    date_fin_str = request.form.get('date_fin')
    motif = request.form.get('motif')
    
    try:
        old_debut = conge.date_debut
        old_fin = conge.date_fin
        new_debut = datetime.strptime(date_debut_str, '%Y-%m-%d').date()
        new_fin = datetime.strptime(date_fin_str, '%Y-%m-%d').date()
        
        # 1. Remettre en 'absent' les jours de l'ancienne période
        Pointage.query.filter(
            Pointage.agent_id == conge.agent_id,
            Pointage.date >= old_debut,
            Pointage.date <= old_fin,
            Pointage.statut == 'CONGE'
        ).update({Pointage.statut: 'absent'})
        
        # 2. Mettre à jour le congé
        conge.date_debut = new_debut
        conge.date_fin = new_fin
        conge.motif = motif
        
        # 3. Appliquer le statut 'CONGE' sur la nouvelle période
        curr = new_debut
        while curr <= new_fin:
            p = Pointage.query.filter_by(agent_id=conge.agent_id, date=curr).first()
            if not p:
                p = Pointage(agent_id=conge.agent_id, date=curr, statut='CONGE', notes=motif)  # type: ignore
                db.session.add(p)
            else:
                p.statut = 'CONGE'
                p.notes = f"(Modifié) {motif}"
            curr += timedelta(days=1)
            
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@parametres_bp.route('/pointage/logs')
@login_required
def pointage_logs():
    date_str = request.args.get('date', date.today().isoformat())
    target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    
    logs = Pointage.query.filter_by(date=target_date).all()
    
    data = []
    for log in logs:
        data.append({
            'agent': log.agent.nom_complet,
            'arrivee': log.heure_arrivee.strftime('%H:%M') if log.heure_arrivee else '-',
            'depart': log.heure_depart.strftime('%H:%M') if log.heure_depart else '-',
            'statut': log.statut,
            'heures': log.heures_travaillees,
            'supp': log.heures_supplementaires,
            'retard': log.retard_minutes
        })
        
    return jsonify(data)

@parametres_bp.route('/pointage/rapport')
@login_required
def pointage_rapport():
    """Rapport mensuel des pointages"""
    mois = request.args.get('mois', date.today().strftime('%Y-%m'))
    try:
        target_date = datetime.strptime(mois, '%Y-%m').date()
    except ValueError:
        target_date = date.today().replace(day=1)
        
    import calendar
    _, last_day = calendar.monthrange(target_date.year, target_date.month)
    start_month = target_date.replace(day=1)
    end_month = target_date.replace(day=last_day)
    
    # Limite pour les statistiques d'activité (aujourd'hui)
    aujourdhui = date.today()
    limit_stats = min(end_month, aujourdhui)
    
    agents = Agent.query.filter_by(actif=True).all()
    rapport = []
    
    for agent in agents:
        # Jours de travail configurés (0=Lun, 5=Sam)
        jours_agent = [int(x) for x in (agent.jours_travail or "0,1,2,3,4,5").split(',') if x.strip()]
        debut_inscription = (agent.date_creation.date() if agent.date_creation else date(2024, 1, 1))
        
        # 1. Jours Ouvrables du mois (TOUT le mois moins les jours non cochés)
        ouvrables_mois = 0
        curr_o = start_month
        while curr_o <= end_month:
            if curr_o.weekday() in jours_agent:
                ouvrables_mois += 1
            curr_o += timedelta(days=1)
            
        # 2. Stats d'activité du mois (Uniquement depuis l'inscription et jusqu'à aujourd'hui)
        start_m = max(debut_inscription, start_month)
        
        pointages_mois = Pointage.query.filter(
            Pointage.agent_id == agent.id,
            Pointage.date >= start_m,
            Pointage.date <= limit_stats
        ).all()
        p_map_mois = {p.date: p for p in pointages_mois}
        
        dates_presences_mois = []
        dates_absences_mois = []
        dates_retards_mois = []
        dates_anticipes_mois = []
        
        curr = start_m
        while curr <= limit_stats:
            if curr.weekday() in jours_agent:
                if curr in p_map_mois:
                    p = p_map_mois[curr]
                    if p.statut not in ['absent', 'CONGE']:
                        dates_presences_mois.append(curr.strftime('%d/%m'))
                        if (p.retard_minutes or 0) > 0:
                            dates_retards_mois.append(curr.strftime('%d/%m'))
                        if (p.depart_anticipe_minutes or 0) > 0:
                            dates_anticipes_mois.append(curr.strftime('%d/%m'))
                    elif p.statut == 'absent':
                        dates_absences_mois.append(curr.strftime('%d/%m'))
                else:
                    dates_absences_mois.append(curr.strftime('%d/%m'))
            curr += timedelta(days=1)
            
        # 3. Historique complet (depuis inscription)
        all_absences_dates = []
        all_presences_dates = []
        all_retards_dates = []
        all_anticipes_dates = []
        
        tous_pointages = Pointage.query.filter_by(agent_id=agent.id).order_by(Pointage.date.desc()).all()
        dates_validees = set()
        
        for p in tous_pointages:
            if p.statut not in ['absent', 'CONGE']:
                dates_validees.add(p.date)
                all_presences_dates.append(p.date.strftime('%d/%m/%Y'))
                if (p.retard_minutes or 0) > 0:
                    all_retards_dates.append(p.date.strftime('%d/%m/%Y'))
                if (p.depart_anticipe_minutes or 0) > 0:
                    all_anticipes_dates.append(p.date.strftime('%d/%m/%Y'))
        
        curr_h = debut_inscription
        while curr_h <= aujourdhui:
            if curr_h.weekday() in jours_agent and curr_h not in dates_validees:
                if curr_h < aujourdhui:
                    all_absences_dates.append(curr_h.strftime('%d/%m/%Y'))
            curr_h += timedelta(days=1)
            
        rapport.append({
            'agent': agent.nom_complet,
            'specialite': agent.specialite,
            'jours_ouvrables': ouvrables_mois,
            'presences': {
                'count': len(dates_presences_mois),
                'dates': dates_presences_mois,
                'total_hist': len(all_presences_dates),
                'dates_hist': all_presences_dates
            },
            'absences': {
                'count': len(dates_absences_mois),
                'dates': dates_absences_mois,
                'total_hist': len(all_absences_dates),
                'dates_hist': all_absences_dates
            },
            'retards': {
                'count': len(dates_retards_mois),
                'dates': dates_retards_mois,
                'total_hist': len(all_retards_dates),
                'dates_hist': all_retards_dates
            },
            'anticipes': {
                'count': len(dates_anticipes_mois),
                'dates': dates_anticipes_mois,
                'total_hist': len(all_anticipes_dates),
                'dates_hist': all_anticipes_dates
            }
        })
        
    return jsonify({
        'mois': mois,
        'data': rapport
    })

@parametres_bp.route('/pointage/rapport/pdf')
@login_required
def telecharger_rapport_presence():
    """Télécharger le rapport de présence PDF"""
    from app.services.pdf_service import PDFService
    
    # On réutilise la logique du rapport JSON pour avoir les données
    # C'est un peu redondant mais garantit la cohérence
    response = pointage_rapport()
    data = response.get_json()
    
    pdf_service = PDFService()
    filepath = pdf_service.generer_rapport_presence(data['mois'], data['data'])
    
    return send_file(filepath, as_attachment=True)
@parametres_bp.route('/export/articles/pdf')
@login_required
def export_articles_pdf():
    from app.services.pdf_service import PDFService
    articles = Article.query.filter_by(actif=True).order_by(Article.nom).all()
    service = PDFService()
    filepath = service.generer_liste_articles(articles)
    return send_file(filepath, as_attachment=True)

@parametres_bp.route('/export/historique/pdf')
@login_required
def export_historique_pdf():
    from app.services.pdf_service import PDFService
    # Récupérer les mêmes filtres que dans l'index
    date_debut = request.args.get('date_debut')
    date_fin = request.args.get('date_fin')
    client_id = request.args.get('client_id')
    utilisateur_id = request.args.get('utilisateur_id')
    numero_facture = request.args.get('numero_facture')
    mode_paiement = request.args.get('mode_paiement')

    query = Vente.query
    if date_debut:
        query = query.filter(Vente.date_vente >= datetime.strptime(date_debut, '%Y-%m-%d'))
    if date_fin:
        query = query.filter(Vente.date_vente <= datetime.strptime(date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
    if client_id:
        query = query.filter(Vente.client_id == client_id)
    if utilisateur_id:
        query = query.filter(Vente.utilisateur_id == utilisateur_id)
    if numero_facture:
        query = query.filter(Vente.numero_facture.ilike(f"%{numero_facture}%"))
    if mode_paiement:
        query = _filtrer_par_mode_paiement(query, mode_paiement)

    ventes = query.order_by(Vente.date_vente.desc()).all()
    
    total_stats = query.with_entities(
        func.sum(Vente.total_ttc),
        func.sum(Vente.benefice_total)
    ).first()
    
    stats_periode = {
        'total_ventes': float(total_stats[0] or 0),
        'total_benefice': float(total_stats[1] or 0)
    }

    service = PDFService()
    filepath = service.generer_historique_ventes(ventes, request.args, stats_periode)
    return send_file(filepath, as_attachment=True)

@parametres_bp.route('/export/taxes/pdf')
@login_required
def export_taxes_pdf():
    from app.services.pdf_service import PDFService
    date_debut = request.args.get('date_debut')
    date_fin = request.args.get('date_fin')

    query = Vente.query.filter(Vente.montant_taxe > 0)
    if date_debut:
        query = query.filter(Vente.date_vente >= datetime.strptime(date_debut, '%Y-%m-%d'))
    if date_fin:
        query = query.filter(Vente.date_vente <= datetime.strptime(date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
        
    ventes_avec_taxes = query.order_by(Vente.date_vente.desc()).all()
    
    service = PDFService()
    filepath = service.generer_tracabilite_taxes(ventes_avec_taxes, date_debut, date_fin)
    
    return send_file(filepath, as_attachment=True)

@parametres_bp.route('/export/stats/pdf')
@login_required
def export_stats_pdf():
    from app.services.pdf_service import PDFService
    date_debut = request.args.get('date_debut')
    date_fin = request.args.get('date_fin')
    utilisateur_id = request.args.get('utilisateur_id')
    client_id = request.args.get('client_id')
    mode_paiement = request.args.get('mode_paiement')
    modes_paiement = _get_modes_paiement_configures()
    mode_paiement = _normaliser_mode_paiement(mode_paiement, modes_paiement)

    stats = calculer_statistiques(date_debut, date_fin, utilisateur_id, client_id, mode_paiement, modes_paiement)
    
    query = Vente.query
    if date_debut:
        query = query.filter(Vente.date_vente >= datetime.strptime(date_debut, '%Y-%m-%d'))
    if date_fin:
        query = query.filter(Vente.date_vente <= datetime.strptime(date_fin, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
    if client_id:
        query = query.filter(Vente.client_id == client_id)
    if utilisateur_id:
        query = query.filter(Vente.utilisateur_id == utilisateur_id)
    if mode_paiement:
        query = _filtrer_par_mode_paiement(query, mode_paiement)
        
    ventes = query.order_by(Vente.date_vente.desc()).all()

    service = PDFService()
    filepath = service.generer_rapport_stats(stats, ventes, request.args)
    return send_file(filepath, as_attachment=True)
