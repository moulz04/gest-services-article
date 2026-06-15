"""
Routes d'authentification
"""
from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import Utilisateur

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Page de connexion"""
    if current_user.is_authenticated:
        return redirect(url_for('vente.index'))
    
    if request.method == 'POST':
        # Use 'nom' instead of 'email', but keep variable name 'username' or similar for clarity
        identifiant = request.form.get('nom', '').strip() # Using 'nom' from form
        password = request.form.get('password', '')
        remember = request.form.get('remember', False)
        
        # Try finding by name
        user = Utilisateur.query.filter_by(nom=identifiant).first()
        
        # Fallback: try finding by email if it looks like an email (optional, but good for admin)
        if not user and '@' in identifiant:
             user = Utilisateur.query.filter_by(email=identifiant).first()
        
        if user and user.check_password(password):
            if user.actif:
                login_user(user, remember=remember)
                next_page = request.args.get('next')
                return redirect(next_page or url_for('vente.index'))
            else:
                flash('Votre compte est désactivé. Contactez l\'administrateur.', 'error')
        else:
            flash('Identifiant ou mot de passe incorrect.', 'error')
    
    return render_template('auth/login.html')

@auth_bp.route('/logout')
@login_required
def logout():
    """Déconnexion"""
    logout_user()
    flash('Vous êtes déconnecté.', 'success')
    return redirect(url_for('auth.login'))
