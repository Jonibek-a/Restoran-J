from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///restaurant.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), nullable=False)  # customer, waiter, chef, admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('CartItem', backref='cart', lazy=True, cascade='all, delete-orphan')

class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    cart_id = db.Column(db.Integer, db.ForeignKey('cart.id'), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    menu_item = db.relationship('MenuItem')

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    table_number = db.Column(db.Integer, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='bekliyor')  # bekliyor, hazırlanıyor, hazır, tamamlandı, iptal
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')
    user = db.relationship('User')

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    menu_item_id = db.Column(db.Integer, db.ForeignKey('menu_item.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float, nullable=False)
    menu_item = db.relationship('MenuItem')

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.String(200))
    items = db.relationship('MenuItem', backref='category', lazy=True)

class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500))
    price = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(200))
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    is_available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Settings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    restaurant_name = db.Column(db.String(100), default='Restoran Yönetim Sistemi')
    currency = db.Column(db.String(3), default='TRY')
    timezone = db.Column(db.String(50), default='Europe/Istanbul')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user.role == 'waiter':
                return redirect(url_for('waiter_dashboard'))
            elif user.role == 'chef':
                return redirect(url_for('chef_dashboard'))
            elif user.role == 'customer':
                return redirect(url_for('customer_dashboard'))
            else:
                flash('Geçersiz kullanıcı rolü.')
                return redirect(url_for('login'))
        flash('Geçersiz kullanıcı adı veya şifre')
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role')

        if User.query.filter_by(username=username).first():
            flash('Bu kullanıcı adı zaten kullanılıyor')
            return redirect(url_for('signup'))

        user = User(username=username, role=role)
        user.set_password(password)
        
        try:
            db.session.add(user)
            db.session.commit()
            flash('Kayıt başarılı! Lütfen giriş yapın.')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash('Kayıt sırasında bir hata oluştu. Lütfen tekrar deneyin.')
            return redirect(url_for('signup'))
            
    return render_template('signup.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# Dashboard routes
@app.route('/admin_dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    # Get statistics
    today = datetime.utcnow().date()
    start_of_month = today.replace(day=1)
    
    # Calculate daily revenue
    daily_revenue = db.session.query(db.func.sum(Order.total_amount))\
        .filter(db.func.date(Order.created_at) == today)\
        .filter(Order.status == 'tamamlandı')\
        .scalar() or 0
    
    # Calculate monthly revenue
    monthly_revenue = db.session.query(db.func.sum(Order.total_amount))\
        .filter(db.func.date(Order.created_at) >= start_of_month)\
        .filter(Order.status == 'tamamlandı')\
        .scalar() or 0
    
    # Get active orders count
    active_orders = Order.query.filter(Order.status.in_(['bekliyor', 'hazırlanıyor', 'hazır'])).count()
    
    # Get total customers
    total_customers = User.query.filter_by(role='customer').count()
    
    # Get recent orders
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    
    # Get staff list
    staff_list = User.query.filter(User.role.in_(['waiter', 'chef'])).all()
    
    return render_template('admin_dashboard.html',
                         daily_revenue=daily_revenue,
                         monthly_revenue=monthly_revenue,
                         active_orders=active_orders,
                         total_customers=total_customers,
                         recent_orders=recent_orders,
                         staff_list=staff_list)

@app.route('/customer_dashboard')
@login_required
def customer_dashboard():
    if current_user.role != 'customer':
        return redirect(url_for('login'))
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('musteri_dashboard.html', orders=orders)

# Admin Menu Management Routes
@app.route('/admin/menu')
@login_required
def admin_menu():
    if current_user.role != 'admin':
        flash('Bu sayfaya erişim yetkiniz yok.')
        return redirect(url_for('login'))
    
    try:
        categories = Category.query.all()
        items = MenuItem.query.all()
        return render_template('admin/menu.html', categories=categories, items=items)
    except Exception as e:
        flash('Veritabanı hatası oluştu. Lütfen tekrar deneyin.')
        return redirect(url_for('admin_dashboard'))

@app.route('/admin/category/add', methods=['POST'])
@login_required
def add_category():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    name = request.form.get('name')
    description = request.form.get('description')
    
    if Category.query.filter_by(name=name).first():
        flash('Bu kategori zaten mevcut.')
        return redirect(url_for('admin_menu'))
    
    category = Category(name=name, description=description)
    db.session.add(category)
    db.session.commit()
    flash('Kategori başarıyla eklendi.')
    return redirect(url_for('admin_menu'))

@app.route('/admin/category/delete/<int:id>')
@login_required
def delete_category(id):
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    category = Category.query.get_or_404(id)
    db.session.delete(category)
    db.session.commit()
    flash('Kategori başarıyla silindi.')
    return redirect(url_for('admin_menu'))

@app.route('/admin/menu/add', methods=['POST'])
@login_required
def add_menu_item():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    name = request.form.get('name')
    description = request.form.get('description')
    price = float(request.form.get('price'))
    category_id = int(request.form.get('category_id'))
    
    # Handle image upload
    image_url = None
    if 'image' in request.files:
        file = request.files['image']
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            image_url = f"uploads/{filename}"
    
    item = MenuItem(
        name=name,
        description=description,
        price=price,
        category_id=category_id,
        image_url=image_url
    )
    
    db.session.add(item)
    db.session.commit()
    flash('Menü öğesi başarıyla eklendi.')
    return redirect(url_for('admin_menu'))

@app.route('/admin/menu/delete/<int:id>')
@login_required
def delete_menu_item(id):
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    item = MenuItem.query.get_or_404(id)
    
    # Delete image file if exists
    if item.image_url:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], item.image_url.split('/')[-1]))
        except:
            pass
    
    db.session.delete(item)
    db.session.commit()
    flash('Menü öğesi başarıyla silindi.')
    return redirect(url_for('admin_menu'))

