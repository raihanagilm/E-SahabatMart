from flask import Blueprint, render_template, request, redirect, Response, url_for
from flask_login import current_user
from app import db
from app.models import Product, Order, OrderItem, Category
from sqlalchemy import func
from io import BytesIO
from PIL import Image

product_bp = Blueprint('product', __name__)

def get_cart_count(user):
    if user and user.is_authenticated:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

@product_bp.route('/')
def home():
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

@product_bp.route('/search')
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

@product_bp.route('/product-image/<int:product_id>')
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