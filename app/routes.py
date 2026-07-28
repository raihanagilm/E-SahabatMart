from flask import Blueprint, render_template, jsonify, request, flash, redirect, url_for, send_file
from . import db
from .models import Product, Order, OrderItem, User, Category
from sqlalchemy import func
import uuid
from io import BytesIO
from PIL import Image

main_bp = Blueprint('main', __name__)

# Simulasi User Login (Nanti diganti dengan Flask-Login)
def get_current_user():
    # Untuk testing: return None agar selalu dianggap belum login
    # Nanti akan diganti dengan current_user dari Flask-Login
    return None

def get_cart_count(user):
    if user:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

@main_bp.route('/product-image/<int:product_id>')
def product_image(product_id):
    product = Product.query.get_or_404(product_id)
    
    if product.image_blob:
        try:
            img = Image.open(BytesIO(product.image_blob))
            img_io = BytesIO()
            img.save(img_io, format='JPEG', quality=85)
            img_io.seek(0)
            return send_file(img_io, mimetype='image/jpeg')
        except Exception as e:
            print(f"Error: {e}")
    
    if product.image_url:
        if product.image_url.startswith('/static/'):
            return redirect(product.image_url)
        elif product.image_url.startswith('http'):
            return redirect(product.image_url)
    
    return redirect('https://via.placeholder.com/300x180?text=No+Image')

@main_bp.route('/')
def home():
    user = get_current_user()
    is_logged_in = user is not None
    cart_count = get_cart_count(user)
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
        is_logged_in=is_logged_in,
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
    user = get_current_user()
    is_logged_in = user is not None
    cart_count = get_cart_count(user)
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
        is_logged_in=is_logged_in,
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
def add_to_cart(product_id):
    user = get_current_user()
    if not user:
        flash('Silakan login terlebih dahulu untuk menambahkan ke keranjang.', 'warning')
        return redirect(request.referrer or url_for('main.home'))

    product = Product.query.get_or_404(product_id)
    if product.stock <= 0:
        flash('Maaf, stok produk habis.', 'danger')
        return redirect(request.referrer or url_for('main.home'))

    cart = user.get_active_cart()
    if not cart:
        cart = Order(
            user_id=user.id,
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

@main_bp.route('/login')
def login():
    return render_template('login.html', title="Login - SahabatMart")

@main_bp.route('/api/health')
def health_check():
    return jsonify({"status": "success", "message": "API Running!"})