@app.route('/admin/menu/edit/<int:id>', methods=['POST'])
@login_required
def edit_menu_item(id):
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    item = MenuItem.query.get_or_404(id)
    
    item.name = request.form.get('name')
    item.description = request.form.get('description')
    item.price = float(request.form.get('price'))
    item.category_id = int(request.form.get('category_id'))
    item.is_available = 'is_available' in request.form
    
    # Handle image upload
    if 'image' in request.files:
        file = request.files['image']
        if file and allowed_file(file.filename):
            # Delete old image if exists
            if item.image_url:
                try:
                    os.remove(os.path.join(app.config['UPLOAD_FOLDER'], item.image_url.split('/')[-1]))
                except:
                    pass
            
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            item.image_url = f"uploads/{filename}"
    
    db.session.commit()
    flash('Menü öğesi başarıyla güncellendi.')
    return redirect(url_for('admin_menu'))

@app.route('/customer/menu')
@login_required
def customer_menu():
    if current_user.role != 'customer':
        flash('Bu sayfaya erişim yetkiniz yok.', 'danger')
        return redirect(url_for('login'))
    
    try:
        categories = Category.query.all()
        items = MenuItem.query.filter_by(is_available=True).all()
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        if not cart:
            cart = Cart(user_id=current_user.id)
            db.session.add(cart)
            db.session.commit()
        
        return render_template('musteri/menu.html', categories=categories, items=items, cart=cart)
    except Exception as e:
        flash('Menü görüntülenirken bir hata oluştu.', 'danger')
        return redirect(url_for('customer_dashboard'))

@app.route('/customer/cart')
@login_required
def view_cart():
    if current_user.role != 'customer':
        flash('Bu sayfaya erişim yetkiniz yok.', 'danger')
        return redirect(url_for('login'))
    
    try:
        # Get existing cart or create new one
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        if not cart:
            cart = Cart(user_id=current_user.id)
            db.session.add(cart)
            db.session.commit()
        
        # Get cart items with menu items
        cart_items = CartItem.query.filter_by(cart_id=cart.id).all()
        
        # Calculate total
        total = sum(item.menu_item.price * item.quantity for item in cart_items)
        
        return render_template('musteri/cart.html', 
                             cart=cart, 
                             cart_items=cart_items,
                             total=total)
    except Exception as e:
        db.session.rollback()
        print(f"Cart error: {str(e)}")  # For debugging
        flash('Sepet görüntülenirken bir hata oluştu.', 'danger')
        return redirect(url_for('customer_menu'))

@app.route('/customer/cart/update/<int:item_id>', methods=['POST'])
@login_required
def update_cart_item(item_id):
    if current_user.role != 'customer':
        flash('Bu işlem için müşteri girişi gereklidir.', 'danger')
        return redirect(url_for('login'))
    
    try:
        quantity = int(request.form.get('quantity', 0))
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        
        if not cart:
            flash('Sepet bulunamadı.', 'danger')
            return redirect(url_for('customer_menu'))
        
        cart_item = CartItem.query.filter_by(cart_id=cart.id, menu_item_id=item_id).first()
        
        if cart_item:
            if quantity > 0:
                cart_item.quantity = quantity
            else:
                db.session.delete(cart_item)
            
            db.session.commit()
            flash('Sepet güncellendi.', 'success')
        else:
            flash('Ürün sepette bulunamadı.', 'danger')
        
        return redirect(url_for('view_cart'))
    except Exception as e:
        db.session.rollback()
        flash('Sepet güncellenirken bir hata oluştu.', 'danger')
        return redirect(url_for('view_cart'))

