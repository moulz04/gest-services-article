"""
Routes principales de l'application
"""
from flask import Blueprint, redirect, url_for
from flask_login import current_user

main_bp = Blueprint('main', __name__)

@main_bp.route('/')
def index():
    """Page d'accueil - redirige vers vente ou login"""
    if current_user.is_authenticated:
        return redirect(url_for('vente.index'))
    return redirect(url_for('auth.login'))
