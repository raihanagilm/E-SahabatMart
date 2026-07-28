from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user
from app import db
from app.models import Product, Order, OrderItem
import uuid

cart_bp = Blueprint('cart', __name__)

def get_cart_count(user):
    if user and user.is_authenticated:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

@cart_bp.route('/add-to-cart/<int:product_id>', methods=['POST'])
@login_required
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    if product.stock <= 0:
        flash('Maaf, stok produk habis.', 'danger')
        return redirect(request.referrer or url_for('product.home'))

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
    return redirect(request.referrer or url_for('product.home'))

@cart_bp.route('/cart')
@login_required
def cart():
    cart = current_user.get_active_cart()
    
    cart_items = []
    total_amount = 0
    
    if cart:
        for item in cart.items:
            product = Product.query.get(item.product_id)
            if product:
                subtotal = item.quantity * item.price_at_purchase
                cart_items.append({
                    'item': item,
                    'product': product,
                    'subtotal': subtotal
                })
                total_amount += subtotal
    
    return render_template(
        'cart.html',
        title="Keranjang Belanja",
        cart_items=cart_items,
        total_amount=total_amount,
        cart_count=get_cart_count(current_user)
    )

@cart_bp.route('/cart/update/<int:item_id>', methods=['POST'])
@login_required
def update_cart_item(item_id):
    cart_item = OrderItem.query.get_or_404(item_id)
    cart = current_user.get_active_cart()
    
    if not cart or cart_item.order_id != cart.id:
        flash('Akses ditolak.', 'danger')
        return redirect(url_for('cart.cart'))
    
    action = request.form.get('action')
    
    if action == 'increase':
        cart_item.quantity += 1
    elif action == 'decrease':
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
    elif action == 'remove':
        db.session.delete(cart_item)
        db.session.commit()
        flash('Item dihapus dari keranjang.', 'info')
        return redirect(url_for('cart.cart'))
    
    cart.total_amount = sum(item.quantity * item.price_at_purchase for item in cart.items)
    db.session.commit()
    
    flash('Keranjang diperbarui.', 'success')
    return redirect(url_for('cart.cart'))