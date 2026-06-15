"""
Routes pour la page VENTE - Complètes
"""
from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import Article, Categorie, Client, Vente, LigneVente, PaiementVente, Entreprise
from datetime import datetime
import os

vente_bp = Blueprint('vente', __name__)

def _get_modes_paiement_configures():
    entreprise = Entreprise.query.first()
    return entreprise.get_modes_paiement() if entreprise else []


@vente_bp.route('/')
@login_required
def index():
    """Page de vente"""
    if not current_user.has_permission('vente'):
        return "Accès refusé - Contactez l'administrateur", 403
    
    categories = Categorie.query.all()
    # Limit initial load to 50 articles
    articles = Article.query.filter_by(actif=True, type_article='article').order_by(Article.nom).limit(50).all()
    clients = Client.query.filter_by(actif=True).order_by(Client.nom).all()
    entreprise = Entreprise.query.first()
    taxe_active = bool(entreprise and entreprise.taxe_active)
    taux_taxe = float(entreprise.taux_taxe) if (entreprise and entreprise.taux_taxe) else 0
    modes_paiement = entreprise.get_modes_paiement() if entreprise else []
    
    if 'Prêt' not in modes_paiement:
        modes_paiement.append('Prêt')
        
    # Load devis if requested
    load_devis_id = request.args.get('load_devis_id', type=int)
    devis_data = None
    if load_devis_id:
        from app.models import Devis
        devis = Devis.query.get(load_devis_id)
        if devis:
            devis_data = {
                'id': devis.id,
                'client_id': devis.client_id,
                'items': [{
                    'id': l.article_id,
                    'nom': l.article.nom,
                    'prix_vente': float(l.prix_unitaire),
                    'prix_achat': float(l.prix_achat),
                    'quantite': l.quantite,
                    'stock': 999999 if l.article.type_article == 'service' else l.article.stock
                } for l in devis.lignes]
            }
    
    return render_template('vente/index.html',
                         categories=categories,
                         articles=articles,
                         clients=clients,
                         taxe_active=taxe_active,
                         taux_taxe=taux_taxe,
                         modes_paiement=modes_paiement,
                         devis_data=devis_data)

