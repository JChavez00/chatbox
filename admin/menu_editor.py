"""
Editor del menú del bot (data/menu.json) desde el panel de administrador.
Registra rutas adicionales sobre el mismo Blueprint 'admin_bp' definido
en admin/routes.py.
"""

import json
import re

from flask import render_template, request, redirect, url_for, flash

from admin.routes import admin_bp
from admin.auth import login_required
from config import Config
from core import bot_logic
TIPOS_VALIDOS = ("submenu", "pdf", "pdf_group", "texto")
CLAVE_REGEX = re.compile(r"^[a-z0-9_]+$")


def _cargar_menu() -> dict:
    with open(Config.MENU_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _guardar_menu(datos: dict):
    with open(Config.MENU_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


@admin_bp.route("/menu")
@login_required
def menu_lista():
    menu_data = _cargar_menu()
    return render_template("menu_lista.html", menu_data=menu_data)

@admin_bp.route("/menu/recargar", methods=["POST"])
@login_required
def menu_recargar():
    bot_logic.cargar_menu()
    flash("Menú recargado en el bot (sin reiniciar).", "ok")
    return redirect(url_for("admin.menu_lista"))


@admin_bp.route("/menu/nuevo", methods=["POST"])
@login_required
def menu_crear_estado():
    menu_data = _cargar_menu()
    clave = request.form.get("clave", "").strip().lower()
    texto = request.form.get("texto", "").strip()

    if not CLAVE_REGEX.match(clave):
        flash("El nombre del estado solo puede tener minúsculas, números y guion bajo.", "error")
        return redirect(url_for("admin.menu_lista"))

    if clave in menu_data:
        flash(f"Ya existe un estado llamado '{clave}'.", "error")
        return redirect(url_for("admin.menu_lista"))

    menu_data[clave] = {"text": texto or "Texto pendiente...", "options": {}}
    _guardar_menu(menu_data)
    bot_logic.cargar_menu()
    flash(f"Estado '{clave}' creado.", "ok")
    return redirect(url_for("admin.menu_editar", estado=clave))


@admin_bp.route("/menu/<estado>/eliminar", methods=["POST"])
@login_required
def menu_eliminar_estado(estado):
    menu_data = _cargar_menu()

    if estado == "main":
        flash("No se puede eliminar el estado 'main', es el menú principal del bot.", "error")
        return redirect(url_for("admin.menu_lista"))

    if estado in menu_data:
        del menu_data[estado]
        _guardar_menu(menu_data)
        bot_logic.cargar_menu()
        flash(f"Estado '{estado}' eliminado.", "ok")

    return redirect(url_for("admin.menu_lista"))


@admin_bp.route("/menu/<estado>")
@login_required
def menu_editar(estado):
    menu_data = _cargar_menu()
    nodo = menu_data.get(estado)
    if nodo is None:
        flash(f"El estado '{estado}' no existe.", "error")
        return redirect(url_for("admin.menu_lista"))

    otros_estados = [k for k in menu_data.keys() if k != estado]
    return render_template(
        "menu_editar.html",
        estado=estado,
        nodo=nodo,
        otros_estados=otros_estados,
        tipos_validos=TIPOS_VALIDOS,
    )


@admin_bp.route("/menu/<estado>/texto", methods=["POST"])
@login_required
def menu_guardar_texto(estado):
    menu_data = _cargar_menu()
    if estado not in menu_data:
        flash(f"El estado '{estado}' no existe.", "error")
        return redirect(url_for("admin.menu_lista"))

    menu_data[estado]["text"] = request.form.get("texto", "")
    _guardar_menu(menu_data)
    bot_logic.cargar_menu()
    flash("Texto del menú actualizado.", "ok")
    return redirect(url_for("admin.menu_editar", estado=estado))


def _opcion_desde_formulario(form) -> dict:
    """Construye el dict de la opción según el tipo elegido en el formulario."""
    tipo = form.get("tipo")

    if tipo == "submenu":
        return {"type": "submenu", "next": form.get("next", "")}

    if tipo == "pdf":
        opcion = {
            "type": "pdf",
            "file": form.get("file", "").strip(),
            "explicacion": form.get("explicacion", ""),
        }
        if form.get("caption"):
            opcion["caption"] = form.get("caption").strip()
        return opcion

    if tipo == "pdf_group":
        archivos = [a.strip() for a in form.get("files", "").split(",") if a.strip()]
        opcion = {
            "type": "pdf_group",
            "files": archivos,
            "explicacion": form.get("explicacion", ""),
        }
        if form.get("caption"):
            opcion["caption"] = form.get("caption").strip()
        return opcion

    return {"type": "texto", "explicacion": form.get("explicacion", "")}


@admin_bp.route("/menu/<estado>/opcion/nueva", methods=["POST"])
@login_required
def menu_agregar_opcion(estado):
    menu_data = _cargar_menu()
    if estado not in menu_data:
        flash(f"El estado '{estado}' no existe.", "error")
        return redirect(url_for("admin.menu_lista"))

    clave = request.form.get("clave", "").strip().lower()
    if not clave or " " in clave:
        flash("La clave de la opción no puede estar vacía ni tener espacios (ej: '1', 'a', '0').", "error")
        return redirect(url_for("admin.menu_editar", estado=estado))

    menu_data[estado].setdefault("options", {})
    if clave in menu_data[estado]["options"]:
        flash(f"Ya existe una opción con la clave '{clave}' en este estado.", "error")
        return redirect(url_for("admin.menu_editar", estado=estado))

    menu_data[estado]["options"][clave] = _opcion_desde_formulario(request.form)
    _guardar_menu(menu_data)
    bot_logic.cargar_menu()
    flash(f"Opción '{clave}' agregada.", "ok")
    return redirect(url_for("admin.menu_editar", estado=estado))


@admin_bp.route("/menu/<estado>/opcion/<clave>", methods=["POST"])
@login_required
def menu_guardar_opcion(estado, clave):
    menu_data = _cargar_menu()
    if estado not in menu_data or clave not in menu_data[estado].get("options", {}):
        flash("La opción indicada no existe.", "error")
        return redirect(url_for("admin.menu_lista"))

    menu_data[estado]["options"][clave] = _opcion_desde_formulario(request.form)
    _guardar_menu(menu_data)
    bot_logic.cargar_menu()
    flash(f"Opción '{clave}' actualizada.", "ok")
    return redirect(url_for("admin.menu_editar", estado=estado))


@admin_bp.route("/menu/<estado>/opcion/<clave>/eliminar", methods=["POST"])
@login_required
def menu_eliminar_opcion(estado, clave):
    menu_data = _cargar_menu()
    if estado in menu_data and clave in menu_data[estado].get("options", {}):
        del menu_data[estado]["options"][clave]
        _guardar_menu(menu_data)
        bot_logic.cargar_menu()
        flash(f"Opción '{clave}' eliminada.", "ok")

    return redirect(url_for("admin.menu_editar", estado=estado))