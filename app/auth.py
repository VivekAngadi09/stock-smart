from functools import wraps
from flask import (Blueprint, render_template, request,
                   redirect, url_for, flash, abort)
from flask_login import (login_user, logout_user,
                         login_required, current_user)
from .extensions import db
from .models import User

auth = Blueprint("auth", __name__)


def owner_required(f):
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "owner":
            abort(403)
        return f(*args, **kwargs)
    return wrapper


@auth.route("/setup", methods=["GET", "POST"])
def setup():
    # Only works once: when no users exist yet
    if User.query.count() > 0:
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        user = User(username=request.form["username"].strip(), role="owner")
        user.set_password(request.form["password"])
        db.session.add(user)
        db.session.commit()
        flash("Owner account created. Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("setup.html")


@auth.route("/login", methods=["GET", "POST"])
def login():
    if User.query.count() == 0:
        return redirect(url_for("auth.setup"))
    if request.method == "POST":
        user = User.query.filter_by(
            username=request.form["username"].strip()).first()
        if user and user.check_password(request.form["password"]):
            login_user(user)
            return redirect(url_for("main.home"))
        flash("Wrong username or password.")
    return render_template("login.html")


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@auth.route("/users", methods=["GET", "POST"])
@owner_required
def users():
    if request.method == "POST":
        username = request.form["username"].strip()
        role = request.form["role"]
        if role not in ("owner", "staff"):
            role = "staff"
        if User.query.filter_by(username=username).first():
            flash("That username already exists.")
        else:
            user = User(username=username, role=role)
            user.set_password(request.form["password"])
            db.session.add(user)
            db.session.commit()
            flash(f"User '{username}' added.")
        return redirect(url_for("auth.users"))
    return render_template("users.html", users=User.query.all())