from flask import Flask, render_template, request, redirect, session, flash, url_for
from functools import wraps
from flask_sqlalchemy import SQLAlchemy
from datetime import date, datetime
from werkzeug.utils import secure_filename
import os
from flask_migrate import Migrate

app = Flask(__name__)

# ---------------- Config ----------------
UPLOAD_FOLDER = "static/uploads"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///events.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'vasu123'

db = SQLAlchemy(app)
migrate = Migrate(app, db)


# ---------------- Models ----------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(50), nullable=False)
    role = db.Column(db.String(10), default="user")  # "admin" or "user"
    events = db.relationship('Event', backref='owner', lazy=True)

class Category(db.Model):
    id = db.Column(db.Integer,primary_key=True)
    name = db.Column(db.String(50),unique=True,nullable=False)
    events = db.relationship('Event',backref='category',lazy=True)
class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text)
    date = db.Column(db.Date, default=date.today)
    time = db.Column(db.Time)
    image = db.Column(db.String(100))
    trending = db.Column(db.Boolean,default=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', name='fk_event_id'), nullable=False)
    category_id = db.Column(db.Integer,db.ForeignKey('category.id', name='fk_category_id'),nullable=True)


class Registration(db.Model):
    id = db.Column(db.Integer,primary_key=True)
    user_id = db.Column(db.Integer,db.ForeignKey('user.id'),nullable=False)
    event_id = db.Column(db.Integer,db.ForeignKey('event.id'),nullable=False)
    time = db.Column(db.DateTime,default=db.func.current_timestamp())

class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    
    # Link to user who booked
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user = db.relationship('User', backref='tickets')
    
    # Link to the event
    event_id = db.Column(db.Integer, db.ForeignKey('event.id'), nullable=False)
    event = db.relationship('Event', backref='tickets')
    
    # Ticket details
    ticket_type = db.Column(db.String(50), nullable=False, default='General')  # e.g., VIP, Regular
    price = db.Column(db.Float, nullable=False, default=0.0)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(20), nullable=False, default='Booked')  # e.g., Booked, Cancelled
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<Ticket {self.id} | Event: {self.event.title} | User: {self.user.name}>"



with app.app_context():
    db.create_all()