@app.route('/customer/cart/remove/<int:item_id>')
@login_required
def remove_from_cart(item_id):
    if current_user.role != 'customer':
        flash('Bu işlem için müşteri girişi gereklidir.', 'danger')
        return redirect(url_for('login'))
    
    try:
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        
        if not cart:
            flash('Sepet bulunamadı.', 'danger')
            return redirect(url_for('customer_menu'))
        
        cart_item = CartItem.query.filter_by(cart_id=cart.id, menu_item_id=item_id).first()
        
        if cart_item:
            db.session.delete(cart_item)
            db.session.commit()
            flash('Ürün sepetten kaldırıldı.', 'success')
        else:
            flash('Ürün sepette bulunamadı.', 'danger')
        
        return redirect(url_for('view_cart'))
    except Exception as e:
        db.session.rollback()
        flash('Ürün sepetten kaldırılırken bir hata oluştu.', 'danger')
        return redirect(url_for('view_cart'))

@app.route('/customer/order/place', methods=['POST'])
@login_required
def place_order():
    try:
        if current_user.role != 'customer':
            flash('Bu işlem için müşteri girişi gereklidir.')
            return redirect(url_for('login'))
        
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        if not cart or not cart.items:
            flash('Sepetiniz boş.')
            return redirect(url_for('view_cart'))
        
        table_number = request.form.get('table_number')
        if not table_number:
            flash('Lütfen masa numarası giriniz.')
            return redirect(url_for('view_cart'))
        
        try:
            table_number = int(table_number)
        except ValueError:
            flash('Geçersiz masa numarası.')
            return redirect(url_for('view_cart'))
        
        # Create order
        order = Order(
            user_id=current_user.id,
            table_number=table_number,
            total_amount=sum(item.menu_item.price * item.quantity for item in cart.items),
            status='bekliyor'
        )
        db.session.add(order)
        
        # Create order items
        for cart_item in cart.items:
            order_item = OrderItem(
                order=order,
                menu_item_id=cart_item.menu_item_id,
                quantity=cart_item.quantity,
                price=cart_item.menu_item.price
            )
            db.session.add(order_item)
        
        # Clear cart
        for item in cart.items:
            db.session.delete(item)
        
        db.session.commit()
        flash('Siparişiniz başarıyla oluşturuldu.')
        return redirect(url_for('customer_dashboard'))
        
    except Exception as e:
        db.session.rollback()
        print(f"Error placing order: {str(e)}")  # This will show in the console
        flash('Sipariş oluşturulurken bir hata oluştu. Lütfen tekrar deneyin.')
        return redirect(url_for('view_cart'))

@app.route('/customer/orders')
@login_required
def customer_orders():
    if current_user.role != 'customer':
        return redirect(url_for('login'))
    
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('musteri/orders.html', orders=orders)

@app.route('/customer/order/cancel/<int:order_id>')
@login_required
def cancel_order(order_id):
    if current_user.role != 'customer':
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        flash('Bu siparişi iptal etme yetkiniz yok.')
        return redirect(url_for('customer_orders'))
    
    if order.status in ['bekliyor', 'hazırlanıyor']:
        order.status = 'iptal'
        db.session.commit()
        flash('Sipariş iptal edildi.')
    else:
        flash('Bu sipariş artık iptal edilemez.')
    
    return redirect(url_for('customer_orders'))

@app.route('/debug/db-status')
def debug_db_status():
    try:
        # Check if tables exist
        tables = {
            'User': User.query.first() is not None,
            'Cart': Cart.query.first() is not None,
            'CartItem': CartItem.query.first() is not None,
            'Order': Order.query.first() is not None,
            'OrderItem': OrderItem.query.first() is not None,
            'Category': Category.query.first() is not None,
            'MenuItem': MenuItem.query.first() is not None
        }
        
        # Check if database is writable
        test_user = User(username='test_user', role='customer')
        test_user.set_password('test_password')
        db.session.add(test_user)
        db.session.commit()
        db.session.delete(test_user)
        db.session.commit()
        
        return {
            'status': 'success',
            'tables': tables,
            'message': 'Database is working correctly'
        }
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'message': 'Database error occurred'
        }

@app.route('/chef/dashboard')
@login_required
def chef_dashboard():
    if current_user.role != 'chef':
        flash('Bu sayfaya erişim yetkiniz yok.', 'danger')
        return redirect(url_for('index'))
    
    # Get all active orders (waiting or being prepared)
    orders = Order.query.filter(Order.status.in_(['bekliyor', 'hazırlanıyor', 'hazır'])).order_by(Order.created_at.desc()).all()
    return render_template('sef_dashboard.html', orders=orders)

