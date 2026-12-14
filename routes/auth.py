import re

from flask import Blueprint, render_template, request, session, redirect, flash
from models.database import get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector

from password_rules import RULES as PASSWORD_RULES, password_problems
from security import rate_limit

auth = Blueprint("auth", __name__)


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")


@auth.route("/register", methods=["GET", "POST"])
@rate_limit("register", 5, 600, "/register")
def register():

    if request.method == "POST":

        fullname = request.form.get("fullname", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password")

        def again(message):
            # Keep the name and email filled in; never send the password back
            flash(message, "danger")
            return render_template("register.html", fullname=fullname[:100], email=email[:100],
                                   password_rules=PASSWORD_RULES), 400

        # Validate input

        if not 2 <= len(fullname) <= 100:
            return again("Please enter your full name.")

        if not EMAIL_PATTERN.match(email) or len(email) > 100:
            return again("Please enter a valid email address.")

        problems = password_problems(password, email=email, name=fullname)
        if problems:
            return again("Choose a stronger password: " + " ".join(problems))

        if confirm is not None and confirm != password:
            return again("The two passwords do not match.")

        # Hash the password before storing it
        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        query = """
        INSERT INTO users(full_name, email, password)
        VALUES(%s, %s, %s)
        """

        values = (fullname, email, hashed_password)

        try:

            cursor.execute(query, values)

            connection.commit()

        except mysql.connector.IntegrityError:

            flash("An account with this email already exists.", "danger")
            return redirect("/register")

        finally:

            cursor.close()
            connection.close()

        flash("Registration Successful! Please Login.", "success")
        return redirect("/login")

    return render_template("register.html", fullname="", email="", password_rules=PASSWORD_RULES)


@auth.route("/login", methods=["GET", "POST"])
@rate_limit("login", 10, 300, "/login")
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
        SELECT * FROM users
        WHERE email = %s
        """

        values = (email,)

        cursor.execute(query, values)

        user = cursor.fetchone()

        cursor.close()
        connection.close()

        # Check if user exists and password matches
        if user and check_password_hash(user["password"], password):

            # New session on login (prevents session fixation)
            session.clear()
            session.permanent = True

            session["user_id"] = user["user_id"]
            session["fullname"] = user["full_name"]

            flash("Login Successful!", "success")
            return redirect("/dashboard")

        else:
            flash("Invalid Email or Password!", "danger")
            return redirect("/login")

    return render_template("login.html")


@auth.route("/logout")
def logout():

    session.clear()

    flash("Logged out successfully.", "success")
    return redirect("/login")