# ---------------- Decorators ----------------
def is_logged_in(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if 'logged_in' in session:
            return f(*args, **kwargs)
        else:
            flash('Unauthorized user.. Please login', 'danger')
            return redirect(url_for('login'))
    return wrap


def admin_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if 'logged_in' in session:
            user = User.query.filter_by(name=session.get('username')).first()
            if user and user.role == "admin":
                return f(*args, **kwargs)
        flash("You don't have permission to access this page!", "danger")
        return redirect(url_for('home_page'))
    return wrap


# ---------------- Routes ----------------
@app.route('/')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == "GET" and 'already_warned' not in session:
        flash('Login to participate and enjoy our event', 'warning')
        session['already_warned'] = True

    if request.method == "POST":
        email = request.form['email']
        password = request.form['password']

        user = User.query.filter_by(email=email, password=password).first()
        if user:
            session['logged_in'] = True
            session['username'] = user.name
            session['user_id'] = user.id   
            session['role'] = user.role
            flash(f'Login Successful! Welcome, {session.get("username")}!', 'success')
            return redirect(url_for('home_page'))
        else:
            flash('Invalid login, try again', 'danger')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == "POST":
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']

        old_user = User.query.filter_by(email=email).first()
        if old_user:
            flash('This email was already taken! Just login.', 'danger')
            return redirect(url_for('register'))

        # default all are users; manually make one admin if needed
        new_user = User(name=name, email=email, password=password, role="user")
        db.session.add(new_user)
        db.session.commit()

        flash('Register successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/logout')
@is_logged_in
def logout():
    session.clear()
    flash('Logout successful. Please login again.', 'success')
    return redirect(url_for('login'))


@app.route('/home_page')
@is_logged_in
def home_page():
    events = Event.query.filter_by(trending=False).all()
    return render_template('home_page.html',username=session.get('username'), role=session.get('role'),events=events)


@app.route('/create', methods=['GET', 'POST'])
@is_logged_in
@admin_required

def create():
    if session.get('role') != 'admin':
        flash('Unauthorized', 'danger')
        return redirect(url_for('home_page'))

    categories = Category.query.all()  # fetch all categories

    if request.method == "POST":
        title = request.form['title']
        location = request.form['location']
        description = request.form['description']
        date_obj = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        trending = True if request.form.get('trending') == 'on' else False
        time_obj = datetime.strptime(request.form['time'], '%H:%M').time()
        category_id = request.form.get('category_id')  # fixed

        image_file = request.files['image']
        image_path = None
        if image_file and image_file.filename != '':
            filename = secure_filename(image_file.filename)
            image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            image_path = f'uploads/{filename}'

        user = User.query.filter_by(name=session.get('username')).first()
        new_event = Event(
            title=title,
            location=location,
            description=description,
            date=date_obj,
            trending=trending,
            category_id=category_id,
            time=time_obj,
            image=image_path,
            user_id=user.id
        )

        db.session.add(new_event)
        db.session.commit()
        flash("Event created successfully!", "success")
        return redirect(url_for('home_page'))

    return render_template('create.html', categories=categories)  # pass categories


@app.route('/update/<int:id>/', methods=['GET', 'POST'])
@is_logged_in
@admin_required
def update(id):  
    event = Event.query.get_or_404(id)
    if request.method == "POST":
        event.title = request.form['title']
        event.location = request.form['location']
        event.description = request.form['description']
        event.trending = True if request.form.get('trending') == 'on' else False
        event.date = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        event.time = datetime.strptime(request.form['time'], '%H:%M').time()

        image_file = request.files.get('image')
        if image_file and image_file.filename != '':
            filename = secure_filename(image_file.filename)
            image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            event.image = f'uploads/{filename}'

        db.session.commit()
        flash("Event updated successfully!", "success")
        return redirect(url_for('home_page'))

    return render_template('update.html', event=event)

@app.route('/event_detail/<int:id>/', methods=['GET', 'POST'])
@is_logged_in
def event_detail(id):
    event = Event.query.get_or_404(id)
    user_id = session.get('user_id')

    is_registered = False
    if user_id:
        reg = Registration.query.filter_by(user_id=user_id, event_id=id).first()
        if reg:
            is_registered = True

    return render_template('event_detail.html', event=event, is_registered=is_registered)
@app.route('/cancel_registration/<int:event_id>/', methods=['GET','POST'])
@is_logged_in
def cancel_registration(event_id):
    user_id = session.get('user_id')
    role = session.get('role')  # Make sure you store role in session

    # Prevent admin from cancelling registration
    if role == 'admin':
        flash("Admins cannot book or cancel tickets.", "danger")
        return redirect(url_for('event_detail', id=event_id))

    # Check if registration exists
    reg = Registration.query.filter_by(user_id=user_id, event_id=event_id).first()
    if reg:
        db.session.delete(reg)
        db.session.commit()
        flash("Your registration has been cancelled.", "info")
    else:
        flash("You are not registered for this event.", "warning")

    return redirect(url_for('event_detail', id=event_id))
 
@app.route('/my_registrations/', methods=['GET', 'POST'])
@is_logged_in
def my_registrations():
    user_id = session.get('user_id')
    registrations = Registration.query.filter_by(user_id=user_id).all()

    # Fetch event details for each registration
    events = [Event.query.get(r.event_id) for r in registrations]

    return render_template('my_registrations.html', events=events)

@app.route('/trending', methods=['GET', 'POST'])
@is_logged_in
def trending():
    events = Event.query.filter_by(trending=True).all()
    role = session.get('role')
    return render_template('trending.html',events=events,role=role)

@app.route('/delete/<int:id>/', methods=['GET', 'POST'])
@is_logged_in
@admin_required
def delete(id):
    event = Event.query.get_or_404(id)
    
    # Delete related tickets first
    Ticket.query.filter_by(event_id=event.id).delete()
    
    db.session.delete(event)
    db.session.commit()
    
    flash(f"Event '{event.title}' deleted successfully!", "success")
    return redirect(url_for('home_page'))

# ......rehgister in events
@app.route('/registration/<int:event_id>/', methods=['GET', 'POST'])
@is_logged_in
def registration(event_id):
    user_id = session.get('user_id')   # current logged-in user ID
    role = session.get('role')         # get role from session

    if not user_id:
        flash("You must be logged in to register.", "danger")
        return redirect(url_for('login'))

    # 🔹 Prevent admin from registering
    if role == "admin":
        flash("Admins cannot register for events.", "danger")
        return redirect(url_for('event_detail', id=event_id))

    # Check if already registered
    exist = Registration.query.filter_by(user_id=user_id, event_id=event_id).first()
    if exist:
        flash('Already registered', 'warning')
        return redirect(url_for('event_detail', id=event_id))

    # Register user
    reg = Registration(user_id=user_id, event_id=event_id)
    db.session.add(reg)
    db.session.commit()
    flash("Registration successful!", "success")
    return redirect(url_for('event_detail', id=event_id))

@app.route('/admin/registrations', methods=['GET', 'POST'])
@is_logged_in
def admin_registrations():
    if session.get("role") != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home_page'))

    registrations = db.session.query(Registration, User, Event).join(User, Registration.user_id == User.id).join(Event, Registration.event_id == Event.id).all()

    return render_template("admin_registrations.html", registrations=registrations)

@app.route('/create_category', methods=['GET', 'POST'])
@is_logged_in
def create_category():
    if session.get('role') != "admin":
        flash('Unauthorized', 'danger')
        return redirect(url_for('home_page'))

    if request.method == "POST":
        name = request.form['name'].strip()
        if not name:
            flash("Category name cannot be empty", "warning")
        elif Category.query.filter_by(name=name).first():
            flash("Category already exists", "warning")
        else:
            cate = Category(name=name)
            db.session.add(cate)
            db.session.commit()
            flash('Category created!', 'success')
        return redirect(url_for('create_category'))

    categories = Category.query.all()
    return render_template('create_category.html', categories=categories)

@app.route('/edit_category/<int:category_id>/', methods=['GET', 'POST'])
@is_logged_in
def edit_category(category_id):
    if session.get('role') != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for('home_page'))

    category = Category.query.get_or_404(category_id)

    if request.method == "POST":
        new_name = request.form['name'].strip()
        if not new_name:
            flash("Category name cannot be empty", "warning")
        elif Category.query.filter_by(name=new_name).first():
            flash("Category name already exists", "warning")
        else:
            category.name = new_name
            db.session.commit()
            flash("Category updated!", "success")
            return redirect(url_for('create_category'))

    return render_template('edit_category.html', category=category)

