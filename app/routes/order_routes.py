from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app, jsonify, abort, send_file
from flask_login import login_required, current_user
from app import db
from app.models import Product, Order, OrderItem
import midtransclient
import uuid
import qrcode
import io
import base64
from datetime import datetime, timezone, timedelta

order_bp = Blueprint('order', __name__)

def get_cart_count(user):
    if user and user.is_authenticated:
        cart = user.get_active_cart()
        if cart:
            return sum(item.quantity for item in cart.items)
    return 0

# ==========================================
# CHECKOUT
# ==========================================
@order_bp.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart = current_user.get_active_cart()
    
    if not cart or len(cart.items) == 0:
        flash('Keranjang Anda kosong.', 'warning')
        return redirect(url_for('cart.cart'))
    
    if cart.status != 'CART':
        flash('Pesanan ini sudah diproses. Silakan buat pesanan baru.', 'warning')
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
        
        # Generate order number
        cart.order_number = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        cart.status = 'PENDING'
        
        db.session.commit()
        
        # Jika Midtrans
        if payment_method == 'MIDTRANS':
            try:
                is_production = current_app.config.get('MIDTRANS_IS_PRODUCTION', False)
                server_key = current_app.config.get('MIDTRANS_SERVER_KEY')
                
                if not server_key:
                    flash('Konfigurasi Midtrans belum lengkap.', 'danger')
                    return redirect(url_for('order.order_success', order_id=cart.id))
                
                snap = midtransclient.Snap(
                    is_production=is_production,
                    server_key=server_key
                )
                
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
                        "gopay", "shopeepay", "qris", "bank_transfer", "credit_card", 
                        "echannel", "permata_va", "bca_va", "bni_va", "other_va"
                    ],
                    "credit_card": {"secure": True},
                    "expiry": {
                        "start_time": datetime.now(timezone(timedelta(hours=7))).strftime('%Y-%m-%d %H:%M:%S %z'),
                        "unit": "hours",
                        "duration": 24
                    }
                }
                
                snap_token_response = snap.create_transaction_token(transaction_param)
                cart.midtrans_snap_token = snap_token_response
                db.session.commit()
                
                flash('Pesanan berhasil dibuat! Silakan lakukan pembayaran.', 'success')
                return redirect(url_for('order.payment_page', order_id=cart.id))
                
            except Exception as e:
                print(f"[ERROR] Midtrans error: {e}")
                flash(f'Error pembayaran: {str(e)}', 'danger')
                return redirect(url_for('order.order_success', order_id=cart.id))
        
        # Jika QR Cash
        elif payment_method == 'QR_CASH':
            flash('Pesanan berhasil dibuat! Silakan tunjukkan QR Code ke kasir.', 'success')
            return redirect(url_for('order.qr_code_page', order_id=cart.id))
        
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

# ==========================================
# PAYMENT PAGE (Midtrans)
# ==========================================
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
        snap_token=order.midtrans_snap_token,
        cart_count=get_cart_count(current_user)
    )

# ==========================================
# ORDER SUCCESS
# ==========================================
@order_bp.route('/order-success/<int:order_id>')
@login_required
def order_success(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        abort(403)
    
    return render_template(
        'order_success.html',
        title="Pesanan Berhasil",
        order=order,
        cart_count=get_cart_count(current_user)
    )

# ==========================================
# ORDERS LIST
# ==========================================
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

# ==========================================
# ORDER DETAIL
# ==========================================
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
        total_amount=total_amount,
        cart_count=get_cart_count(current_user)
    )