@vente_bp.route('/search_articles')
@login_required
def search_articles():
    """Endpoint pour la recherche dynamique d'articles"""
    if not current_user.has_permission('vente'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403
        
    query = request.args.get('q', '').lower()
    cat_id = request.args.get('cat_id')
    type_article = request.args.get('type_article', 'article')
    
    stmt = Article.query.filter_by(actif=True, type_article=type_article)
    
    if query:
        stmt = stmt.filter(db.or_(
            Article.nom.ilike(f'%{query}%'),
            Article.code_barre.ilike(f'%{query}%')
        ))
    
    if cat_id and cat_id != 'all':
        stmt = stmt.filter(Article.categorie_id == cat_id)
        
    articles = stmt.order_by(Article.nom).limit(50).all()
    return jsonify([a.to_dict() for a in articles])

@vente_bp.route('/create', methods=['POST'])
@login_required
def create_vente():
    """Créer une nouvelle vente"""
    if not current_user.has_permission('vente'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403
    
    try:
        data = request.get_json()
        
        # Build mode_paiement from payments list if not explicitly provided
        paiements_list = data.get('paiements', [])
        if not data.get('mode_paiement') and paiements_list:
            modes = [p.get('mode') for p in paiements_list if p.get('mode')]
            unique_modes = []
            for m in modes:
                if m not in unique_modes:
                    unique_modes.append(m)
            data['mode_paiement'] = "+".join(unique_modes)
            
        # Validation
        if not data.get('mode_paiement'):
            return jsonify({'success': False, 'error': 'Mode de paiement requis'}), 400
        
        if not data.get('articles') or len(data['articles']) == 0:
            return jsonify({'success': False, 'error': 'Panier vide'}), 400
        
        # Générer numéro de facture au format FACT-YYYY-XXXX
        today = datetime.now()
        annee = today.strftime('%Y')
        debut_annee = today.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        nb_ventes_annee = Vente.query.filter(Vente.date_vente >= debut_annee).count()
        numero_facture = f"FACT-{annee}-{nb_ventes_annee + 1:04d}"
        
        devis = None
        client_id = data.get('client_id') or None
        if data.get('devis_id'):
            from app.models import Devis
            devis = Devis.query.get(data.get('devis_id'))
            if devis and not client_id:
                client_id = devis.client_id

        # Créer la vente
        vente = Vente(
            numero_facture=numero_facture,  # type: ignore
            date_vente=datetime.now(),  # type: ignore
            client_id=client_id,  # type: ignore
            utilisateur_id=current_user.id,  # type: ignore
            mode_paiement=data['mode_paiement'],  # type: ignore
            devis_id=data.get('devis_id') or None
        )
        db.session.add(vente)
        db.session.flush()  # Pour obtenir l'ID
        
        if devis:
            devis.statut = 'confirme'
            devis.date_confirmation = datetime.now()
        
        # Récupérer tous les articles en une seule requête
        article_ids = [item['article_id'] for item in data['articles']]
        articles_db = Article.query.filter(Article.id.in_(article_ids)).all()
        articles_map = {a.id: a for a in articles_db}
        
        # Ajouter les lignes et mettre à jour le stock
        total_ht = 0
        benefice_total = 0
        
        for item in data['articles']:
            article_id = item['article_id']
            # Re-fetch article with lock if needed, but for now just ensure fresh state
            article = Article.query.get(article_id)
            
            if not article:
                db.session.rollback()
                return jsonify({'success': False, 'error': f'Article {article_id} introuvable'}), 400
            
            # Vérifier le stock avec précision
            if article.type_article == 'article' and article.stock < item['quantite']:
                db.session.rollback()
                return jsonify({'success': False, 'error': f'Stock insuffisant pour {article.nom} (Disponible: {article.stock})'}), 400
            
            # Créer la ligne de vente avec conversion explicite
            original_prix = float(item.get('original_prix_vente', item['prix_vente']))
            ligne = LigneVente(
                vente_id=vente.id,  # type: ignore
                article_id=article.id,  # type: ignore
                quantite=item['quantite'],  # type: ignore
                prix_unitaire=float(item['prix_vente']),  # type: ignore
                prix_vente_original=original_prix,
                prix_achat=float(item['prix_achat'])  # type: ignore
            )
            db.session.add(ligne)
            
            # Mettre à jour le stock
            if article.type_article == 'article':
                article.stock -= item['quantite']
            
            # Calculer totaux
            total_ht += float(ligne.sous_total)
            benefice_total += float(ligne.benefice)
        
        # Calculer la taxe
        entreprise = Entreprise.query.first()
        taxe_appliquee = data.get('taxe_appliquee', False)
        taux_taxe = float(entreprise.taux_taxe) if (entreprise and entreprise.taxe_active and taxe_appliquee) else 0
        montant_taxe = round(total_ht * taux_taxe / 100)
        
        # Mettre à jour les totaux de la vente
        vente.total_ht = total_ht
        vente.taux_taxe_applique = taux_taxe
        vente.montant_taxe = montant_taxe
        vente.total_ttc = total_ht + montant_taxe
        vente.benefice_total = benefice_total
        
        # Enregistrer les tranches de paiement et calculer le montant du prêt
        montant_pret = 0
        for p_data in paiements_list:
            mode = p_data.get('mode')
            montant = float(p_data.get('montant') or 0)
            if mode == 'Prêt':
                montant_pret += montant
            
            paiement = PaiementVente(
                vente_id=vente.id,  # type: ignore
                mode=mode,  # type: ignore
                montant=montant  # type: ignore
            )
            db.session.add(paiement)
            
        vente.montant_pret = montant_pret
        
        db.session.commit()
        
        # La génération du PDF est différée (lazy) pour accélérer la validation de la vente.
        # Le PDF sera généré automatiquement la première fois qu'il sera téléchargé ou affiché.
        # voir telecharger_facture()

        
        return jsonify({
            'success': True,
            'vente_id': vente.id,
            'numero_facture': vente.numero_facture,
            'pdf_url': f'/vente/facture/{vente.id}',
            'whatsapp_url': f'/vente/whatsapp/{vente.id}'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@vente_bp.route('/update_image/<int:article_id>', methods=['POST'])
@login_required
def update_image(article_id):
    """Mettre à jour ou supprimer l'image d'un article rapidement"""
    if not current_user.has_permission('vente') and not current_user.has_permission('parametres_articles'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403
    
    article = Article.query.get_or_404(article_id)
    
    # Handle deletion
    if request.form.get('action') == 'delete':
        article.image_path = None
        db.session.commit()
        return jsonify({'success': True, 'message': 'Image supprimée'})
        
    # Handle upload
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'Aucune image envoyée'}), 400
        
    file = request.files['image']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'Fichier vide'}), 400
        
    from werkzeug.utils import secure_filename
    from flask import current_app
    
    upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', 'articles')
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
    
    filename = secure_filename(f"art_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
    file.save(os.path.join(upload_dir, filename))
    article.image_path = f"uploads/articles/{filename}"
    db.session.commit()
    
    return jsonify({
        'success': True, 
        'image_url': url_for('static', filename=article.image_path),
        'message': 'Image mise à jour'
    })

@vente_bp.route('/facture/<int:vente_id>')
@login_required
def telecharger_facture(vente_id):
    """Afficher ou télécharger la facture"""
    vente = Vente.query.get_or_404(vente_id)
    
    # Si téléchargement ou PDF brut demandé
    if request.args.get('download') or request.args.get('raw'):
        if not vente.fichier_pdf or not os.path.exists(vente.fichier_pdf):
            # Régénérer si absent
            try:
                from app.services.pdf_service import PDFService
                pdf_service = PDFService()
                pdf_path = pdf_service.generer_facture(vente.id)
                vente.fichier_pdf = pdf_path
                db.session.commit()
            except Exception:
                return "Facture non trouvée et régénération impossible", 404
        
        return send_file(
            vente.fichier_pdf,
            as_attachment=True if request.args.get('download') else False,
            download_name=f"{vente.numero_facture}.pdf",
            mimetype='application/pdf'
        )
    
    # Rendu HTML avec bouton de retour
    from app.models import Entreprise
    entreprise = Entreprise.query.first()
    # Message WhatsApp détaillé (sans aucun lien)
    details_lignes = []
    total_brut = 0
    total_remises = 0
    
    for ligne in vente.lignes:
        nom = ligne.article.nom
        if ligne.article.type_article == 'service':
            nom += " (Service)"
            
        details_lignes.append(f"• {nom} x {ligne.quantite} : {int(ligne.sous_total)} FCFA")
        
        original_prix = float(ligne.prix_vente_original if getattr(ligne, 'prix_vente_original', None) is not None else ligne.article.prix_vente)
        remise_unitaire = original_prix - float(ligne.prix_unitaire)
        if remise_unitaire > 0:
            details_lignes.append(f"  (Remise : -{int(remise_unitaire * ligne.quantite)} FCFA)")
            total_remises += remise_unitaire * ligne.quantite
            
        total_brut += original_prix * ligne.quantite
        
    details_text = "\n".join(details_lignes)
    
    if total_remises > 0:
        totaux_text = f"Total Brut : {int(total_brut)} FCFA\nRemise : -{int(total_remises)} FCFA"
        if vente.montant_taxe and float(vente.montant_taxe) > 0:
            totaux_text += f"\nSous-total HT : {int(vente.total_ht)} FCFA"
            totaux_text += f"\nTVA ({vente.taux_taxe_applique}%) : +{int(vente.montant_taxe)} FCFA"
            totaux_text += f"\nTOTAL TTC : {int(vente.total_ttc)} FCFA"
        else:
            totaux_text += f"\nTOTAL NET : {int(vente.total_ttc)} FCFA"
    else:
        if vente.montant_taxe and float(vente.montant_taxe) > 0:
            totaux_text = f"Sous-total HT : {int(vente.total_ht)} FCFA\nTVA ({vente.taux_taxe_applique}%) : +{int(vente.montant_taxe)} FCFA\nTOTAL TTC : {int(vente.total_ttc)} FCFA"
        else:
            totaux_text = f"TOTAL : {int(vente.total_ttc)} FCFA"
        
    solde_text = ""
    if vente.montant_pret and float(vente.montant_pret) > 0:
        solde_text = f"\nSolde restant à régler : {int(vente.montant_pret)} FCFA"
        
    client_nom = vente.client.nom if vente.client else "Client"
    message = f"Bonjour {client_nom},\n\nVoici le détail de votre facture {vente.numero_facture} du {vente.date_vente.strftime('%d/%m/%Y')} :\n\n{details_text}\n\n----------------------------------\n{totaux_text}\n----------------------------------\nMode de paiement : {vente.mode_paiement.replace('_', ' ').title()}{solde_text}\n\nMerci pour votre confiance !"
    
    import urllib.parse
    
    # Nettoyage et formatage du numéro de téléphone
    telephone_clean = ""
    if vente.client and vente.client.telephone:
        tel = ''.join(c for c in vente.client.telephone if c.isdigit())
        if len(tel) == 9 and tel.startswith(('7', '3')):
            telephone_clean = "221" + tel  # Sénégal
        elif len(tel) == 8 and tel.startswith(('7', '6')):
            telephone_clean = "223" + tel  # Mali
        else:
            telephone_clean = tel
            
    if telephone_clean:
        whatsapp_url = f"https://wa.me/{telephone_clean}?text={urllib.parse.quote(message)}"
    else:
        whatsapp_url = f"https://wa.me/?text={urllib.parse.quote(message)}"

    retour_url = request.args.get('retour') or url_for('vente.index')
    if not retour_url.startswith('/') or retour_url.startswith('//'):
        retour_url = url_for('vente.index')
        
    return render_template('vente/facture_view.html', vente=vente, entreprise=entreprise, whatsapp_url=whatsapp_url, retour_url=retour_url)

@vente_bp.route('/whatsapp/<int:vente_id>')
@login_required
def partager_whatsapp(vente_id):
    """Générer lien de partage WhatsApp avec message détaillé"""
    vente = Vente.query.get_or_404(vente_id)
    
    import urllib.parse
    
    # Construire le message détaillé (identique à la vue facture)
    details_lignes = []
    total_brut = 0
    total_remises = 0
    
    for ligne in vente.lignes:
        nom = ligne.article.nom
        if ligne.article.type_article == 'service':
            nom += " (Service)"
            
        details_lignes.append(f"• {nom} x {ligne.quantite} : {int(ligne.sous_total)} FCFA")
        
        original_prix = float(ligne.prix_vente_original if getattr(ligne, 'prix_vente_original', None) is not None else ligne.article.prix_vente)
        remise_unitaire = original_prix - float(ligne.prix_unitaire)
        if remise_unitaire > 0:
            details_lignes.append(f"  (Remise : -{int(remise_unitaire * ligne.quantite)} FCFA)")
            total_remises += remise_unitaire * ligne.quantite
            
        total_brut += original_prix * ligne.quantite
        
    details_text = "\n".join(details_lignes)
    
    if total_remises > 0:
        totaux_text = f"Total Brut : {int(total_brut)} FCFA\nRemise : -{int(total_remises)} FCFA"
        if vente.montant_taxe and float(vente.montant_taxe) > 0:
            totaux_text += f"\nSous-total HT : {int(vente.total_ht)} FCFA"
            totaux_text += f"\nTVA ({vente.taux_taxe_applique}%) : +{int(vente.montant_taxe)} FCFA"
            totaux_text += f"\nTOTAL TTC : {int(vente.total_ttc)} FCFA"
        else:
            totaux_text += f"\nTOTAL NET : {int(vente.total_ttc)} FCFA"
    else:
        if vente.montant_taxe and float(vente.montant_taxe) > 0:
            totaux_text = f"Sous-total HT : {int(vente.total_ht)} FCFA\nTVA ({vente.taux_taxe_applique}%) : +{int(vente.montant_taxe)} FCFA\nTOTAL TTC : {int(vente.total_ttc)} FCFA"
        else:
            totaux_text = f"TOTAL : {int(vente.total_ttc)} FCFA"
        
    solde_text = ""
    if vente.montant_pret and float(vente.montant_pret) > 0:
        solde_text = f"\nSolde restant à régler : {int(vente.montant_pret)} FCFA"
        
    client_nom = vente.client.nom if vente.client else "Client"
    message = f"Bonjour {client_nom},\n\nVoici le détail de votre facture {vente.numero_facture} du {vente.date_vente.strftime('%d/%m/%Y')} :\n\n{details_text}\n\n----------------------------------\n{totaux_text}\n----------------------------------\nMode de paiement : {vente.mode_paiement.replace('_', ' ').title()}{solde_text}\n\nMerci pour votre confiance !"
    
    # Nettoyage et formatage du numéro de téléphone
    telephone_clean = ""
    if vente.client and vente.client.telephone:
        tel = ''.join(c for c in vente.client.telephone if c.isdigit())
        if len(tel) == 9 and tel.startswith(('7', '3')):
            telephone_clean = "221" + tel  # Sénégal
        elif len(tel) == 8 and tel.startswith(('7', '6')):
            telephone_clean = "223" + tel  # Mali
        else:
            telephone_clean = tel
            
    if telephone_clean:
        whatsapp_url = f"https://wa.me/{telephone_clean}?text={urllib.parse.quote(message)}"
    else:
        whatsapp_url = f"https://wa.me/?text={urllib.parse.quote(message)}"
    
    return render_template('vente/whatsapp.html', 
                         vente=vente,
                         whatsapp_url=whatsapp_url,
                         message_whatsapp=urllib.parse.quote(message))

@vente_bp.route('/api/client/create', methods=['POST'])
@login_required
def api_create_client():
    """Créer un nouveau client depuis l'écran de paiement"""
    if not current_user.has_permission('vente'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403
    
    data = request.get_json()
    nom = (data.get('nom') or '').strip()
    telephone = (data.get('telephone') or '').strip()
    adresse = (data.get('adresse') or '').strip()
    cni = (data.get('cni') or '').strip()
    
    if not nom:
        return jsonify({'success': False, 'error': 'Le nom est requis'}), 400
    
    client = Client(
        nom=nom,  # type: ignore
        telephone=telephone or None,  # type: ignore
        adresse=adresse or None,  # type: ignore
        cni=cni or None  # type: ignore
    )
    db.session.add(client)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'client': {'id': client.id, 'nom': client.nom}
    })

@vente_bp.route('/prets')
@login_required
def liste_prets():
    if not current_user.has_permission('vente'):
        return "Accès refusé", 403
        
    # Query all sales with outstanding loan
    ventes_pret = Vente.query.filter(Vente.montant_pret > 0).order_by(Vente.date_vente.desc()).all()
    modes_paiement = _get_modes_paiement_configures()
    modes_remboursement = [mode for mode in modes_paiement if mode != 'Prêt'] or modes_paiement
    
    # Group by client
    prets_par_client = {}
    for v in ventes_pret:
        client = v.client
        client_id = client.id if client else 0
        client_nom = client.nom if client else "Client Anonyme"
        client_telephone = client.telephone if client else "-"
        
        if client_id not in prets_par_client:
            prets_par_client[client_id] = {
                'client_nom': client_nom,
                'client_telephone': client_telephone,
                'total_du': 0.0,
                'ventes': []
            }
            
        prets_par_client[client_id]['total_du'] += float(v.montant_pret)
        prets_par_client[client_id]['ventes'].append(v)

    # Historique des prêts entièrement remboursés (montant_pret == 0 et mode contient "Prêt")
    prets_rembourses = (Vente.query
        .join(PaiementVente, Vente.id == PaiementVente.vente_id)
        .filter(
            Vente.montant_pret == 0,
            Vente.mode_paiement.ilike('%Prêt%')
        )
        .order_by(Vente.date_vente.desc())
        .distinct()
        .all())

    # Clients pour le formulaire nouvelle créance
    clients = Client.query.filter_by(actif=True).order_by(Client.nom).all()
    clients_data = [{'id': c.id, 'nom': c.nom, 'telephone': c.telephone or ''} for c in clients]
        
    return render_template('vente/prets.html',
                           prets_par_client=prets_par_client,
                           prets_rembourses=prets_rembourses,
                           modes_remboursement=modes_remboursement,
                           clients=clients,
                           clients_data=clients_data)

@vente_bp.route('/pret/paye/<int:vente_id>', methods=['POST'])
@login_required
def payer_pret(vente_id):
    if not current_user.has_permission('vente'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403
        
    vente = Vente.query.get_or_404(vente_id)
    montant_paye = float(request.form.get('montant') or 0)
    mode = request.form.get('mode')
    modes_paiement = _get_modes_paiement_configures()
    
    if montant_paye <= 0:
        flash("Le montant doit être supérieur à 0", "error")
        return redirect(url_for('vente.liste_prets'))
        
    if montant_paye > float(vente.montant_pret):
        flash(f"Le montant ne peut pas dépasser le solde restant dû ({int(vente.montant_pret)} FCFA)", "error")
        return redirect(url_for('vente.liste_prets'))

    if not mode or mode not in modes_paiement:
        flash("Sélectionnez un moyen de paiement configuré.", "error")
        return redirect(url_for('vente.liste_prets'))
        
    # Enregistrer le paiement
    paiement = PaiementVente(
        vente_id=vente.id,  # type: ignore
        mode=mode,  # type: ignore
        montant=montant_paye  # type: ignore
    )
    db.session.add(paiement)
    
    # Mettre à jour le montant restant
    vente.montant_pret = float(vente.montant_pret) - montant_paye
    db.session.commit()
    
    # Régénérer la facture PDF pour refléter le nouveau solde
    try:
        from app.services.pdf_service import PDFService
        pdf_service = PDFService()
        pdf_path = pdf_service.generer_facture(vente.id)
        vente.fichier_pdf = pdf_path
        db.session.commit()
    except Exception as e:
        pass
        
    flash(f"Paiement de {int(montant_paye)} FCFA enregistré pour la facture {vente.numero_facture}.", "success")
    return redirect(url_for('vente.liste_prets'))

@vente_bp.route('/creance/create', methods=['POST'])
@login_required
def create_creance():
    """Créer une vente-créance depuis la page Paiement Prêt.
    Les lignes référencent de vrais articles/services avec quantité et prix unitaire.
    La totalité est enregistrée en mode Prêt (montant_pret = total).
    """
    if not current_user.has_permission('vente'):
        return jsonify({'success': False, 'error': 'Accès refusé'}), 403

    try:
        data = request.get_json()
        client_id = data.get('client_id')
        lignes    = data.get('lignes', [])   # [{article_id, nom, quantite, prix_unitaire}]
        note = (data.get('note') or '').strip()

        if not client_id:
            return jsonify({'success': False, 'error': 'Client requis'}), 400
        if not lignes:
            return jsonify({'success': False, 'error': 'Au moins un article requis'}), 400

        # Calculer le total
        total = sum(float(l.get('prix_unitaire', 0)) * int(l.get('quantite', 1)) for l in lignes)
        if total <= 0:
            return jsonify({'success': False, 'error': 'Le montant total doit être positif'}), 400

        # Générer numéro de facture
        today = datetime.now()
        annee = today.strftime('%Y')
        debut_annee = today.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        nb_ventes_annee = Vente.query.filter(Vente.date_vente >= debut_annee).count()
        numero_facture = f"CREA-{annee}-{nb_ventes_annee + 1:04d}"

        # Créer la vente avec mode Prêt
        vente = Vente(
            numero_facture=numero_facture,  # type: ignore
            date_vente=datetime.now(),      # type: ignore
            client_id=client_id,            # type: ignore
            utilisateur_id=current_user.id, # type: ignore
            mode_paiement='Prêt'            # type: ignore
        )
        db.session.add(vente)
        db.session.flush()

        total_ht = 0.0
        benefice_total = 0.0

        for ligne_data in lignes:
            article_id   = int(ligne_data.get('article_id', 0))
            quantite     = int(ligne_data.get('quantite', 1))
            prix_unitaire = float(ligne_data.get('prix_unitaire', 0))

            if quantite <= 0 or prix_unitaire < 0:
                continue

            # Récupérer l'article réel
            art = Article.query.get(article_id)
            if not art:
                db.session.rollback()
                return jsonify({'success': False, 'error': f'Article introuvable (id={article_id})'}), 400

            # Vérifier le stock pour les articles physiques
            if art.type_article == 'article' and art.stock < quantite:
                db.session.rollback()
                return jsonify({'success': False, 'error': f'Stock insuffisant pour "{art.nom}" (disponible: {art.stock})'}), 400

            # Créer la ligne de vente
            ligne = LigneVente(
                vente_id=vente.id,                              # type: ignore
                article_id=art.id,                              # type: ignore
                quantite=quantite,                              # type: ignore
                prix_unitaire=prix_unitaire,                    # type: ignore
                prix_vente_original=float(art.prix_vente),     # type: ignore
                prix_achat=float(art.prix_achat)               # type: ignore
            )
            db.session.add(ligne)

            # Déduire le stock pour les articles physiques
            if art.type_article == 'article':
                art.stock -= quantite

            sous_total = prix_unitaire * quantite
            total_ht += sous_total
            benefice_total += (prix_unitaire - float(art.prix_achat)) * quantite

        # Ajouter note comme ligne si présente
        if note:
            # Stocker la note dans le mode de paiement étendu
            vente.mode_paiement = f'Prêt'  # type: ignore

        # Totaux
        vente.total_ht        = total_ht       # type: ignore
        vente.total_ttc       = total_ht       # type: ignore
        vente.benefice_total  = benefice_total # type: ignore
        vente.montant_pret    = total_ht       # type: ignore  # Tout le montant est dû
        vente.taux_taxe_applique = 0           # type: ignore
        vente.montant_taxe    = 0              # type: ignore

        # Enregistrer un PaiementVente de type Prêt pour le suivi
        paiement = PaiementVente(
            vente_id=vente.id,   # type: ignore
            mode='Prêt',         # type: ignore
            montant=total_ht     # type: ignore
        )
        db.session.add(paiement)

        db.session.commit()

        return jsonify({
            'success': True,
            'vente_id': vente.id,
            'numero_facture': vente.numero_facture,
            'total': total_ht
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
