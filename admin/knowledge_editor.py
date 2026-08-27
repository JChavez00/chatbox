"""
Editor de la base de conocimiento (data/knowledge.txt) desde el panel
de administrador. Registra rutas adicionales sobre el mismo Blueprint
'admin_bp' definido en admin/routes.py.

Formato del archivo (debe respetarse al reescribirlo, ya que
core/search_engine.py lo interpreta así):

==================================================
TITULO DEL BLOQUE
Texto de la respuesta, puede tener varias líneas.
[PDF: archivo1.pdf, archivo2.pdf]
"""

import os
import re

from flask import render_template, request, redirect, url_for, flash

from admin.routes import admin_bp
from admin.auth import login_required
from config import Config
from core import search_engine

_SEPARADOR = re.compile(r"=+")
_PDF_REGEX = re.compile(r"\[PDF:\s*(.+?)\]")


def _cargar_bloques() -> list:
    """
    Lee knowledge.txt y lo convierte en una lista de dicts editable:
    [{"titulo": ..., "cuerpo": ..., "pdfs": [...]}, ...]
    El índice de la lista se usa como id temporal para editar/eliminar.
    """
    if not Config.KNOWLEDGE_TXT_PATH or not os.path.exists(Config.KNOWLEDGE_TXT_PATH):
        return []

    with open(Config.KNOWLEDGE_TXT_PATH, "r", encoding="utf-8") as f:
        contenido = f.read()

    bloques = []
    for seccion in _SEPARADOR.split(contenido):
        texto = seccion.strip()
        if len(texto) < 10:
            continue

        pdfs = []
        for match in _PDF_REGEX.finditer(texto):
            pdfs.extend(p.strip() for p in match.group(1).split(","))

        texto_sin_pdf = _PDF_REGEX.sub("", texto).strip()
        lineas = texto_sin_pdf.split("\n")
        titulo = lineas[0].strip()
        cuerpo = "\n".join(lineas[1:]).strip()

        bloques.append({"titulo": titulo, "cuerpo": cuerpo, "pdfs": pdfs})

    return bloques


def _guardar_bloques(bloques: list):
    """Reescribe knowledge.txt completo a partir de la lista de bloques."""
    partes = []
    for bloque in bloques:
        seccion = "==================================================\n"
        seccion += bloque["titulo"].strip() + "\n"
        seccion += bloque["cuerpo"].strip() + "\n"
        if bloque["pdfs"]:
            seccion += "[PDF: " + ", ".join(bloque["pdfs"]) + "]\n"
        partes.append(seccion)

    with open(Config.KNOWLEDGE_TXT_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(partes))


@admin_bp.route("/knowledge")
@login_required
def knowledge_lista():
    bloques = _cargar_bloques()
    return render_template("knowledge_lista.html", bloques=list(enumerate(bloques)))


@admin_bp.route("/knowledge/recargar", methods=["POST"])
@login_required
def knowledge_recargar():
    search_engine.cargar_base_conocimiento()
    flash("Base de conocimiento recargada en el bot (sin reiniciar).", "ok")
    return redirect(url_for("admin.knowledge_lista"))


@admin_bp.route("/knowledge/nuevo", methods=["POST"])
@login_required
def knowledge_crear():
    bloques = _cargar_bloques()

    titulo = request.form.get("titulo", "").strip()
    cuerpo = request.form.get("cuerpo", "").strip()
    pdfs = [p.strip() for p in request.form.get("pdfs", "").split(",") if p.strip()]

    if not titulo or not cuerpo:
        flash("El título y el texto de respuesta son obligatorios.", "error")
        return redirect(url_for("admin.knowledge_lista"))

    bloques.append({"titulo": titulo, "cuerpo": cuerpo, "pdfs": pdfs})
    _guardar_bloques(bloques)
    search_engine.cargar_base_conocimiento()
    flash("Bloque agregado a la base de conocimiento.", "ok")
    return redirect(url_for("admin.knowledge_lista"))


@admin_bp.route("/knowledge/<int:indice>")
@login_required
def knowledge_editar(indice):
    bloques = _cargar_bloques()
    if indice < 0 or indice >= len(bloques):
        flash("Ese bloque ya no existe.", "error")
        return redirect(url_for("admin.knowledge_lista"))

    return render_template("knowledge_editar.html", indice=indice, bloque=bloques[indice])


@admin_bp.route("/knowledge/<int:indice>", methods=["POST"])
@login_required
def knowledge_guardar(indice):
    bloques = _cargar_bloques()
    if indice < 0 or indice >= len(bloques):
        flash("Ese bloque ya no existe.", "error")
        return redirect(url_for("admin.knowledge_lista"))

    titulo = request.form.get("titulo", "").strip()
    cuerpo = request.form.get("cuerpo", "").strip()
    pdfs = [p.strip() for p in request.form.get("pdfs", "").split(",") if p.strip()]

    if not titulo or not cuerpo:
        flash("El título y el texto de respuesta son obligatorios.", "error")
        return redirect(url_for("admin.knowledge_editar", indice=indice))

    bloques[indice] = {"titulo": titulo, "cuerpo": cuerpo, "pdfs": pdfs}
    _guardar_bloques(bloques)
    search_engine.cargar_base_conocimiento()
    flash("Bloque actualizado.", "ok")
    return redirect(url_for("admin.knowledge_lista"))


@admin_bp.route("/knowledge/<int:indice>/eliminar", methods=["POST"])
@login_required
def knowledge_eliminar(indice):
    bloques = _cargar_bloques()
    if 0 <= indice < len(bloques):
        bloques.pop(indice)
        _guardar_bloques(bloques)
        search_engine.cargar_base_conocimiento()
        flash("Bloque eliminado.", "ok")

    return redirect(url_for("admin.knowledge_lista"))