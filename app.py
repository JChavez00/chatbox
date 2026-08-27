"""
Punto de entrada de la aplicación.
Arranca Flask, expone el Webhook de verificación (GET) y de recepción
de mensajes (POST) de la API oficial de WhatsApp Cloud (Meta).

Traducción/adaptación de bot.py (versión inicial) integrando ahora
la arquitectura modular completa: database, core y api.
"""

import logging
from flask import Flask, request, jsonify

from config import Config
from database import session
from core import search_engine, bot_logic
from admin.routes import admin_bp
from admin import menu_editor  # noqa: F401 - registra las rutas de edición de menú
from admin import knowledge_editor
from admin import pdf_manager 

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = Config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB máximo por archivo subido


def inicializar_aplicacion():
    """Se ejecuta una sola vez al arrancar: valida config, DB y base de conocimiento."""
    Config.validar()
    session.inicializar_base_datos()
    search_engine.cargar_base_conocimiento()
    logger.info("Aplicación inicializada correctamente.")


@app.route("/webhook", methods=["GET"])
def verificar_webhook():
    """
    Verificación inicial que hace Meta al configurar el webhook.
    Debe responder con el 'hub.challenge' si el token coincide.
    """
    modo = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if modo == "subscribe" and token == Config.TOKEN_VERIFICACION:
        logger.info("Webhook verificado correctamente por Meta.")
        return challenge, 200

    logger.warning("Intento de verificación de webhook fallido (token inválido).")
    return jsonify({"status": "error", "message": "Token de verificación inválido"}), 403


@app.route("/webhook", methods=["POST"])
def recibir_mensajes():
    """
    Recibe los eventos entrantes de WhatsApp (mensajes de texto, botones o listas).
    Extrae el mensaje y lo delega a core.bot_logic.procesar_mensaje.
    """
    datos = request.get_json(silent=True) or {}

    try:
        valor = datos["entry"][0]["changes"][0]["value"]

        if "messages" not in valor:
            # Puede ser un evento de "status" (entregado/leído), lo ignoramos.
            return jsonify({"status": "ok"}), 200

        mensaje_obj = valor["messages"][0]
        message_id = mensaje_obj.get("id")
        numero_usuario = mensaje_obj["from"]

        # Nombre del contacto, si Meta lo envía en 'contacts'
        nombre_usuario = "Estudiante"
        contactos = valor.get("contacts", [])
        if contactos:
            nombre_usuario = contactos[0].get("profile", {}).get("name", "Estudiante")

        # Detectar texto, botones o selección de lista (igual que en bot.py original)
        mensaje_usuario = ""
        tipo_mensaje = mensaje_obj.get("type")

        if tipo_mensaje == "text":
            mensaje_usuario = mensaje_obj["text"]["body"]
        elif tipo_mensaje == "interactive":
            tipo_interactivo = mensaje_obj["interactive"]["type"]
            if tipo_interactivo == "button_reply":
                mensaje_usuario = mensaje_obj["interactive"]["button_reply"]["title"]
            elif tipo_interactivo == "list_reply":
                mensaje_usuario = mensaje_obj["interactive"]["list_reply"]["title"]

        bot_logic.procesar_mensaje(
            numero=numero_usuario,
            nombre=nombre_usuario,
            texto_usuario=mensaje_usuario,
            message_id=message_id,
        )

    except (KeyError, IndexError) as e:
        # Payload con una forma inesperada (eventos que no son de mensajes, etc.)
        logger.debug("Payload de webhook ignorado (estructura inesperada): %s", e)
    except Exception as e:
        logger.exception("Error inesperado procesando el webhook: %s", e)

    # Meta espera un 200 rápido; si no, reintenta el envío del webhook.
    return jsonify({"status": "ok"}), 200


@app.route("/health", methods=["GET"])
def health_check():
    """Endpoint simple para monitoreo (uptime checks, balanceadores, etc.)."""
    return jsonify({"status": "ok"}), 200


inicializar_aplicacion()
app.register_blueprint(admin_bp)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
