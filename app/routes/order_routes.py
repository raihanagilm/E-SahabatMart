from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app, jsonify, abort
from flask_login import login_required, current_user
from app import db
from app.models import Product, Order, OrderItem
import midtransclient
import uuid

order_bp = Blueprint('order', __name__)

def get_cart_count(user):
    if user and user.is_authenticated:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

@order_bp.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart = current_user.get_active_cart()
    
    if not cart or len(cart.items) == 0:
        flash('Keranjang Anda kosong.', 'warning')
        return redirect(url_for('cart.cart'))
    
    if request.method == 'POST':
        shipping_address = request.form.get('shipping_address', '').strip()
        payment_method = request.form.get('payment_method', 'MIDTRANS')
        
        if not shipping_address:
            flash('Alamat pengiriman harus diisi.', 'danger')
            return redirect(url_for('order.checkout'))
        
        # Update order
        cart.shipping_address = shipping_address
        cart.payment_method = payment_method
        
        # Kurangi stok
        for item in cart.items:
            product = Product.query.get(item.product_id)
            if product:
                if product.stock < item.quantity:
                    flash(f'Stok {product.name} tidak mencukupi.', 'danger')
                    db.session.rollback()
                    return redirect(url_for('order.checkout'))
                product.stock -= item.quantity
        
        # Generate order number yang unik
        cart.order_number = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        cart.status = 'PENDING'
        
        db.session.commit()
        
        # Jika pakai Midtrans, buat Snap Token
        if payment_method == 'MIDTRANS':
            try:
                # Inisialisasi Midtrans client
                is_production = current_app.config.get('MIDTRANS_IS_PRODUCTION', False)
                server_key = current_app.config.get('MIDTRANS_SERVER_KEY')
                
                if not server_key:
                    flash('Konfigurasi Midtrans belum lengkap.', 'danger')
                    return redirect(url_for('order.order_success', order_id=cart.id))
                
                snap = midtransclient.Snap(
                    is_production=is_production,
                    server_key=server_key
                )
                
                # Buat parameter transaksi
                transaction_param = {
                    "transaction_details": {
                        "order_id": cart.order_number,
                        "gross_amount": int(cart.total_amount)
                    },
                    "customer_details": {
                        "first_name": current_user.full_name,
                        "email": current_user.email
                    },
                    "enabled_payments": [
                        "gopay", "bank_transfer", "credit_card", 
                        "cimb_clicks", "bca_klikbca", "bri_epay",
                        "echannel", "permata_va", "bca_va", "bni_va",
                        "other_va", "conv_store", "gci", "danamon_online"
                    ],
                    "credit_card": {
                        "secure": True
                    },
                    "expiry": {
                        "start_time": __import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S %z'),
                        "unit": "hours",
                        "duration": 24
                    }
                }
                
                # Create Snap Token
                snap_token_response = snap.create_transaction_token(transaction_param)
                
                # Simpan snap token di database
                cart.midtrans_snap_token = snap_token_response
                db.session.commit()
                
                flash('Pesanan berhasil dibuat! Silakan lakukan pembayaran.', 'success')
                return redirect(url_for('order.payment_page', order_id=cart.id))
                
            except Exception as e:
                print(f"[ERROR] Midtrans error: {e}")
                flash(f'Error pembayaran: {str(e)}', 'danger')
                return redirect(url_for('order.order_success', order_id=cart.id))
        
        # Jika manual, langsung ke success
        flash('Pesanan berhasil dibuat!', 'success')
        return redirect(url_for('order.order_success', order_id=cart.id))
    
    # GET: Tampilkan halaman checkout
    cart_items = []
    total_amount = 0
    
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
        'checkout.html',
        title="Checkout",
        cart_items=cart_items,
        total_amount=total_amount,
        cart_count=get_cart_count(current_user)
    )

@order_bp.route('/payment/<int:order_id>')
@login_required
def payment_page(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        abort(403)
    
    if not order.midtrans_snap_token:
        flash('Token pembayaran tidak ditemukan.', 'danger')
        return redirect(url_for('order.order_detail', order_id=order_id))
    
    return render_template(
        'payment.html',
        title="Pembayaran",
        order=order,
        snap_token=order.midtrans_snap_token
    )

@order_bp.route('/order-success/<int:order_id>')
@login_required
def order_success(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        abort(403)
    
    return render_template(
        'order_success.html',
        title="Pesanan Berhasil",
        order=order
    )

@order_bp.route('/orders')
@login_required
def orders():
    user_orders = Order.query.filter(
        Order.user_id == current_user.id,
        Order.status != 'CART'
    ).order_by(Order.created_at.desc()).all()
    
    return render_template(
        'orders.html',
        title="Pesanan Saya",
        orders=user_orders,
        cart_count=get_cart_count(current_user)
    )

@order_bp.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        abort(403)
    
    cart_items = []
    total_amount = 0
    
    for item in order.items:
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
        'order_detail.html',
        title=f"Detail Pesanan #{order.order_number}",
        order=order,
        cart_items=cart_items,
        total_amount=total_amount
    )

@order_bp.route('/midtrans-callback', methods=['POST'])
def midtrans_callback():
    """
    Endpoint untuk menerima notifikasi dari Midtrans
    """
    try:
        # Verifikasi signature key
        signature_key = request.headers.get('X-Signature-Key')
        if not signature_key:
            return jsonify({"status": "error", "message": "Missing signature"}), 401
        
        # Ambil data dari request
        data = request.get_json()
        order_id = data.get('order_id')
        transaction_status = data.get('transaction_status')
        fraud_status = data.get('fraud_status')
        payment_type = data.get('payment_type')
        
        # Cari order di database
        order = Order.query.filter_by(order_number=order_id).first()
        if not order:
            return jsonify({"status": "error", "message": "Order not found"}), 404
        
        # Update status berdasarkan transaction_status
        if transaction_status == 'capture':
            if fraud_status == 'challenge':
                order.payment_status = 'CHALLENGE'
            elif fraud_status == 'accept':
                order.payment_status = 'SUCCESS'
                order.status = 'COMPLETED'
        elif transaction_status == 'settlement':
            order.payment_status = 'SUCCESS'
            order.status = 'COMPLETED'
        elif transaction_status in ['cancel', 'deny', 'expire']:
            order.payment_status = 'FAILED'
            order.status = 'CANCELLED'
            
            # Kembalikan stok jika order dibatalkan
            for item in order.items:
                product = Product.query.get(item.product_id)
                if product:
                    product.stock += item.quantity
        
        order.midtrans_transaction_id = data.get('transaction_id')
        db.session.commit()
        
        return jsonify({"status": "success"}), 200
        
    except Exception as e:
        print(f"[ERROR] Midtrans callback error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500