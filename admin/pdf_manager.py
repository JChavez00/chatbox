"""
Gestor de archivos PDF (carpeta PDFs/) desde el panel de administrador.
Permite subir PDFs nuevos, reemplazar uno existente (subiendo otro con el
mismo nombre) y eliminarlos. Registra rutas adicionales sobre el mismo
Blueprint 'admin_bp' definido en admin/routes.py.
"""

import os

from flask import render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename

from admin.routes import admin_bp
from admin.auth import login_required
from config import Config


def _listar_pdfs() -> list:
    """Devuelve [{"nombre": ..., "tamano_kb": ...}, ...] ordenado alfabéticamente."""
    os.makedirs(Config.PDFS_DIR, exist_ok=True)

    archivos = []
    for nombre in os.listdir(Config.PDFS_DIR):
        ruta = os.path.join(Config.PDFS_DIR, nombre)
        if os.path.isfile(ruta) and nombre.lower().endswith(".pdf"):
            tamano_kb = round(os.path.getsize(ruta) / 1024, 1)
            archivos.append({"nombre": nombre, "tamano_kb": tamano_kb})

    return sorted(archivos, key=lambda a: a["nombre"].lower())


@admin_bp.route("/pdfs")
@login_required
def pdfs_lista():
    archivos = _listar_pdfs()
    return render_template("pdfs_lista.html", archivos=archivos)


@admin_bp.route("/pdfs/subir", methods=["POST"])
@login_required
def pdfs_subir():
    archivo = request.files.get("archivo")

    if not archivo or archivo.filename == "":
        flash("No seleccionaste ningún archivo.", "error")
        return redirect(url_for("admin.pdfs_lista"))

    nombre_seguro = secure_filename(archivo.filename)

    if not nombre_seguro.lower().endswith(".pdf"):
        flash("Solo se permiten archivos con extensión .pdf", "error")
        return redirect(url_for("admin.pdfs_lista"))

    os.makedirs(Config.PDFS_DIR, exist_ok=True)
    ruta_destino = os.path.join(Config.PDFS_DIR, nombre_seguro)
    ya_existia = os.path.exists(ruta_destino)

    archivo.save(ruta_destino)

    if ya_existia:
        flash(f"'{nombre_seguro}' fue reemplazado por la nueva versión.", "ok")
    else:
        flash(f"'{nombre_seguro}' subido correctamente.", "ok")

    return redirect(url_for("admin.pdfs_lista"))


@admin_bp.route("/pdfs/eliminar/<nombre>", methods=["POST"])
@login_required
def pdfs_eliminar(nombre):
    nombre_seguro = secure_filename(nombre)
    ruta = os.path.join(Config.PDFS_DIR, nombre_seguro)

    if os.path.isfile(ruta):
        os.remove(ruta)
        flash(f"'{nombre_seguro}' eliminado.", "ok")
    else:
        flash("Ese archivo ya no existe.", "error")

    return redirect(url_for("admin.pdfs_lista"))