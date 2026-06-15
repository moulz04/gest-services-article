"""
Routes pour la page DEVIS - Complètes
"""
from flask import Blueprint, render_template, request, jsonify, send_file, flash, redirect, url_for
from flask_login import login_required, current_user
from app import db
from app.models import Devis, LigneDevis, Client, Article, Entreprise, Vente, LigneVente
from datetime import datetime
from sqlalchemy import or_
import os

devis_bp = Blueprint('devis', __name__)

@devis_bp.route('/')
@login_required
def index():
    """Page des devis"""
    if not current_user.has_permission('devis'):
        flash("Accès refusé", "error")
        return redirect(url_for('main.index'))
    
    page = request.args.get('page', 1, type=int)
    search_query = request.args.get('q', '')
    historique = request.args.get('historique') == '1'
    per_page = 20
    
    query = Devis.query.join(Client).order_by(Devis.date_creation.desc())
    if historique:
        query = query.filter(Devis.statut.in_(['confirme', 'annule']))
    else:
        query = query.filter(Devis.statut.in_(['brouillon', 'envoye']))
    
    if search_query:
        query = query.filter(
            or_(
                Devis.numero_devis.ilike(f'%{search_query}%'),
                Client.nom.ilike(f'%{search_query}%')
            )
        )
    
    devis_pagination = query.paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    articles = Article.query.filter_by(actif=True).all()
    clients = Client.query.filter_by(actif=True).order_by(Client.nom).all()
    entreprise = Entreprise.query.first()
    taxe_active = bool(entreprise and entreprise.taxe_active)
    taux_taxe = float(entreprise.taux_taxe) if (entreprise and entreprise.taux_taxe) else 0
    tous_devis = Devis.query.all()
    devis_en_cours = [d for d in tous_devis if d.statut in ['brouillon', 'envoye']]
    devis_confirmes = [d for d in tous_devis if d.statut == 'confirme']
    devis_annules = [d for d in tous_devis if d.statut == 'annule']
    devis_stats = {
        'en_cours_count': len(devis_en_cours),
        'confirmes_count': len(devis_confirmes),
        'annules_count': len(devis_annules),
        'montant_en_cours': sum(float(d.total_ttc or 0) for d in devis_en_cours),
        'benefice_en_cours': sum(float(d.benefice_total or 0) for d in devis_en_cours),
        'montant_confirmes': sum(float(d.total_ttc or 0) for d in devis_confirmes),
        'benefice_confirmes': sum(float(d.benefice_total or 0) for d in devis_confirmes)
    }
    
    return render_template('devis/index.html',
                         devis_list=devis_pagination.items,
                         total_pages=devis_pagination.pages,
                         current_page=page,
                         search_query=search_query,
                         articles=articles,
                         clients=clients,
                         taxe_active=taxe_active,
                         taux_taxe=taux_taxe,
                         historique=historique,
                         devis_stats=devis_stats)

@devis_bp.route('/create', methods=['POST'])
@login_required
def create_devis():
    """Créer un nouveau devis"""
    try:
        data = request.get_json()
        
        if not data.get('client_id') or not data.get('items'):
            return jsonify({'success': False, 'error': 'Données invalides'}), 400
        
        # Générer numéro devis
        today = datetime.now()
        count = Devis.query.filter(
            Devis.date_creation >= today.replace(hour=0, minute=0, second=0)
        ).count() + 1
        numero = f"DEVIS-{today.strftime('%Y%m%d')}-{count:03d}"
        
        devis = Devis(
            numero_devis=numero,
            client_id=data['client_id'],
            utilisateur_id=current_user.id,
            statut='brouillon'
        )
        db.session.add(devis)
        db.session.flush()
        
        for item in data['items']:
            article = Article.query.get(item['id'])
            if article:
                original_prix = float(item.get('original_prix_vente', item['prix_vente']))
                ligne = LigneDevis(
                    devis_id=devis.id,
                    article_id=article.id,
                    quantite=item['quantite'],
                    prix_unitaire=float(item['prix_vente']),
                    prix_vente_original=original_prix,
                    prix_achat=float(item.get('prix_achat') or article.prix_achat)
                )
                db.session.add(ligne)
        
        db.session.flush()
        devis.calculer_totaux()
        
        # Calcul de la taxe
        entreprise = Entreprise.query.first()
        taxe_appliquee = data.get('taxe_appliquee', False)
        taux_taxe = float(entreprise.taux_taxe) if (entreprise and entreprise.taxe_active and taxe_appliquee) else 0
        montant_taxe = round(float(devis.total_ht) * taux_taxe / 100)
        
        devis.taux_taxe_applique = taux_taxe
        devis.montant_taxe = montant_taxe
        devis.total_ttc = float(devis.total_ht) + montant_taxe
        
        # Générer PDF
        from app.services.pdf_service import PDFService
        pdf_path = PDFService().generer_devis(devis.id)
        devis.fichier_pdf = pdf_path
        
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'id': devis.id,
            'whatsapp_url': f'/devis/whatsapp/{devis.id}'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@devis_bp.route('/<int:devis_id>')
