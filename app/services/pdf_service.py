"""
Service de génération de PDF pour factures et devis
"""
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle, Image
from reportlab.graphics.barcode import code128, qr
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing
from reportlab.lib.utils import ImageReader
from datetime import datetime
import os
from flask import current_app
from PIL import Image as PILImage, ImageDraw, ImageFont

class PDFService:
    """Service pour générer des PDF professionnels"""
    
    def _format_montant(self, montant):
        """Formater un montant avec séparateurs de milliers"""
        try:
            return "{:,.0f}".format(float(montant)).replace(',', ' ') + " FCFA"
        except (ValueError, TypeError):
            return str(montant)
    
    def generer_facture(self, vente_id):
        """
        Générer une facture PDF
        Format: YYYY-MM-DD_NUMERO-FACTURE.pdf
        """
        from app.models import Vente, Entreprise
        
        vente = Vente.query.get(vente_id)
        if not vente:
            raise ValueError("Vente introuvable")
        
        entreprise = Entreprise.query.first()
        
        # Nom du fichier
        filename = f"{vente.date_vente.strftime('%Y-%m-%d')}_{vente.numero_facture}.pdf"
        filepath = os.path.join(current_app.config['FACTURES_FOLDER'], filename)
        
        # Créer le PDF
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        # === EN-TÊTE ===
        # Logo entreprise (si existe)
        y = height - 2*cm
        
        # Nom entreprise
        c.setFont("Helvetica-Bold", 20)
        
        x_text = 2*cm
        # Logo entreprise
        if entreprise and entreprise.logo_path:
            paths_to_try = [
                os.path.join(current_app.root_path, 'app', 'static', entreprise.logo_path),
                os.path.join(current_app.root_path, 'static', entreprise.logo_path),
                os.path.join(current_app.static_folder, entreprise.logo_path) if current_app.static_folder else None,
                os.path.abspath(entreprise.logo_path) if os.path.isabs(entreprise.logo_path) else None
            ]
            logo_path = next((p for p in paths_to_try if p and os.path.exists(p)), None)
            
            if logo_path:
                try:
                    with PILImage.open(logo_path) as img_pil:
                        if img_pil.mode in ('RGBA', 'P'):
                            img_pil = img_pil.convert('RGBA')
                            bg = PILImage.new('RGBA', img_pil.size, (255, 255, 255, 255))
                            img_pil = PILImage.alpha_composite(bg, img_pil).convert('RGB')
                        else:
                            img_pil = img_pil.convert('RGB')
                        
                        img_reader = ImageReader(img_pil)
                        # Logo à gauche
                        c.drawImage(img_reader, 2*cm, height - 3.5*cm, width=3*cm, height=2.5*cm, preserveAspectRatio=True)
                        # Décaler tout le texte vers la droite
                        x_text = 5.5*cm
                except Exception as e:
                    print(f"Erreur logo facture: {e}")
        
        # Nom entreprise
        # Ajustement dynamique de la taille de police si le nom est trop long
        nom_ent = (entreprise.nom if entreprise else "Mon Entreprise").upper()
        font_size = 18 if len(nom_ent) < 20 else 14
        c.setFont("Helvetica-Bold", font_size)
        c.drawString(x_text, y, nom_ent)
        
        y -= 0.6*cm
        c.setFont("Helvetica", 9)
        if entreprise:
            if entreprise.adresse:
                c.drawString(x_text, y, entreprise.adresse)
                y -= 0.4*cm
            if entreprise.telephone:
                c.drawString(x_text, y, f"Tél: {entreprise.telephone}")
                y -= 0.4*cm
            if entreprise.email:
                c.drawString(x_text, y, f"Email: {entreprise.email}")
        
        # FACTURE (droite) - Baisser un peu pour éviter le bord haut
        c.setFont("Helvetica-Bold", 24)
        c.setFillColor(colors.HexColor('#667eea'))
        c.drawRightString(width - 2*cm, height - 2.5*cm, "FACTURE")
        
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 10)
        c.drawRightString(width - 2*cm, height - 3.5*cm, f"N°: {vente.numero_facture}")
        c.drawRightString(width - 2*cm, height - 4.0*cm, f"Date: {vente.date_vente.strftime('%d/%m/%Y')}")
        
        # Ligne de séparation sous l'en-tête
        c.setStrokeColor(colors.HexColor('#667eea'))
        c.setLineWidth(0.5)
        c.line(2*cm, height - 4.8*cm, width - 2*cm, height - 4.8*cm)
        
        # === CLIENT ===
        y = height - 6.0*cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2*cm, y, "Client:")
        
        y -= 0.6*cm
        c.setFont("Helvetica", 10)
        if vente.client:
            c.drawString(2*cm, y, vente.client.nom)
            if vente.client.telephone:
                y -= 0.5*cm
                c.drawString(2*cm, y, f"Tél: {vente.client.telephone}")
            if vente.client.adresse:
                y -= 0.5*cm
                c.drawString(2*cm, y, vente.client.adresse)
        else:
            c.drawString(2*cm, y, "Client occasionnel")
        
        # === TABLEAU DES ARTICLES ===
        y = height - 10*cm
        
        # Données du tableau
        from reportlab.platypus import Paragraph
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        
        styles = getSampleStyleSheet()
        style_article = ParagraphStyle(
            'ArticleStyle',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            leading=12,
            textColor=colors.black
        )
        
        data = [['Article', 'Qté', 'Prix unitaire', 'Total']]
        
        total_brut = 0
        total_remises = 0
        
        for ligne in vente.lignes:
            nom = ligne.article.nom
            if ligne.article.type_article == 'service':
                nom += " (Service)"
                
            original_prix = float(ligne.prix_vente_original if getattr(ligne, 'prix_vente_original', None) is not None else ligne.article.prix_vente)
            remise_unitaire = original_prix - float(ligne.prix_unitaire)
            if remise_unitaire > 0:
                text_html = f"{nom}<br/><font color='#dc3545' size='8'><i>Remise: -{self._format_montant(remise_unitaire)} (Orig: {self._format_montant(original_prix)})</i></font>"
                total_remises += remise_unitaire * ligne.quantite
            else:
                text_html = nom
                
            total_brut += original_prix * ligne.quantite
            
            data.append([
                Paragraph(text_html, style_article),
                str(ligne.quantite),
                self._format_montant(ligne.prix_unitaire),
                self._format_montant(ligne.sous_total)
            ])
        
        # Créer le tableau
        table = Table(data, colWidths=[9*cm, 2*cm, 3*cm, 3*cm])
        table.setStyle(TableStyle([
            # En-tête
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            
            # Corps
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)])
        ]))
        
        # Dessiner le tableau
        table_width, table_height = table.wrap(width, height)
        table.drawOn(c, 2*cm, y - table_height)
        
        # === TOTAL ===
        y = y - table_height - 1*cm
        
        if total_remises > 0:
            c.setFont("Helvetica-Oblique", 10)
            c.setFillColor(colors.HexColor('#dc3545'))
            c.drawRightString(width - 2*cm, y, f"Remise: -{self._format_montant(total_remises)}")
            c.setFillColor(colors.black)
            y -= 0.6*cm
            
        if vente.montant_taxe and vente.montant_taxe > 0:
            c.setFont("Helvetica", 10)
            c.drawRightString(width - 2*cm, y, f"Sous-total HT: {self._format_montant(vente.total_ht)}")
            y -= 0.5*cm
            c.setFont("Helvetica-Oblique", 10)
            c.setFillColor(colors.HexColor('#eab308')) # Warning color for TVA
            c.drawRightString(width - 2*cm, y, f"TVA ({vente.taux_taxe_applique}%): +{self._format_montant(vente.montant_taxe)}")
            c.setFillColor(colors.black)
            y -= 0.6*cm
            
        c.setFont("Helvetica-Bold", 14)
        c.drawRightString(width - 2*cm, y, f"TOTAL TTC: {self._format_montant(vente.total_ttc)}")
        
        # === MODE DE PAIEMENT (Tranches) ===
        y -= 1*cm
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.black)
        c.drawString(2*cm, y, "Règlement :")
        
        y -= 0.5*cm
        c.setFont("Helvetica", 10)
        
        # Récupérer les tranches depuis la BD
        paiements_list = list(vente.paiements)
        if paiements_list:
            for paiement in paiements_list:
                mode_label = paiement.mode
                montant_label = self._format_montant(paiement.montant)
                if paiement.mode == 'Prêt':
                    c.setFillColor(colors.HexColor('#dc3545'))
                    c.drawString(2.5*cm, y, f"• {mode_label} (à payer plus tard) : {montant_label}")
                    c.setFillColor(colors.black)
                else:
                    c.drawString(2.5*cm, y, f"• {mode_label} : {montant_label}")
                y -= 0.5*cm
        else:
            c.drawString(2.5*cm, y, vente.mode_paiement.replace('_', ' ').title())
            y -= 0.5*cm
        
        # Afficher le solde restant si Prêt
        if vente.montant_pret and float(vente.montant_pret) > 0:
            y -= 0.3*cm
            c.setFont("Helvetica-Bold", 11)
            c.setFillColor(colors.HexColor('#dc3545'))
            c.drawString(2*cm, y, f"⚠ Solde à régler : {self._format_montant(vente.montant_pret)}")
            c.setFillColor(colors.black)
            y -= 0.5*cm
        
        # === PIED DE PAGE ===
        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.grey)
        note = entreprise.note_pied_page if entreprise and entreprise.note_pied_page else "Merci pour votre confiance!"
        
        y_footer = 2*cm
        lines = note.split('\n')
        for line in reversed(lines): # On remonte pour ne pas sortir de la page
            c.drawCentredString(width/2, y_footer, line.strip())
            y_footer += 0.35*cm
        
        if entreprise and entreprise.site_web:
            c.drawCentredString(width/2, 1.2*cm, entreprise.site_web)
        
        # Sauvegarder
        c.save()
        
        return filepath
    
    def generer_devis(self, devis_id):
        """Générer un devis PDF (similaire à facture)"""
        from app.models import Devis, Entreprise
        
        devis = Devis.query.get(devis_id)
        if not devis:
            raise ValueError("Devis introuvable")
        
        entreprise = Entreprise.query.first()
        
        # Nom du fichier
        filename = f"{devis.date_creation.strftime('%Y-%m-%d')}_{devis.numero_devis}.pdf"
        filepath = os.path.join(current_app.config['DEVIS_FOLDER'], filename)
        
        # Créer le PDF (même structure que facture)
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        # EN-TÊTE
        x_text = 2*cm
        y = height - 2*cm
        
        x_text = 2*cm
        # Logo entreprise
        if entreprise and entreprise.logo_path:
            paths_to_try = [
                os.path.join(current_app.root_path, 'app', 'static', entreprise.logo_path),
                os.path.join(current_app.root_path, 'static', entreprise.logo_path),
                os.path.join(current_app.static_folder, entreprise.logo_path) if current_app.static_folder else None,
                os.path.abspath(entreprise.logo_path) if os.path.isabs(entreprise.logo_path) else None
            ]
            logo_path = next((p for p in paths_to_try if p and os.path.exists(p)), None)
            
            if logo_path:
                try:
                    with PILImage.open(logo_path) as img_pil:
                        if img_pil.mode in ('RGBA', 'P'):
                            img_pil = img_pil.convert('RGBA')
                            bg = PILImage.new('RGBA', img_pil.size, (255, 255, 255, 255))
                            img_pil = PILImage.alpha_composite(bg, img_pil).convert('RGB')
                        else:
                            img_pil = img_pil.convert('RGB')
                        
                        img_reader = ImageReader(img_pil)
                        c.drawImage(img_reader, 2*cm, height - 3.5*cm, width=3*cm, height=2.5*cm, preserveAspectRatio=True)
                        x_text = 5.5*cm
                except Exception as e:
                    print(f"Erreur logo devis: {e}")
        
        # Nom entreprise
        nom_ent = (entreprise.nom if entreprise else "Mon Entreprise").upper()
        font_size = 18 if len(nom_ent) < 20 else 14
        c.setFont("Helvetica-Bold", font_size)
        c.drawString(x_text, y, nom_ent)
        
        y -= 0.6*cm
        c.setFont("Helvetica", 9)
        if entreprise:
            if entreprise.adresse:
                c.drawString(x_text, y, entreprise.adresse)
                y -= 0.4*cm
            if entreprise.telephone:
                c.drawString(x_text, y, f"Tél: {entreprise.telephone}")
                y -= 0.4*cm
            if entreprise.email:
                c.drawString(x_text, y, f"Email: {entreprise.email}")
        
        # DEVIS (droite)
        c.setFont("Helvetica-Bold", 24)
        c.setFillColor(colors.HexColor('#667eea'))
        c.drawRightString(width - 2*cm, height - 2.5*cm, "DEVIS")
        
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 10)
        c.drawRightString(width - 2*cm, height - 3.5*cm, f"N°: {devis.numero_devis}")
        c.drawRightString(width - 2*cm, height - 4.0*cm, f"Date: {devis.date_creation.strftime('%d/%m/%Y')}")
        
        # Ligne de séparation
        c.setStrokeColor(colors.HexColor('#667eea'))
        c.setLineWidth(0.5)
        c.line(2*cm, height - 4.8*cm, width - 2*cm, height - 4.8*cm)
        
        # CLIENT
        y = height - 6.0*cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(2*cm, y, "Client:")
        
        y -= 0.6*cm
        c.setFont("Helvetica", 10)
        c.drawString(2*cm, y, devis.client.nom)
        if devis.client.telephone:
            y -= 0.5*cm
            c.drawString(2*cm, y, f"Tél: {devis.client.telephone}")
        
        # TABLEAU
        y = height - 10*cm
        from reportlab.platypus import Paragraph
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        
        styles = getSampleStyleSheet()
        style_article = ParagraphStyle(
            'ArticleStyleDevis',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            leading=12,
            textColor=colors.black
        )
        
        data = [['Article', 'Qté', 'Prix unitaire', 'Total']]
        
        total_brut = 0
        total_remises = 0
        
        for ligne in devis.lignes:
            nom = ligne.article.nom
            if ligne.article.type_article == 'service':
                nom += " (Service)"
                
            original_prix = float(ligne.prix_vente_original if getattr(ligne, 'prix_vente_original', None) is not None else ligne.article.prix_vente)
            remise_unitaire = original_prix - float(ligne.prix_unitaire)
            if remise_unitaire > 0:
                text_html = f"{nom}<br/><font color='#dc3545' size='8'><i>Remise: -{self._format_montant(remise_unitaire)} (Orig: {self._format_montant(original_prix)})</i></font>"
                total_remises += remise_unitaire * ligne.quantite
            else:
                text_html = nom
                
            total_brut += original_prix * ligne.quantite
            
            data.append([
                Paragraph(text_html, style_article),
                str(ligne.quantite),
                self._format_montant(ligne.prix_unitaire),
                self._format_montant(ligne.sous_total)
            ])
        
        table = Table(data, colWidths=[9*cm, 2*cm, 3*cm, 3*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)])
        ]))
        
        table_width, table_height = table.wrap(width, height)
        table.drawOn(c, 2*cm, y - table_height)
        
        # === TOTAL ===
        y = y - table_height - 1*cm
        
        if total_remises > 0:
            c.setFont("Helvetica-Oblique", 10)
            c.setFillColor(colors.HexColor('#dc3545'))
            c.drawRightString(width - 2*cm, y, f"Remise: -{self._format_montant(total_remises)}")
            c.setFillColor(colors.black)
            y -= 0.6*cm
            
        if devis.montant_taxe and devis.montant_taxe > 0:
            c.setFont("Helvetica", 10)
            c.drawRightString(width - 2*cm, y, f"Sous-total HT: {self._format_montant(devis.total_ht)}")
            y -= 0.5*cm
            c.setFont("Helvetica-Oblique", 10)
            c.setFillColor(colors.HexColor('#eab308')) # Warning color for TVA
            c.drawRightString(width - 2*cm, y, f"TVA ({devis.taux_taxe_applique}%): +{self._format_montant(devis.montant_taxe)}")
            c.setFillColor(colors.black)
            y -= 0.6*cm
            
        c.setFont("Helvetica-Bold", 14)
        c.drawRightString(width - 2*cm, y, f"TOTAL ESTIMÉ TTC: {self._format_montant(devis.total_ttc)}")
        
        # PIED DE PAGE
        c.setFillColor(colors.grey)
        c.setFont("Helvetica-Oblique", 8)
        note = entreprise.note_pied_page if entreprise and entreprise.note_pied_page else "Devis valable 30 jours"
        
        y_footer = 2*cm
        lines = note.split('\n')
        for line in reversed(lines):
            c.drawCentredString(width/2, y_footer, line.strip())
            y_footer += 0.35*cm
        
        if entreprise and entreprise.site_web:
            c.drawCentredString(width/2, 1.2*cm, entreprise.site_web)
        
        c.save()
        
        return filepath



    def generer_carte_agent(self, agent_id):
        """Générer une carte professionnelle améliorée en format PDF"""
        from app.models import Agent, Entreprise
        from reportlab.lib import colors
        from reportlab.lib.units import cm
        from reportlab.pdfgen import canvas
        from reportlab.graphics.shapes import Drawing
        from reportlab.graphics.renderPDF import draw as renderPDF
        from reportlab.graphics.barcode import qr, code128
        
        agent = Agent.query.get(agent_id)
        if not agent:
            raise ValueError("Agent introuvable")
        
        entreprise = Entreprise.query.first()
        
        # Dimensions de la carte (format carte de crédit : 8.5cm x 5.5cm approx, on garde 9x6)
        carte_width = 9*cm
        carte_height = 6*cm
        
        # Nom du fichier avec le nom de l'agent
        clean_name = "".join([c for c in agent.nom_complet if c.isalnum() or c==' ']).strip().replace(' ', '_')
        filename = f"Carte_{clean_name}.pdf"
        filepath = os.path.join(current_app.config['AGENTS_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=(carte_width, carte_height))
        
        # Fond de la carte
        c.setFillColor(colors.whitesmoke)
        c.rect(0, 0, carte_width, carte_height, fill=1)
        
        # En-tête (Bande bleue)
        c.setFillColor(colors.HexColor('#667eea'))
        c.rect(0, carte_height-1.5*cm, carte_width, 1.5*cm, fill=1)
        # Logo et Nom Entreprise
        c.setFillColor(colors.white)
        logo_found = False
        
        if entreprise and entreprise.logo_path:
            # Tester plusieurs chemins possibles pour le logo
            paths_to_try = [
                os.path.join(current_app.root_path, 'app', 'static', entreprise.logo_path),
                os.path.join(current_app.root_path, 'static', entreprise.logo_path),
                os.path.join(current_app.static_folder, entreprise.logo_path) if current_app.static_folder else None
            ]
            
            logo_path = None
            for p in paths_to_try:
                if p and os.path.exists(p):
                    logo_path = p
                    print(f"Logo trouvé : {p}")
                    break
            
            if logo_path:
                try:
                    with PILImage.open(logo_path) as img_pil:
                        if img_pil.mode in ('RGBA', 'P'):
                            img_pil = img_pil.convert('RGBA')
                            bg = PILImage.new('RGBA', img_pil.size, (102, 126, 234, 255))
                            img_pil = PILImage.alpha_composite(bg, img_pil).convert('RGB')
                        else:
                            img_pil = img_pil.convert('RGB')
                            
                        # Utiliser drawImage sans masque auto
                        img_reader = ImageReader(img_pil)
                        c.drawImage(img_reader, 0.4*cm, carte_height-1.4*cm, width=1.3*cm, height=1.3*cm, preserveAspectRatio=True)
                        
                        logo_found = True
                        c.setFont("Helvetica-Bold", 10)
                        c.drawString(1.8*cm, carte_height-0.7*cm, (entreprise.nom or "GESTIONBOIS").upper())
                        if entreprise.telephone:
                            c.setFont("Helvetica", 7)
                            c.drawString(1.8*cm, carte_height-1.1*cm, f"Tél: {entreprise.telephone}")
                except Exception as e:
                    print(f"Erreur rendu logo carte: {e}")

        if not logo_found:
            # Centrer si pas de logo
            c.setFont("Helvetica-Bold", 12)
            c.drawCentredString(carte_width/2, carte_height-0.7*cm, (entreprise.nom or "GESTIONBOIS").upper())
            if entreprise and entreprise.telephone:
                    c.setFont("Helvetica", 7)
                    c.drawCentredString(carte_width/2, carte_height-1.1*cm, f"Tél: {entreprise.telephone}")

        # Titre de la carte
        c.setFont("Helvetica-Bold", 8)
        c.drawCentredString(carte_width/2, carte_height-1.4*cm, "CARTE D'ENTREPRISE")
        
        # Photo de l'agent
        photo_size = 2.2*cm
        x_photo = 0.4*cm
        y_photo = 1.8*cm
        
        if agent.photo_path:
            full_photo_path = os.path.abspath(os.path.join(current_app.root_path, 'static', agent.photo_path))
            if os.path.exists(full_photo_path):
                c.drawImage(full_photo_path, x_photo, y_photo, width=photo_size, height=photo_size, preserveAspectRatio=True)
            else:
                c.setStrokeColor(colors.grey)
                c.rect(x_photo, y_photo, photo_size, photo_size, stroke=1)
                c.setFont("Helvetica", 6)
                c.drawCentredString(x_photo + photo_size/2, y_photo + photo_size/2, "PHOTO")
        else:
            c.setStrokeColor(colors.grey)
            c.rect(x_photo, y_photo, photo_size, photo_size, stroke=1)
            c.setFont("Helvetica", 6)
            c.drawCentredString(x_photo + photo_size/2, y_photo + photo_size/2, "PHOTO")

        # Informations Agent
        x_info = 3.2*cm  # Un peu plus de décalage
        y_info = 3.8*cm
        
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 10)
        # Nom de l'agent (réduction automatique si trop long)
        nom_agent = agent.nom_complet.upper()
        if len(nom_agent) > 18:
            c.setFont("Helvetica-Bold", 8)
        c.drawString(x_info, y_info, nom_agent)
        
        y_info -= 0.45*cm
        c.setFont("Helvetica-Bold", 7)
        c.setFillColor(colors.grey)
        c.drawString(x_info, y_info, "FONCTION :")
        y_info -= 0.3*cm
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 7.5)
        c.drawString(x_info, y_info, (agent.specialite or "AGENT").upper())
        
        y_info -= 0.6*cm
        c.setFont("Helvetica-Bold", 7)
        c.setFillColor(colors.grey)
        c.drawString(x_info, y_info, "CONTACT :")
        y_info -= 0.35*cm
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 8)
        c.drawString(x_info, y_info, f"Tél: {agent.telephone or '-'}")
        
        # QR Code et Barcode (en bas)
        barcode_value = agent.code_barre or f"AGT{agent.id:04d}"
        
        # QR Code
        qr_code = qr.QrCodeWidget(barcode_value)
        qr_code.barHeight = 1.3*cm
        qr_code.barWidth = 1.3*cm
        d_qr = Drawing(1.3*cm, 1.3*cm)
        d_qr.add(qr_code)
        renderPDF(d_qr, c, 0.4*cm, 0.3*cm)
        
        # Barcode (plus grand)
        c.setStrokeColor(colors.black)
        # Augmentation de la taille du barcode
        barcode_obj = code128.Code128(barcode_value, barHeight=0.8*cm, barWidth=1.3)
        barcode_obj.drawOn(c, 2.0*cm, 0.6*cm)
        
        c.setFont("Helvetica-Bold", 7)
        c.drawString(2.3*cm, 0.3*cm, f"ID: {barcode_value}")
        c.setFont("Helvetica", 6)
        c.drawRightString(carte_width-0.4*cm, 0.3*cm, "Scanner pour pointage")
        
        # Bordure finale
        c.setStrokeColor(colors.HexColor('#667eea'))
        c.setLineWidth(1)
        c.rect(0, 0, carte_width, carte_height, stroke=1)
        
        c.save()
        
        return filepath

    def generer_rapport_presence(self, mois, data):
        """Générer un rapport de présence PDF pour un mois donné"""
        from app.models import Entreprise
        entreprise = Entreprise.query.first()
        
        filename = f"Rapport_Presence_{mois.replace('-', '_')}.pdf"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        # --- EN-TÊTE ---
        y = height - 2*cm
        x_text = 2*cm
        
        if entreprise and entreprise.logo_path:
            logo_path = os.path.join(current_app.root_path, 'app', 'static', entreprise.logo_path)
            if os.path.exists(logo_path):
                try:
                    with PILImage.open(logo_path) as img_pil:
                        img_reader = ImageReader(img_pil.convert('RGB'))
                        c.drawImage(img_reader, 2*cm, height - 3.5*cm, width=3*cm, height=2.5*cm, preserveAspectRatio=True)
                        x_text = 5.5*cm
                except: pass

        c.setFont("Helvetica-Bold", 16)
        c.drawString(x_text, y, (entreprise.nom if entreprise else "GestionBois").upper())
        y -= 0.6*cm
        c.setFont("Helvetica", 10)
        c.drawString(x_text, y, f"Période : {mois}")
        
        # Titre central
        y -= 2*cm
        c.setFont("Helvetica-Bold", 18)
        c.drawCentredString(width/2, y, "RAPPORT DE PRÉSENCE MENSUEL")
        
        # --- TABLEAU ---
        y -= 1.5*cm
        table_data = [['Agent', 'J. Ouvrables', 'Présences', 'Absences', 'Retards', 'Sorties Ant.']]
        
        for item in data:
            table_data.append([
                item.get('agent', '-'),
                str(item.get('jours_ouvrables', 0)),
                str(item.get('presences', {}).get('count', 0)),
                str(item.get('absences', {}).get('count', 0)),
                str(item.get('retards', {}).get('count', 0)),
                str(item.get('anticipes', {}).get('count', 0))
            ])
            
        table = Table(table_data, colWidths=[6*cm, 2.5*cm, 2.5*cm, 2.5*cm, 2*cm, 2*cm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)])
        ]))
        
        w, h = table.wrap(width - 4*cm, height)
        table.drawOn(c, 2*cm, y - h)
        
        # --- PIED DE PAGE ---
        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.grey)
        c.drawCentredString(width/2, 1.5*cm, f"Généré le {datetime.now().strftime('%d/%m/%Y %H:%M')}")
        
        c.save()
        return filepath

    def generer_liste_articles(self, articles):
        """Générer la liste complète des articles en PDF"""
        from app.models import Entreprise
        entreprise = Entreprise.query.first()
        
        filename = f"Liste_Articles_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        # En-tête (Réutilisé)
        self._dessiner_entete(c, entreprise, "LISTE DES ARTICLES", width, height)
        
        # Tableau
        y = height - 5.5*cm
        data = [['Article', 'Catégorie', 'Prix Achat', 'Prix Vente', 'Stock']]
        
        for a in articles:
            data.append([
                a.nom,
                a.categorie.nom if a.categorie else '-',
                self._format_montant(a.prix_achat),
                self._format_montant(a.prix_vente),
                str(a.stock)
            ])
            
        table = Table(data, colWidths=[7*cm, 3.5*cm, 3*cm, 3*cm, 2*cm])
        self._style_table_standard(table)
        
        w, h = table.wrap(width - 4*cm, height)
        table.drawOn(c, 1.5*cm, y - h)
        
        c.save()
        return filepath

    def generer_historique_ventes(self, ventes, filtres, stats_periode):
        """Générer l'historique des ventes filtré"""
        from app.models import Entreprise
        entreprise = Entreprise.query.first()
        
        filename = f"Historique_Ventes_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        self._dessiner_entete(c, entreprise, "HISTORIQUE DES VENTES", width, height)
        
        # Résumé des filtres
        y = height - 5.5*cm
        c.setFont("Helvetica-Oblique", 9)
        filtre_text = f"Période: {filtres.get('date_debut', 'Début')} au {filtres.get('date_fin', 'Fin')}"
        c.drawString(1.5*cm, y, filtre_text)
        
        # Résumé financier
        y -= 1.5*cm
        c.setFont("Helvetica-Bold", 11)
        c.drawString(1.5*cm, y, f"Total Ventes: {self._format_montant(stats_periode['total_ventes'])}")
        if stats_periode.get('total_benefice'):
            c.drawRightString(width - 1.5*cm, y, f"Bénéfice Net: {self._format_montant(stats_periode['total_benefice'])}")
            
        # Tableau
        y -= 1*cm
        data = [['Facture', 'Date', 'Client', 'Vendeur', 'Montant']]
        for v in ventes:
            data.append([
                v.numero_facture,
                v.date_vente.strftime('%d/%m/%Y'),
                v.client.nom if v.client else 'Occasionnel',
                v.utilisateur.nom if v.utilisateur else '-',
                self._format_montant(v.total_ttc)
            ])
            
        table = Table(data, colWidths=[4*cm, 3*cm, 5*cm, 3.5*cm, 3*cm])
        self._style_table_standard(table)
        
        w, h = table.wrap(width - 3*cm, height)
        table.drawOn(c, 1.5*cm, y - h)
        
        c.save()
        return filepath

    def generer_rapport_stats(self, stats, ventes, filtres):
        """Générer le rapport complet des bénéfices"""
        from app.models import Entreprise
        entreprise = Entreprise.query.first()
        
        filename = f"Rapport_Benefices_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        self._dessiner_entete(c, entreprise, "RAPPORT DE BÉNÉFICES", width, height)
        
        # Filtres
        y = height - 5.5*cm
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(1.5*cm, y, f"Analyse du {filtres.get('date_debut', '...') } au {filtres.get('date_fin', '...')}")
        
        # Cartes Stats
        y -= 2*cm
        # Box Total Ventes
        c.setStrokeColor(colors.HexColor('#0d6efd'))
        c.roundRect(1.5*cm, y, 5.5*cm, 2*cm, 0.2*cm, stroke=1, fill=0)
        c.setFont("Helvetica", 10)
        c.drawCentredString(4.25*cm, y + 1.2*cm, "TOTAL VENTES")
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(4.25*cm, y + 0.5*cm, self._format_montant(stats['total_ventes']))
        
        # Box Total Achats
        c.setStrokeColor(colors.HexColor('#6c757d'))
        c.roundRect(7.75*cm, y, 5.5*cm, 2*cm, 0.2*cm, stroke=1, fill=0)
        c.setFont("Helvetica", 10)
        c.drawCentredString(10.5*cm, y + 1.2*cm, "TOTAL ACHATS")
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(10.5*cm, y + 0.5*cm, self._format_montant(stats['total_achats']))
        
        # Box Bénéfice Net
        c.setStrokeColor(colors.HexColor('#198754'))
        c.roundRect(14*cm, y, 5.5*cm, 2*cm, 0.2*cm, stroke=1, fill=0)
        c.setFont("Helvetica", 10)
        c.drawCentredString(16.75*cm, y + 1.2*cm, "BÉNÉFICE NET")
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(16.75*cm, y + 0.5*cm, self._format_montant(stats['total_benefices']))
        
        # Tableau détaillé
        y -= 1.5*cm
        c.setFont("Helvetica-Bold", 12)
        c.drawString(1.5*cm, y, "Détail par vente :")
        
        y -= 1*cm
        data = [['Facture', 'Date', 'Vente', 'Achat', 'Bénéfice']]
        for v in ventes:
            data.append([
                v.numero_facture,
                v.date_vente.strftime('%d/%m/%Y'),
                self._format_montant(v.total_ttc),
                self._format_montant(v.total_ttc - v.benefice_total),
                self._format_montant(v.benefice_total)
            ])
            
        table = Table(data, colWidths=[4*cm, 3.5*cm, 3.5*cm, 3.5*cm, 4*cm])
        self._style_table_standard(table)
        
        w, h = table.wrap(width - 3*cm, height)
        table.drawOn(c, 1.5*cm, y - h)
        
        c.save()
        return filepath

    def generer_tracabilite_taxes(self, ventes, date_debut=None, date_fin=None):
        from app.models import Entreprise
        entreprise = Entreprise.query.first()
        
        filename = f"tracabilite_taxes_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        filepath = os.path.join(current_app.config['FACTURES_FOLDER'], filename)
        
        c = canvas.Canvas(filepath, pagesize=A4)
        width, height = A4
        
        titre = "Traçabilité des Taxes"
        if date_debut and date_fin:
            titre += f" du {date_debut} au {date_fin}"
        elif date_debut:
            titre += f" depuis le {date_debut}"
            
        self._dessiner_entete(c, entreprise, titre, width, height)
        
        y = height - 5.5*cm
        
        # Total
        total_taxes = sum(v.montant_taxe for v in ventes)
        c.setFont("Helvetica-Bold", 14)
        c.setFillColor(colors.HexColor('#667eea'))
        c.drawString(1.5*cm, y, f"Total des taxes collectées : {self._format_montant(total_taxes)}")
        c.setFillColor(colors.black)
        
        y -= 1.5*cm
        
        c.setFont("Helvetica-Bold", 12)
        c.drawString(1.5*cm, y, "Détail par vente :")
        
        y -= 1*cm
        data = [['Facture', 'Date', 'Vente HT', 'Taux', 'Taxe Collectée']]
        for v in ventes:
            data.append([
                v.numero_facture,
                v.date_vente.strftime('%d/%m/%Y'),
                self._format_montant(v.total_ht),
                f"{v.taux_taxe_applique}%",
                self._format_montant(v.montant_taxe)
            ])
            
        table = Table(data, colWidths=[4*cm, 3.5*cm, 3.5*cm, 2.5*cm, 4.5*cm])
        self._style_table_standard(table)
        
        w, h = table.wrap(width - 3*cm, height)
        # Si le tableau est trop grand pour la page, il faudrait gérer le multipage. 
        # Pour rester simple et cohérent avec l'existant, on dessine directement
        table.drawOn(c, 1.5*cm, y - h)
        
        c.save()
        return filepath

    # --- MÉTHODES UTILITAIRES PRIVÉES ---
    
    def _dessiner_entete(self, c, entreprise, titre, width, height):
        """Dessiner un en-tête standard avec logo et titre"""
        y = height - 2*cm
        x_text = 1.5*cm
        
        if entreprise and entreprise.logo_path:
            logo_path = os.path.join(current_app.root_path, 'app', 'static', entreprise.logo_path)
            if os.path.exists(logo_path):
                try:
                    with PILImage.open(logo_path) as img_pil:
                        img_reader = ImageReader(img_pil.convert('RGB'))
                        c.drawImage(img_reader, 1.5*cm, height - 3.5*cm, width=3*cm, height=2.5*cm, preserveAspectRatio=True)
                        x_text = 5*cm
                except: pass

        c.setFont("Helvetica-Bold", 16)
        c.drawString(x_text, y, (entreprise.nom if entreprise else "GestionBois").upper())
        y -= 0.6*cm
        c.setFont("Helvetica", 9)
        c.drawString(x_text, y, f"Généré le: {datetime.now().strftime('%d/%m/%Y %H:%M')}")
        
        c.setFont("Helvetica-Bold", 18)
        c.setFillColor(colors.HexColor('#667eea'))
        c.drawCentredString(width/2, height - 4.5*cm, titre)
        c.setFillColor(colors.black)
        
        c.setStrokeColor(colors.HexColor('#667eea'))
        c.line(1.5*cm, height - 4.8*cm, width - 1.5*cm, height - 4.8*cm)

    def _style_table_standard(self, table):
        """Appliquer un style standard bleu/premium aux tableaux"""
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 0.95)])
        ]))
