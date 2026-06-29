from flask import Flask, render_template, request, flash, session, redirect, url_for
from werkzeug.utils import secure_filename
from model import FriendList, db, User
from datetime import datetime, date
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
import os
from flask_migrate import Migrate
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)

# Database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///friend.db'
db.init_app(app)
migrate = Migrate(app, db)

# App Key
app.config['SECRET_KEY'] = 'secret key'

# File Upload
app.config['UPLOAD_FOLDER'] = 'static/images/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# --- Flask-Login Setup ---
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'  # Redirects users here if @login_required triggers
login_manager.login_message_category = 'info'

with app.app_context():
    db.create_all()

# Flask-Login user loader callback
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.route('/dashboard')
@login_required
def dashboard():
    today = date.today()

    if current_user.role == 'admin':
        total_users = User.query.count()
        total_tracked_friends = FriendList.query.count()

        # System-wide birthdays today
        birthdays_today = [friend for friend in FriendList.query.all() if friend.is_today ]

        new_birthday_today = []
        all_friends =  FriendList.query.all()
        for friend in all_friends:
            if friend.is_today:
                new_birthday_today.append(friend)

        recent_additions = FriendList.query.order_by(FriendList.created_at.desc()).limit(10).all()

        return render_template('admin/dashboard.html', 
                               role='admin',
                               stat_1=total_users, stat_1_label="Total Registered Users",
                               stat_2=total_tracked_friends, stat_2_label="Total Tracked Friends System-wide",
                               stat_3=len(birthdays_today), stat_3_label="Birthdays Today (Global)",
                               recent_items=recent_additions)
    else:
        # Guest metrics: Isolated to current user's data
        user_friends = current_user.friends  # Using your backref
        
        total_friends = len(user_friends)
        birthdays_today = [friend for friend in user_friends if friend.is_today]
        upcoming_birthdays = [friend for friend in user_friends if friend.is_upcoming]
        
        # Sort upcoming friends by closest birthday
        upcoming_birthdays.sort(key=lambda x: x.days_until)
        
        return render_template('admin/dashboard.html', 
                               role='guest',
                               stat_1=total_friends, stat_1_label="My Tracked Friends",
                               stat_2=len(birthdays_today), stat_2_label="Birthdays Today",
                               stat_3=len(upcoming_birthdays), stat_3_label="Upcoming Birthdays",
                               recent_items=upcoming_birthdays[:5]) # Show next 5 upcoming
        

