from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app import db

profile_bp = Blueprint('profile', __name__)

@profile_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = current_user
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'update_name':
            new_name = request.form.get('full_name', '').strip()
            if new_name:
                user.full_name = new_name
                db.session.commit()
                flash('Nama berhasil diperbarui!', 'success')
                return redirect(url_for('profile.profile'))
        
        elif action == 'update_password':
            current_password = request.form.get('current_password', '')
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')
            
            if not current_password or not new_password or not confirm_password:
                flash('Semua field password harus diisi.', 'danger')
                return redirect(url_for('profile.profile'))
            
            if new_password != confirm_password:
                flash('Password baru dan konfirmasi tidak cocok.', 'danger')
                return redirect(url_for('profile.profile'))
            
            if len(new_password) < 6:
                flash('Password minimal 6 karakter.', 'danger')
                return redirect(url_for('profile.profile'))
            
            if user.password_hash:
                if not check_password_hash(user.password_hash, current_password):
                    flash('Password lama salah.', 'danger')
                    return redirect(url_for('profile.profile'))
            
            user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            flash('Password berhasil diperbarui!', 'success')
            return redirect(url_for('profile.profile'))
            
    return render_template('profile.html', title="Pengaturan Akun", user=user)