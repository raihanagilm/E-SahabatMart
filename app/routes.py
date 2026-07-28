from flask import Blueprint, render_template, jsonify, request, flash, redirect, url_for, send_file, Response, abort
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from . import db, oauth
from .models import Product, Order, OrderItem, User, Category
from sqlalchemy import func
import uuid
from io import BytesIO
from PIL import Image

main_bp = Blueprint('main', __name__)

# Helper function
def get_cart_count(user):
    if user and user.is_authenticated:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

# ==========================================
# AUTH ROUTES
# ==========================================

@main_bp.route('/login')
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.home'))
    return render_template('login.html', title="Login - SahabatMart")

@main_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.home'))
    
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        
        # Validasi
        if not full_name or not email or not password:
            flash('Semua field harus diisi.', 'danger')
            return redirect(url_for('main.register'))
        
        # Cek apakah email sudah terdaftar
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email sudah terdaftar. Silakan login atau gunakan email lain.', 'warning')
            return redirect(url_for('main.register'))
        
        # Buat user baru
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
        return redirect(url_for('main.login'))
    
    return render_template('register.html', title="Daftar - SahabatMart")

@main_bp.route('/login/google')
def login_google():
    # Redirect ke Google OAuth
    redirect_uri = url_for('main.callback', _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@main_bp.route('/callback')
def callback():
    # Callback dari Google OAuth
    try:
        token = oauth.google.authorize_access_token()
        if not token:
            flash('Login gagal. Silakan coba lagi.', 'danger')
            return redirect(url_for('main.login'))
        
        # Ambil info user dari Google
        user_info = oauth.google.parse_id_token(token)
        google_id = user_info.get('sub')
        email = user_info.get('email')
        full_name = user_info.get('name')
        
        # Cek apakah user sudah ada
        user = User.query.filter_by(google_id=google_id).first()
        
        if not user:
            # Cek apakah email sudah terdaftar (mungkin pakai password)
            user = User.query.filter_by(email=email).first()
            
            if user:
                # Update google_id untuk user yang sudah ada
                user.google_id = google_id
            else:
                # Buat user baru
                user = User(
                    email=email,
                    google_id=google_id,
                    full_name=full_name,
                    role='KUSTOMER',
                    is_active=True
                )
                db.session.add(user)
            
            db.session.commit()
        
        # Login user
        login_user(user)
        
        flash(f'Selamat datang, {user.full_name}!', 'success')
        return redirect(url_for('main.home'))
        
    except Exception as e:
        print(f"[ERROR] OAuth callback error: {e}")
        flash('Login gagal. Silakan coba lagi.', 'danger')
        return redirect(url_for('main.login'))

@main_bp.route('/login/manual', methods=['POST'])
def login_manual():
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')
    
    user = User.query.filter_by(email=email).first()
    
    if user and user.password_hash and check_password_hash(user.password_hash, password):
        login_user(user)
        flash(f'Selamat datang kembali, {user.full_name}!', 'success')
        return redirect(url_for('main.home'))
    else:
        flash('Email atau password salah.', 'danger')
        return redirect(url_for('main.login'))

@main_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('main.home'))

@main_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = current_user
    
    if request.method == 'POST':
        new_name = request.form.get('full_name', '').strip()
        if new_name:
            user.full_name = new_name
            db.session.commit()
            flash('Profil berhasil diperbarui!', 'success')
            return redirect(url_for('main.profile'))
            
    return render_template('profile.html', title="Pengaturan Akun", user=user)

@main_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        # CATATAN: Di sini nanti Anda bisa integrasi dengan SMTP (SendGrid/Resend) 
        # untuk mengirim link reset password. Untuk saat ini, kita beri flash message.
        flash(f'Jika email {email} terdaftar, link reset password telah dikirim.', 'info')
        return redirect(url_for('main.login'))
        
    return render_template('forgot_password.html', title="Lupa Password")
# ==========================================
# PRODUCT & CART ROUTES (Update yang existing)
# ==========================================

@main_bp.route('/')
def home():
    # Cek apakah user sudah login
    is_logged_in = current_user.is_authenticated
    cart_count = get_cart_count(current_user) if is_logged_in else 0
    categories = Category.query.all()
    
    # Produk Terlaris
    best_sellers_query = db.session.query(
        Product.id,
        func.sum(OrderItem.quantity).label('total_sold')
    ).join(
        OrderItem, Product.id == OrderItem.product_id
    ).join(
        Order, OrderItem.order_id == Order.id
    ).filter(
        Order.status == 'COMPLETED'
    ).group_by(
        Product.id
    ).order_by(
        func.sum(OrderItem.quantity).desc()
    ).limit(12)
    
    best_seller_ids = [p.id for p in best_sellers_query.all()]
    
    best_sellers = []
    if best_seller_ids:
        best_sellers = Product.query.filter(
            Product.id.in_(best_seller_ids),
            Product.is_active == True
        ).all()
    
    # Semua produk dengan pagination
    page = request.args.get('page', 1, type=int)
    products_query = Product.query.filter_by(is_active=True).order_by(Product.name.asc())
    pagination = products_query.paginate(page=page, per_page=24, error_out=False)
    products = pagination.items

    return render_template(
        'index.html', 
        title="SahabatMart",
        is_logged_in=is_logged_in, # <--- INI YANG PENTING!
        products=products,
        best_sellers=best_sellers,
        cart_count=cart_count,
        categories=categories,
        pagination=pagination,
        current_page=page,
        is_search_mode=False,
        search_query='',
        selected_category='',
        min_price='',
        max_price='',
        selected_sort=''
    )
    
    