@app.route('/')
def home():
    today = date.today()
    
    all_friends = FriendList.query.all()
    
    todays_birthdays = []
    return render_template('index.html', friends=all_friends)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Check if user already exists
        user_exists = User.query.filter_by(email=email).first()
        # return user_exists.first_name
        if user_exists:
            flash('Email already exists.', 'danger')
            return render_template('register.html')
            
        # Create new user with hashed password
        password_hash = generate_password_hash(password)
        new_user = User(first_name=first_name, last_name=last_name, email=email, password_hash=password_hash)
        # new_user.set_password(password)
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        remember = True if request.form.get('remember') else False
        
        user = User.query.filter_by(email=email).first()
        
        # Verify user exists and password matches hash
        if not user or not user.check_password(password):
            flash('Invalid email or password.', 'danger')
            return redirect(url_for('login'))
            
        # Log the user in
        login_user(user, remember=remember)
        flash(f'Welcome back, {user.first_name}!', 'success')
        return redirect(url_for('dashboard'))
        
    return render_template('login.html')

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        
        # Security best practice: Don't explicitly reveal if an email doesn't exist.
        # Just show a success message regardless to prevent user enumeration attacks.
        if user:
            token = user.get_reset_token()
            reset_url = url_for('reset_password', token=token, _external=True)
            
            msg = Message('Password Reset Request', recipients=[user.email])
            msg.body = f'''To reset your password, visit the following link:
{reset_url}

If you did not make this request, simply ignore this email and no changes will be made.
This link will expire in 30 minutes.
'''
            try:
                mail.send(msg)
            except Exception as e:
                flash('An error occurred sending the reset email. Please try again later.', 'danger')
                return redirect(url_for('forgot_password'))
                
        flash('An email has been sent with instructions to reset your password if that account exists.', 'info')
        return redirect(url_for('login'))
        
    return render_template('forgot_password.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))
    

@app.route('/friend_list')
@login_required
def friend_list():
    user = current_user
    if user.role == 'admin':
        friend_list = FriendList.query.all()
    else:
        friend_list = user.friends
    return render_template('friend_list.html', friend_list=friend_list)

@app.route('/add_friend', methods=['GET', 'POST'])
def add_friend():
    errors = {}
    
    if request.method == 'POST':
        # 1. Get and strip data
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        birthday = request.form.get('birthday', '').strip()
        
        # 2. Validation Logic
        if not name:
            errors['name_err'] = 'Name is required'
        
        if not email:
            errors['email_err'] = 'Email is required'
        elif '@' not in email:
            errors['email_err'] = 'Invalid email address'

        # Check if email already exists in database
        if email:
            existing_friend = FriendList.query.filter_by(email=email).first()
            if existing_friend:
                errors['email_err'] = 'This email is already registered in our system.'
            
        if not birthday:
            errors['birthday_err'] = 'Birthday is required'
            
        # 3. Stop if there are errors
        if errors:
            return render_template('add_friend.html', errors=errors)

        # 4. Process Data & Save
        try:
            dob = datetime.strptime(birthday, "%Y-%m-%d").date()
           
            filename = ''
            # File handling
            if 'upload' in request.files and request.files['upload'].filename != '':
                file = request.files['upload']
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

            # Database operation
            new_friend = FriendList(name=name, email=email, dob=dob, profile_pix=filename, user_id=current_user.id)
            db.session.add(new_friend)
            db.session.commit()

            flash('Record created successfully', 'success')
            return redirect(url_for('friend_list'))

        except ValueError:
            # This handles invalid date formats
            errors['birthday_err'] = 'Invalid date format'
            return render_template('add_friend.html', errors=errors)
            
        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred: {str(e)}', 'danger')
            return render_template('add_friend.html', errors=errors)

    return render_template('add_friend.html', errors=errors)

@app.route('/rditfriend/<int:id>', methods=['GET', 'POST'])
def edit_friend(id):
    errors = {}
    
    if request.method == 'POST':
        # 1. Get and strip data
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        birthday = request.form.get('birthday', '').strip()
        
        # 2. Validation Logic
        if not name:
            errors['name_err'] = 'Name is required'
        
        if not email:
            errors['email_err'] = 'Email is required'
        elif '@' not in email:
            errors['email_err'] = 'Invalid email address'

        # Check if email already exists in database
        if email:
            existing_friend = FriendList.query.filter_by(email=email).first()
            if existing_friend:
                errors['email_err'] = 'This email is already registered in our system.'
            
        if not birthday:
            errors['birthday_err'] = 'Birthday is required'
            
        # 3. Stop if there are errors
        if errors:
            return render_template('add_friend.html', errors=errors)

        # 4. Process Data & Save
        try:
            dob = datetime.strptime(birthday, "%Y-%m-%d").date()
           
            filename = ''
            # File handling
            if 'upload' in request.files and request.files['upload'].filename != '':
                file = request.files['upload']
                filename = secure_filename(file.filename)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

            # Database operation
            new_friend = FriendList(name=name, email=email, dob=dob, profile_pix=filename)
            db.session.add(new_friend)
            db.session.commit()

            flash('Record created successfully', 'success')
            return redirect(url_for('friend_list'))

        except ValueError:
            # This handles invalid date formats
            errors['birthday_err'] = 'Invalid date format'
            return render_template('add_friend.html', errors=errors)
            
        except Exception as e:
            db.session.rollback()
            flash(f'An error occurred: {str(e)}', 'danger')
            return render_template('add_friend.html', errors=errors)

    return render_template('add_friend.html', errors=errors)


if __name__ == '__main__':
    app.run(debug=True)