@login_required
def get_devis(devis_id):
    """Récupérer les données d'un devis au format JSON"""
    devis = Devis.query.get_or_404(devis_id)
    
    lignes = []
    for l in devis.lignes:
        lignes.append({
            'id': l.article_id,
            'nom': l.article.nom,
            'quantite': l.quantite,
            'prix_unitaire': float(l.prix_unitaire),
            'prix_achat': float(l.prix_achat)
        })
        
    return jsonify({
        'id': devis.id,
        'client_id': devis.client_id,
        'statut': devis.statut,
        'total_ttc': float(devis.total_ttc),
        'items': lignes
    })

@devis_bp.route('/<int:devis_id>/update', methods=['POST'])
@login_required
def update_devis(devis_id):
    """Mettre à jour un devis existant"""
    devis = Devis.query.get_or_404(devis_id)
    
    if devis.statut != 'brouillon' and devis.statut != 'envoye':
        return jsonify({'success': False, 'error': 'Ce devis ne peut plus être modifié'}), 400
        
    try:
        data = request.get_json()
        
        if not data.get('client_id') or not data.get('items'):
            return jsonify({'success': False, 'error': 'Données invalides'}), 400
            
        devis.client_id = data['client_id']
        
        # Supprimer anciennes lignes
        for ligne in devis.lignes:
            db.session.delete(ligne)
        
        # Ajouter nouvelles lignes
        for item in data['items']:
            article = Article.query.get(item['id'])
            if article:
                original_prix = float(item.get('original_prix_vente', item['prix_vente']))
                ligne = LigneDevis(
                    devis_id=devis.id,
                    article_id=article.id,
                    quantite=item['quantite'],
                    prix_unitaire=float(item['prix_vente']),
                    prix_vente_original=original_prix,
                    prix_achat=float(item.get('prix_achat') or article.prix_achat)
                )
                db.session.add(ligne)
        
        db.session.flush()
        devis.calculer_totaux()
        
        # Recalcul de la taxe
        entreprise = Entreprise.query.first()
        taxe_appliquee = data.get('taxe_appliquee', False)
        taux_taxe = float(entreprise.taux_taxe) if (entreprise and entreprise.taxe_active and taxe_appliquee) else 0
        montant_taxe = round(float(devis.total_ht) * taux_taxe / 100)
        
        devis.taux_taxe_applique = taux_taxe
        devis.montant_taxe = montant_taxe
        devis.total_ttc = float(devis.total_ht) + montant_taxe
        
        # Régénérer PDF
        from app.services.pdf_service import PDFService
        pdf_path = PDFService().generer_devis(devis.id)
        devis.fichier_pdf = pdf_path
        
        db.session.commit()
        return jsonify({
            'success': True,
            'whatsapp_url': f'/devis/whatsapp/{devis.id}'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@devis_bp.route('/<int:devis_id>/confirm', methods=['POST'])
@login_required
def confirm_devis(devis_id):
    """Transformer devis en vente"""
    devis = Devis.query.get_or_404(devis_id)
    
    if devis.statut == 'confirme':
        return jsonify({'success': False, 'error': 'Déjà confirmé'}), 400
    
    try:
        entreprise = Entreprise.query.first()
        modes_paiement = entreprise.get_modes_paiement() if entreprise else []
        if not modes_paiement:
            return jsonify({'success': False, 'error': 'Configurez au moins un moyen de paiement dans Entreprise.'}), 400

        # Créer la vente associée
        today = datetime.now()
        numero_facture = f"FACT-{today.strftime('%Y%m%d')}-{Vente.query.filter(Vente.date_vente >= today.replace(hour=0, minute=0, second=0)).count() + 1:04d}"
        
        vente = Vente(
            numero_facture=numero_facture,
            date_vente=datetime.now(),
            client_id=devis.client_id,
            utilisateur_id=current_user.id,
            mode_paiement=modes_paiement[0],
            devis_id=devis.id,
            total_ht=devis.total_ht,
            total_ttc=devis.total_ttc,
            benefice_total=devis.benefice_total
        )
        db.session.add(vente)
        db.session.flush()
        
        # Copier les lignes
        for ligne_devis in devis.lignes:
            article = Article.query.get(ligne_devis.article_id)
            
            # Vérifier que l'article existe toujours
            if not article:
                db.session.rollback()
                return jsonify({'success': False, 'error': f"Article introuvable (id={ligne_devis.article_id})"}), 400
            
            # Vérifier stock
            if article.type_article == 'article' and article.stock < ligne_devis.quantite:
                db.session.rollback()
                return jsonify({'success': False, 'error': f"Stock insuffisant pour {article.nom}"}), 400
            
            # Déduire stock (uniquement pour les articles physiques)
            if article.type_article == 'article':
                article.stock -= ligne_devis.quantite
            
            ligne_vente = LigneVente(
                vente_id=vente.id,
                article_id=ligne_devis.article_id,
                quantite=ligne_devis.quantite,
                prix_unitaire=float(ligne_devis.prix_unitaire),
                prix_achat=float(ligne_devis.prix_achat)
            )
            db.session.add(ligne_vente)
        
        # Mettre à jour devis
        devis.statut = 'confirme'
        devis.date_confirmation = datetime.now()
        
        # Générer facture
        from app.services.pdf_service import PDFService
        pdf_path = PDFService().generer_facture(vente.id)
        vente.fichier_pdf = pdf_path
        
        db.session.commit()
        return jsonify({'success': True, 'vente_id': vente.id})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@devis_bp.route('/<int:devis_id>/cancel', methods=['POST'])
@login_required
def cancel_devis(devis_id):
    devis = Devis.query.get_or_404(devis_id)
    devis.statut = 'annule'
    db.session.commit()
    return jsonify({'success': True})

@devis_bp.route('/pdf/<int:devis_id>')
@login_required
def voir_pdf(devis_id):
    devis = Devis.query.get_or_404(devis_id)
    if not devis.fichier_pdf or not os.path.exists(devis.fichier_pdf):
        # Regénérer si manquant
        from app.services.pdf_service import PDFService
        devis.fichier_pdf = PDFService().generer_devis(devis.id)
        db.session.commit()
    
    return send_file(
        devis.fichier_pdf,
        as_attachment=False,  # Afficher dans le navigateur
        mimetype='application/pdf'
    )

@devis_bp.route('/whatsapp/<int:devis_id>')
@login_required
def partager_whatsapp(devis_id):
    """Générer lien de partage WhatsApp avec message détaillé pour le devis"""
    devis = Devis.query.get_or_404(devis_id)
    
    import urllib.parse
    
    # Construire le message détaillé
    details_lignes = []
    total_brut = 0
    total_remises = 0
    
    for ligne in devis.lignes:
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
        if devis.montant_taxe and float(devis.montant_taxe) > 0:
            totaux_text += f"\nSous-total HT : {int(devis.total_ht)} FCFA"
            totaux_text += f"\nTVA ({devis.taux_taxe_applique}%) : +{int(devis.montant_taxe)} FCFA"
            totaux_text += f"\nTOTAL TTC : {int(devis.total_ttc)} FCFA"
        else:
            totaux_text += f"\nTOTAL NET : {int(devis.total_ttc)} FCFA"
    else:
        if devis.montant_taxe and float(devis.montant_taxe) > 0:
            totaux_text = f"Sous-total HT : {int(devis.total_ht)} FCFA\nTVA ({devis.taux_taxe_applique}%) : +{int(devis.montant_taxe)} FCFA\nTOTAL TTC : {int(devis.total_ttc)} FCFA"
        else:
            totaux_text = f"TOTAL : {int(devis.total_ttc)} FCFA"
        
    client_nom = devis.client.nom if devis.client else "Client"
    message = f"Bonjour {client_nom},\n\nVoici le détail de votre devis {devis.numero_devis} du {devis.date_creation.strftime('%d/%m/%Y')} :\n\n{details_text}\n\n----------------------------------\n{totaux_text}\n----------------------------------\n\nMerci pour votre confiance !"
    
    telephone_clean = ""
    if devis.client and devis.client.telephone:
        tel = ''.join(c for c in devis.client.telephone if c.isdigit())
        if len(tel) == 9 and tel.startswith(('7', '3')):
            telephone_clean = f"221{tel}"
        elif len(tel) > 9:
            telephone_clean = tel
            
    encoded_message = urllib.parse.quote(message)
    
    if telephone_clean:
        whatsapp_url = f"https://wa.me/{telephone_clean}?text={encoded_message}"
    else:
        whatsapp_url = f"https://wa.me/?text={encoded_message}"
        
    return redirect(whatsapp_url)


@devis_bp.route('/client/create', methods=['POST'])
@login_required
def create_client_rapide():
    """Créer un nouveau client rapidement depuis le modal devis"""
    try:
        data = request.get_json()
        nom = (data.get('nom') or '').strip()
        if not nom:
            return jsonify({'success': False, 'error': 'Le nom est obligatoire'}), 400

        # Vérifier si le client existe déjà
        existing = Client.query.filter(Client.nom.ilike(nom)).first()
        if existing:
            return jsonify({'success': False, 'error': f'Un client nommé "{existing.nom}" existe déjà'}), 409

        client = Client(
            nom=nom,
            telephone=data.get('telephone', ''),
            adresse=data.get('adresse', ''),
            cni=data.get('cni', '')
        )
        db.session.add(client)
        db.session.commit()

        return jsonify({
            'success': True,
            'client': {
                'id': client.id,
                'nom': client.nom,
                'telephone': client.telephone
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