@app.route('/waiter/dashboard')
@login_required
def waiter_dashboard():
    if current_user.role != 'waiter':
        flash('Bu sayfaya erişim yetkiniz yok.', 'danger')
        return redirect(url_for('index'))
    
    # Get all orders
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('garson_dashboard.html', orders=orders)

@app.route('/order/<int:order_id>/update', methods=['POST'])
@login_required
def update_order_status(order_id):
    if current_user.role not in ['chef', 'waiter']:
        flash('Bu işlem için yetkiniz yok.', 'danger')
        return redirect(url_for('index'))
    
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('status')
    
    if not new_status:
        flash('Geçersiz sipariş durumu.', 'danger')
        return redirect(url_for('index'))
    
    # Validate status transitions
    valid_transitions = {
        'chef': {
            'bekliyor': ['hazırlanıyor'],
            'hazırlanıyor': ['hazır']
        },
        'waiter': {
            'hazır': ['tamamlandı']
        }
    }
    
    if current_user.role in valid_transitions and order.status in valid_transitions[current_user.role]:
        if new_status not in valid_transitions[current_user.role][order.status]:
            flash('Geçersiz durum değişikliği.', 'danger')
            return redirect(url_for('index'))
    else:
        flash('Bu durum değişikliğini yapma yetkiniz yok.', 'danger')
        return redirect(url_for('index'))
    
    try:
        order.status = new_status
        db.session.commit()
        flash('Sipariş durumu güncellendi.', 'success')
    except Exception as e:
        db.session.rollback()
        flash('Sipariş durumu güncellenirken bir hata oluştu.', 'danger')
    
    # Redirect based on user role
    if current_user.role == 'chef':
        return redirect(url_for('chef_dashboard'))
    else:
        return redirect(url_for('waiter_dashboard'))

@app.route('/create-test-account')
def create_test_account():
    try:
        # Check if test customer already exists
        test_user = User.query.filter_by(username='test_customer').first()
        if test_user:
            flash('Test hesabı zaten mevcut. Kullanıcı adı: test_customer, Şifre: test123')
            return redirect(url_for('login'))
        
        # Create test customer account
        user = User(username='test_customer', role='customer')
        user.set_password('test123')
        db.session.add(user)
        db.session.commit()
        
        flash('Test hesabı oluşturuldu. Kullanıcı adı: test_customer, Şifre: test123')
        return redirect(url_for('login'))
    except Exception as e:
        db.session.rollback()
        flash('Test hesabı oluşturulurken bir hata oluştu.')
        return redirect(url_for('login'))

@app.route('/admin/staff/add', methods=['GET', 'POST'])
@login_required
def add_staff():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        role = request.form.get('role')
        
        if User.query.filter_by(username=username).first():
            flash('Bu kullanıcı adı zaten kullanılıyor.')
            return redirect(url_for('add_staff'))
        
        user = User(username=username, role=role)
        user.set_password(password)
        
        try:
            db.session.add(user)
            db.session.commit()
            flash('Personel başarıyla eklendi.')
            return redirect(url_for('admin_dashboard'))
        except Exception as e:
            db.session.rollback()
            flash('Personel eklenirken bir hata oluştu.')
            return redirect(url_for('add_staff'))
    
    return render_template('admin/add_staff.html')

@app.route('/admin/staff/edit/<int:staff_id>', methods=['GET', 'POST'])
@login_required
def edit_staff(staff_id):
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    staff = User.query.get_or_404(staff_id)
    
    if request.method == 'POST':
        username = request.form.get('username')
        role = request.form.get('role')
        password = request.form.get('password')
        
        # Check if username is already taken by another user
        existing_user = User.query.filter(User.username == username, User.id != staff_id).first()
        if existing_user:
            flash('Bu kullanıcı adı zaten kullanılıyor.')
            return redirect(url_for('edit_staff', staff_id=staff_id))
        
        staff.username = username
        staff.role = role
        
        if password:  # Only update password if a new one is provided
            staff.set_password(password)
        
        try:
            db.session.commit()
            flash('Personel bilgileri güncellendi.')
            return redirect(url_for('admin_dashboard'))
        except Exception as e:
            db.session.rollback()
            flash('Personel bilgileri güncellenirken bir hata oluştu.')
            return redirect(url_for('edit_staff', staff_id=staff_id))
    
    return render_template('admin/edit_staff.html', staff=staff)

