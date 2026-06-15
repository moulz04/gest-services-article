import subprocess
import sys
import os

def install_dependencies():
    """Installe les dépendances listées dans requirements.txt"""
    req_file = os.path.join(os.path.dirname(__file__), 'requirements.txt')
    
    if not os.path.exists(req_file):
        print(f"Erreur : Le fichier {req_file} est introuvable.")
        sys.exit(1)
        
    print(f"Installation des dépendances depuis {req_file}...")
    
    try:
        # Utiliser l'exécutable Python courant pour installer via pip
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", req_file])
        print("\n✅ Toutes les dépendances ont été installées avec succès !")
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Une erreur s'est produite lors de l'installation : {e}")
        sys.exit(1)

if __name__ == "__main__":
    print("Vérification de la version de Python :", sys.version)
    install_dependencies()
