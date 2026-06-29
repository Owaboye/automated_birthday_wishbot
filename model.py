from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone, date
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash 
from utils import get_serializer
from itsdangerous import BadTimeSignature, SignatureExpired

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(150),  nullable=False)
    last_name = db.Column(db.String(150), nullable=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    role = db.Column(db.String(20), default='guest')

    friends = db.relationship('FriendList', backref='user')

    @staticmethod
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    # Verify the token and return the matching user
    @staticmethod
    def verify_reset_token(token, expires_sec=1800): # 30 minutes expiration
        s = get_serializer()
        try:
            email = s.loads(token, salt='password-reset-salt', max_age=expires_sec)
        except (SignatureExpired, BadTimeSignature):
            return None
        return User.query.filter_by(email=email).first()


class FriendList(db.Model):
    __tablename__ = 'friendlist'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    dob = db.Column(db.Date, nullable=False)
    profile_pix = db.Column(db.String(255))
    job_title = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=db.func.now())
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

    @property
    def birthday_this_year(self):
        """Returns the birthday date for the current calendar year."""
        today = date.today()
        try:
            return date(today.year, self.dob.month, self.dob.day)
        except ValueError:
            # Handles leap year babies (Feb 29th) on non-leap years
            return date(today.year, 2, 28)

    @property
    def is_today(self):
        return date.today() == self.birthday_this_year

    @property
    def is_upcoming(self):
        return self.birthday_this_year > date.today()

    @property
    def days_until(self):
        today = date.today()
        if self.birthday_this_year >= today:
            return (self.birthday_this_year - today).days
        else:
            # If the birthday passed this year, calculate days until next year's birthday
            try:
                next_year_bday = date(today.year + 1, self.dob.month, self.dob.day)
            except ValueError:
                next_year_bday = date(today.year + 1, 2, 28)
            return (next_year_bday - today).days

    @property
    def days_ago(self):
        today = date.today()
        if today > self.birthday_this_year:
            return (today - self.birthday_this_year).days
        return 0