@app.route('/delete_category/<int:category_id>/', methods=['GET','POST'])
@is_logged_in
def delete_category(category_id):
    if session.get('role') != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for('home_page'))

    category = Category.query.get_or_404(category_id)

    # Optional: check if any events are linked to this category
    if category.events:
        flash("Cannot delete category with events assigned!", "warning")
        return redirect(url_for('create_category'))

    db.session.delete(category)
    db.session.commit()
    flash("Category deleted!", "success")
    return redirect(url_for('create_category'))

# Book a ticket (can be integrated with registration)
@app.route('/book_ticket/<int:event_id>/', methods=['GET', 'POST'])
@is_logged_in
def book_ticket(event_id):
    user_id = session.get('user_id')
    role = session.get('role')

    if role == 'admin':
        flash("Admins cannot book tickets.", "danger")
        return redirect(url_for('event_detail', id=event_id))

    event = Event.query.get_or_404(event_id)

    if request.method == 'POST':
        ticket_type = request.form['ticket_type']
        quantity = int(request.form['quantity'])
        price = float(request.form['price'])

        ticket = Ticket(
            user_id=user_id,
            event_id=event_id,
            ticket_type=ticket_type,
            quantity=quantity,
            price=price
        )

        db.session.add(ticket)
        db.session.commit()
        flash("Ticket booked successfully!", "success")
        return redirect(url_for('my_tickets'))

    return render_template('book_ticket.html', event=event)


# User: View their tickets
@app.route('/my_tickets/')
@is_logged_in
def my_tickets():
    role = session.get('role')
    if role == 'admin':
        flash("Admins do not have tickets.", "info")
        return redirect(url_for('home_page'))

    user_id = session.get('user_id')
    tickets = Ticket.query.filter_by(user_id=user_id).all()
    return render_template('my_tickets.html', tickets=tickets)


@app.route('/all_tickets/', methods=['GET', 'POST'])
@is_logged_in
def all_tickets():
    if session.get('role') != 'admin':
        flash("Unauthorized access", "danger")
        return redirect(url_for('home_page'))

    events = Event.query.all()
    selected_event_id = request.form.get('event_id')

    query = db.session.query(Ticket, User, Event)\
        .join(User, Ticket.user_id == User.id)\
        .join(Event, Ticket.event_id == Event.id)

    if selected_event_id:
        query = query.filter(Ticket.event_id == int(selected_event_id))

    tickets = query.all()
    return render_template('all_tickets.html', tickets=tickets, events=events, selected_event_id=selected_event_id)



@app.route('/cancel_ticket/<int:ticket_id>/', methods=['POST'])
@is_logged_in
def cancel_ticket(ticket_id):
    user_id = session.get('user_id')
    role = session.get('role')

    if role == 'admin':
        flash("Admins cannot cancel tickets.", "danger")
        return redirect(url_for('home_page'))

    ticket = Ticket.query.get_or_404(ticket_id)

    if ticket.user_id != user_id:
        flash("Unauthorized action!", "danger")
        return redirect(url_for('my_tickets'))

    ticket.status = "Cancelled"
    db.session.commit()
    flash("Ticket cancelled successfully!", "success")
    return redirect(url_for('my_tickets'))

# ---------------- Main ----------------
if __name__ == "__main__":
    app.run(debug=True)
