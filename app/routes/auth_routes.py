from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, oauth
from app.models import User

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login')
def login():
    if current_user.is_authenticated:
        return redirect(url_for('product.home'))
    return render_template('login.html', title="Login - SahabatMart")

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('product.home'))
    
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        
        if not full_name or not email or not password:
            flash('Semua field harus diisi.', 'danger')
            return redirect(url_for('auth.register'))
        
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email sudah terdaftar.', 'warning')
            return redirect(url_for('auth.register'))
        
        new_user = User(
            email=email,
            password_hash=generate_password_hash(password),
            full_name=full_name,
            role='KUSTOMER',
            is_active=True
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registrasi berhasil! Silakan login.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('register.html', title="Daftar - SahabatMart")

@auth_bp.route('/login/google')
def login_google():
    redirect_uri = url_for('auth.callback', _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@auth_bp.route('/callback')
def callback():
    try:
        token = oauth.google.authorize_access_token()
        if not token:
            flash('Login gagal.', 'danger')
            return redirect(url_for('auth.login'))
        
        user_info = oauth.google.parse_id_token(token)
        google_id = user_info.get('sub')
        email = user_info.get('email')
        full_name = user_info.get('name')
        
        user = User.query.filter_by(google_id=google_id).first()
        
        if not user:
            user = User.query.filter_by(email=email).first()
            
            if user:
                user.google_id = google_id
            else:
                user = User(
                    email=email,
                    google_id=google_id,
                    full_name=full_name,
                    role='KUSTOMER',
                    is_active=True
                )
                db.session.add(user)
            
            db.session.commit()
        
        login_user(user)
        flash(f'Selamat datang, {user.full_name}!', 'success')
        return redirect(url_for('product.home'))
        
    except Exception as e:
        print(f"[ERROR] OAuth callback error: {e}")
        flash('Login gagal.', 'danger')
        return redirect(url_for('auth.login'))

@auth_bp.route('/login/manual', methods=['POST'])
def login_manual():
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')
    
    user = User.query.filter_by(email=email).first()
    
    if user and user.password_hash and check_password_hash(user.password_hash, password):
        login_user(user)
        flash(f'Selamat datang kembali, {user.full_name}!', 'success')
        return redirect(url_for('product.home'))
    else:
        flash('Email atau password salah.', 'danger')
        return redirect(url_for('auth.login'))

@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('product.home'))

@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        flash(f'Jika email {email} terdaftar, link reset password telah dikirim.', 'info')
        return redirect(url_for('auth.login'))
        
    return render_template('forgot_password.html', title="Lupa Password")