@main_bp.route('/search')
def search():
    is_logged_in = current_user.is_authenticated
    cart_count = get_cart_count(current_user) if is_logged_in else 0
    categories = Category.query.all()
    
    query = request.args.get('q', '').strip()
    category_id = request.args.get('category', '')
    min_price = request.args.get('min_price', '')
    max_price = request.args.get('max_price', '')
    sort = request.args.get('sort', '')
    page = request.args.get('page', 1, type=int)
    
    products_query = Product.query.filter_by(is_active=True)
    
    if query:
        products_query = products_query.filter(
            db.or_(
                Product.name.ilike(f'%{query}%'),
                Product.sku.ilike(f'%{query}%')
            )
        )
    
    if category_id:
        products_query = products_query.filter_by(category_id=category_id)
    
    if min_price:
        try: products_query = products_query.filter(Product.price >= float(min_price))
        except ValueError: pass
    
    if max_price:
        try: products_query = products_query.filter(Product.price <= float(max_price))
        except ValueError: pass
    
    if sort == 'cheapest':
        products_query = products_query.order_by(Product.price.asc())
    elif sort == 'expensive':
        products_query = products_query.order_by(Product.price.desc())
    else:
        products_query = products_query.order_by(Product.name.asc())
    
    pagination = products_query.paginate(page=page, per_page=24, error_out=False)
    products = pagination.items

    title = f"Hasil: {query}" if query else "Semua Produk"

    return render_template(
        'index.html',
        title=title,
        is_logged_in=is_logged_in, # <--- INI YANG PENTING!
        products=products,
        best_sellers=[],
        cart_count=cart_count,
        categories=categories,
        pagination=pagination,
        current_page=page,
        is_search_mode=True,
        search_query=query,
        selected_category=category_id,
        min_price=min_price,
        max_price=max_price,
        selected_sort=sort
    )
    
    
@main_bp.route('/add-to-cart/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    if product.stock <= 0:
        flash('Maaf, stok produk habis.', 'danger')
        return redirect(request.referrer or url_for('main.home'))

    cart = current_user.get_active_cart()
    if not cart:
        cart = Order(
            user_id=current_user.id,
            order_number=f"CART-{uuid.uuid4().hex[:8].upper()}",
            order_type='ONLINE',
            status='CART',
            payment_status='PENDING',
            total_amount=0
        )
        db.session.add(cart)
        db.session.flush()

    cart_item = OrderItem.query.filter_by(order_id=cart.id, product_id=product.id).first()
    if cart_item:
        cart_item.quantity += 1
    else:
        cart_item = OrderItem(
            order_id=cart.id,
            product_id=product.id,
            quantity=1,
            price_at_purchase=product.price
        )
        db.session.add(cart_item)

    cart.total_amount = sum(item.quantity * item.price_at_purchase for item in cart.items)
    db.session.commit()
    
    flash(f'{product.name} berhasil ditambahkan ke keranjang!', 'success')
    return redirect(request.referrer or url_for('main.home'))

@main_bp.route('/product-image/<int:product_id>')
def product_image(product_id):
    product = Product.query.get_or_404(product_id)
    
    if product.image_blob and len(product.image_blob) > 0:
        try:
            img = Image.open(BytesIO(product.image_blob))
            if img.mode in ('RGBA', 'P', 'LA'):
                img = img.convert('RGB')
            
            img_io = BytesIO()
            img.save(img_io, format='JPEG', quality=85, optimize=True)
            img_io.seek(0)
            
            response = Response(img_io.getvalue(), mimetype='image/jpeg')
            response.headers['Cache-Control'] = 'public, max-age=3600'
            return response
        except Exception as e:
            print(f"[ERROR] Failed to process image_blob: {e}")
    
    if product.image_url:
        if product.image_url.startswith('/static/'):
            return redirect(product.image_url)
        elif product.image_url.startswith('http'):
            return redirect(product.image_url)
    
    return redirect('https://via.placeholder.com/300x180?text=No+Image')

@main_bp.route('/api/health')
def health_check():
    return jsonify({"status": "success", "message": "API Running!"})