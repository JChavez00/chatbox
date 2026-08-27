"""
Autenticación simple del panel de administrador.
Usa la sesión de Flask (cookie firmada con SECRET_KEY) para recordar
que un administrador inició sesión, sin necesidad de una base de datos
de usuarios ni librerías externas.
"""

from functools import wraps
from flask import session, redirect, url_for, request

from config import Config


def credenciales_validas(usuario: str, password: str) -> bool:
    """Compara contra el usuario/contraseña definidos en .env."""
    if not Config.ADMIN_PASSWORD:
        return False
    return usuario == Config.ADMIN_USERNAME and password == Config.ADMIN_PASSWORD


def login_required(vista):
    """Decorador para proteger cualquier ruta del panel de administrador."""
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if not session.get("admin_autenticado"):
            return redirect(url_for("admin.login", next=request.path))
        return vista(*args, **kwargs)
    return envoltura