@app.route('/admin/staff/delete/<int:staff_id>', methods=['POST'])
@login_required
def delete_staff(staff_id):
    if current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    staff = User.query.get_or_404(staff_id)
    
    try:
        db.session.delete(staff)
        db.session.commit()
        return jsonify({'success': True})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)})

@app.route('/admin/reports')
@login_required
def admin_reports():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    # Get date range from query parameters
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Default to current month if no dates provided
    if not start_date or not end_date:
        today = datetime.utcnow().date()
        start_date = today.replace(day=1)
        end_date = today
    
    # Convert string dates to datetime objects
    if isinstance(start_date, str):
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    if isinstance(end_date, str):
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Get orders within date range
    orders = Order.query.filter(
        db.func.date(Order.created_at) >= start_date,
        db.func.date(Order.created_at) <= end_date
    ).order_by(Order.created_at.desc()).all()
    
    # Calculate statistics
    total_revenue = sum(order.total_amount for order in orders if order.status == 'tamamlandı')
    total_orders = len(orders)
    completed_orders = len([o for o in orders if o.status == 'tamamlandı'])
    
    return render_template('admin/reports.html',
                         orders=orders,
                         total_revenue=total_revenue,
                         total_orders=total_orders,
                         completed_orders=completed_orders,
                         start_date=start_date,
                         end_date=end_date)

@app.route('/admin/settings')
@login_required
def admin_settings():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    settings = Settings.query.first()
    if not settings:
        settings = Settings()
        db.session.add(settings)
        db.session.commit()
    
    return render_template('admin/settings.html', settings=settings)

@app.route('/admin/profile/update', methods=['POST'])
@login_required
def update_admin_profile():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    username = request.form.get('username')
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not current_user.check_password(current_password):
        flash('Mevcut şifre yanlış.')
        return redirect(url_for('admin_settings'))
    
    if username != current_user.username:
        if User.query.filter_by(username=username).first():
            flash('Bu kullanıcı adı zaten kullanılıyor.')
            return redirect(url_for('admin_settings'))
        current_user.username = username
    
    if new_password:
        if new_password != confirm_password:
            flash('Yeni şifreler eşleşmiyor.')
            return redirect(url_for('admin_settings'))
        current_user.set_password(new_password)
    
    try:
        db.session.commit()
        flash('Profil bilgileri güncellendi.')
    except Exception as e:
        db.session.rollback()
        flash('Profil güncellenirken bir hata oluştu.')
    
    return redirect(url_for('admin_settings'))

@app.route('/admin/settings/update', methods=['POST'])
@login_required
def update_system_settings():
    if current_user.role != 'admin':
        return redirect(url_for('login'))
    
    settings = Settings.query.first()
    if not settings:
        settings = Settings()
        db.session.add(settings)
    
    settings.restaurant_name = request.form.get('restaurant_name')
    settings.currency = request.form.get('currency')
    settings.timezone = request.form.get('timezone')
    
    try:
        db.session.commit()
        flash('Sistem ayarları güncellendi.')
    except Exception as e:
        db.session.rollback()
        flash('Ayarlar güncellenirken bir hata oluştu.')
    
    return redirect(url_for('admin_settings'))

@app.route('/customer/cart/add/<int:item_id>', methods=['POST'])
@login_required
def add_to_cart(item_id):
    if current_user.role != 'customer':
        flash('Bu işlem için müşteri girişi gereklidir.', 'danger')
        return redirect(url_for('login'))
    
    try:
        quantity = int(request.form.get('quantity', 1))
        menu_item = MenuItem.query.get_or_404(item_id)
        
        # Get or create cart
        cart = Cart.query.filter_by(user_id=current_user.id).first()
        if not cart:
            cart = Cart(user_id=current_user.id)
            db.session.add(cart)
            db.session.commit()
        
        # Check if item already in cart
        cart_item = CartItem.query.filter_by(cart_id=cart.id, menu_item_id=item_id).first()
        if cart_item:
            cart_item.quantity += quantity
        else:
            cart_item = CartItem(cart_id=cart.id, menu_item_id=item_id, quantity=quantity)
            db.session.add(cart_item)
        
        db.session.commit()
        flash('Ürün sepete eklendi.', 'success')
        return redirect(url_for('customer_menu'))
    except Exception as e:
        db.session.rollback()
        flash('Ürün sepete eklenirken bir hata oluştu.', 'danger')
        return redirect(url_for('customer_menu'))

if __name__ == '__main__':
    with app.app_context():
        try:
            db.create_all()
            print("Database tables created successfully!")
        except Exception as e:
            print(f"Error creating database tables: {e}")
    app.run(debug=True, port=5002)
