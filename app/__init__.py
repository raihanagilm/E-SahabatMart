import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv

load_dotenv()

# Inisialisasi objek db secara global (tanpa app terlebih dahulu)
db = SQLAlchemy()

def create_app():
    # Menghitung path absolut ke root folder proyek (penting untuk Vercel)
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    app = Flask(__name__,
                template_folder=os.path.join(BASE_DIR, 'templates'),
                static_folder=os.path.join(BASE_DIR, 'static'))

    # Konfigurasi
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default_secret_key')

    # Inisialisasi db dengan app
    db.init_app(app)

    # Daftarkan Controller (Blueprint)
    from .routes import main_bp
    app.register_blueprint(main_bp)

    return app