# ==========================================
# CANCEL ORDER
# ==========================================
@order_bp.route('/cancel-order/<int:order_id>', methods=['POST'])
@login_required
def cancel_order(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        flash('Akses ditolak.', 'danger')
        return redirect(url_for('order.orders'))
    
    if order.status != 'PENDING':
        flash('Pesanan tidak dapat dibatalkan.', 'warning')
        return redirect(url_for('order.orders'))
    
    # Kembalikan stok
    for item in order.items:
        product = Product.query.get(item.product_id)
        if product:
            product.stock += item.quantity
    
    # Update status
    order.status = 'CANCELLED'
    order.payment_status = 'CANCELLED'
    
    db.session.commit()
    
    flash('Pesanan berhasil dibatalkan. Stok telah dikembalikan.', 'info')
    return redirect(url_for('order.orders'))

# ==========================================
# MIDTRANS CALLBACK
# ==========================================
@order_bp.route('/midtrans-callback', methods=['POST'])
def midtrans_callback():
    """
    Endpoint untuk menerima notifikasi dari Midtrans
    """
    print("=" * 50)
    print("[MIDTRANS CALLBACK] Received notification")
    print("=" * 50)
    
    try:
        # Log raw request untuk debug
        print(f"[DEBUG] Headers: {request.headers}")
        print(f"[DEBUG] Raw data: {request.data}")
        
        # Ambil data dari request
        data = request.get_json()
        
        if not data:
            print("[ERROR] No JSON data received")
            return jsonify({"status": "error", "message": "No data"}), 400
        
        print(f"[DEBUG] Parsed data: {data}")
        
        order_id = data.get('order_id')
        transaction_status = data.get('transaction_status')
        fraud_status = data.get('fraud_status')
        payment_type = data.get('payment_type')
        
        print(f"[MIDTRANS CALLBACK] Order: {order_id}, Status: {transaction_status}, Fraud: {fraud_status}")
        
        # Cari order di database
        order = Order.query.filter_by(order_number=order_id).first()
        if not order:
            print(f"[ERROR] Order not found: {order_id}")
            return jsonify({"status": "error", "message": "Order not found"}), 404
        
        print(f"[DEBUG] Order found: {order.order_number}, current status: {order.status}")
        
        # Update status berdasarkan transaction_status
        if transaction_status == 'capture':
            if fraud_status == 'challenge':
                order.payment_status = 'CHALLENGE'
                print("[DEBUG] Status set to CHALLENGE")
            elif fraud_status == 'accept':
                order.payment_status = 'SUCCESS'
                order.status = 'COMPLETED'
                print("[DEBUG] Status set to SUCCESS & COMPLETED")
        elif transaction_status == 'settlement':
            order.payment_status = 'SUCCESS'
            order.status = 'COMPLETED'
            print("[DEBUG] Status set to SUCCESS & COMPLETED (settlement)")
        elif transaction_status in ['cancel', 'deny', 'expire']:
            order.payment_status = 'FAILED'
            order.status = 'CANCELLED'
            print("[DEBUG] Status set to FAILED & CANCELLED")
            
            # Kembalikan stok jika order dibatalkan
            for item in order.items:
                product = Product.query.get(item.product_id)
                if product:
                    product.stock += item.quantity
                    print(f"[DEBUG] Stock returned for product {product.id}: +{item.quantity}")
        
        order.midtrans_transaction_id = data.get('transaction_id')
        db.session.commit()
        
        print(f"[SUCCESS] Order {order_id} updated to status: {order.status}, payment: {order.payment_status}")
        print("=" * 50)
        
        return jsonify({"status": "success"}), 200
        
    except Exception as e:
        print(f"[ERROR] Midtrans callback error: {e}")
        import traceback
        traceback.print_exc()
        print("=" * 50)
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# QR CODE PAGE (Untuk User)
# ==========================================
@order_bp.route('/qr-code/<int:order_id>')
@login_required
def qr_code_page(order_id):
    """Halaman untuk menampilkan QR Code"""
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        abort(403)
    
    # Generate QR Code
    qr_data = f"{request.host_url}verify-payment/{order.order_number}"
    
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(qr_data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to base64
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    
    return render_template(
        'qr_code.html',
        title="QR Code Pembayaran",
        order=order,
        qr_image=img_str,
        cart_count=get_cart_count(current_user)
    )

# ==========================================
# VERIFY PAYMENT (Untuk Kasir)
# ==========================================
@order_bp.route('/verify-payment/<order_number>')
@login_required
def verify_payment(order_number):
    """Halaman untuk kasir verifikasi pembayaran"""
    order = Order.query.filter_by(order_number=order_number).first_or_404()
    
    # Cek apakah user adalah kasir
    if current_user.role not in ['KARYAWAN_KASIR', 'SUPER_KASIR']:
        flash('Anda tidak memiliki akses untuk memverifikasi pembayaran.', 'danger')
        return redirect(url_for('product.home'))
    
    return render_template(
        'verify_payment.html',
        title="Verifikasi Pembayaran",
        order=order,
        cart_count=get_cart_count(current_user)
    )

# ==========================================
# CONFIRM PAYMENT (Untuk Kasir)
# ==========================================
@order_bp.route('/confirm-payment/<int:order_id>', methods=['POST'])
@login_required
def confirm_payment(order_id):
    """Endpoint untuk kasir konfirmasi pembayaran"""
    order = Order.query.get_or_404(order_id)
    
    # Cek apakah user adalah kasir
    if current_user.role not in ['KARYAWAN_KASIR', 'SUPER_KASIR']:
        flash('Akses ditolak.', 'danger')
        return redirect(url_for('product.home'))
    
    if order.status != 'PENDING':
        flash('Pesanan ini sudah diproses.', 'warning')
        return redirect(url_for('order.verify_payment', order_number=order.order_number))
    
    # Update status
    order.payment_status = 'SUCCESS'
    order.status = 'COMPLETED'
    order.midtrans_transaction_id = f"CASH-{uuid.uuid4().hex[:8].upper()}"
    
    db.session.commit()
    
    flash(f'Pembayaran untuk pesanan {order.order_number} berhasil dikonfirmasi!', 'success')
    return redirect(url_for('order.verify_payment', order_number=order.order_number))