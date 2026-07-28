from . import db
from sqlalchemy.sql import func
from flask_login import UserMixin

# ==========================================
# 1. MODEL USER
# ==========================================
class User(db.Model, UserMixin):
    __tablename__ = 'users'
    id = db.Column(db.BigInteger, primary_key=True)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=True)
    google_id = db.Column(db.String(100), nullable=True)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(30), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())
    
    orders = db.relationship('Order', backref='customer', lazy=True)

    def get_active_cart(self):
        return Order.query.filter_by(user_id=self.id, status='CART').first()
    
    # Flask-Login methods
    def get_id(self):
        return str(self.id)
    
    @property
    def is_authenticated(self):
        return True
    
    @property
    def is_anonymous(self):
        return False

# ==========================================
# 2. MODEL CATEGORY
# ==========================================
class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=True)

# ==========================================
# 3. MODEL PRODUCT (DIPERBAIKI)
# ==========================================
class Product(db.Model):
    __tablename__ = 'products'
    id = db.Column(db.BigInteger, primary_key=True)
    category_id = db.Column(db.BigInteger, db.ForeignKey('categories.id'), nullable=True)
    sku = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    price = db.Column(db.Numeric(15, 2), nullable=False)
    stock = db.Column(db.Integer, default=0)
    image_url = db.Column(db.String(255), nullable=True)
    
    # KOLOM INI YANG HILANG! Tambahkan baris ini:
    image_blob = db.Column(db.LargeBinary, nullable=True) 
    
    is_active = db.Column(db.Boolean, default=True)
    
    # Relasi ke Category
    category = db.relationship('Category', backref='products')

    @property
    def price_rupiah(self):
        return f"Rp {int(self.price):,}".replace(',', '.')
    
# ==========================================
# 4. MODEL ORDER (Untuk Cart & Checkout)
# ==========================================
class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.BigInteger, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    order_type = db.Column(db.String(20), nullable=False, default='ONLINE')
    total_amount = db.Column(db.Numeric(15, 2), nullable=False, default=0)
    payment_method = db.Column(db.String(30), nullable=False, default='MANUAL')
    payment_status = db.Column(db.String(20), default='PENDING')
    status = db.Column(db.String(20), default='PENDING')
    
    # TAMBAHKAN 2 KOLOM INI:
    midtrans_snap_token = db.Column(db.String(255), nullable=True)
    midtrans_transaction_id = db.Column(db.String(100), nullable=True)
    
    shipping_address = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=func.now())

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade="all, delete-orphan")
    
    
# ==========================================
# 5. MODEL ORDER ITEM
# ==========================================
class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.BigInteger, primary_key=True)
    order_id = db.Column(db.BigInteger, db.ForeignKey('orders.id'), nullable=False)
    product_id = db.Column(db.BigInteger, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price_at_purchase = db.Column(db.Numeric(15, 2), nullable=False)

    # Relasi ke Product
    product = db.relationship('Product')