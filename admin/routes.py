"""
Rutas del panel de administrador.
Este módulo se registra en app.py como un Blueprint bajo el prefijo /admin.
"""

from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from admin.auth import credenciales_validas, login_required

admin_bp = Blueprint(
    "admin",
    __name__,
    url_prefix="/admin",
    template_folder="templates",
)


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form.get("usuario", "")
        password = request.form.get("password", "")

        if credenciales_validas(usuario, password):
            session["admin_autenticado"] = True
            session.permanent = True
            destino = request.args.get("next") or url_for("admin.dashboard")
            return redirect(destino)

        flash("Usuario o contraseña incorrectos.", "error")

    return render_template("login.html")


@admin_bp.route("/logout")
def logout():
    session.pop("admin_autenticado", None)
    return redirect(url_for("admin.login"))


@admin_bp.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html")