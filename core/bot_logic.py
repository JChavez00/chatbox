"""
Lógica de menús y flujo conversacional del bot.
Traducción de la lógica de negocio contenida en index.js (Baileys)
al modelo síncrono request/response de un Webhook de Meta.

Diferencias de arquitectura respecto al original:
- Baileys mantenía una conexión persistente (socket); aquí cada mensaje
  llega como un POST independiente al webhook, así que no hay "sock".
- El envío de mensajes se hace con la capa api/whatsapp.py (HTTP + requests).
- El estado de conversación persiste en SQLite (database/session.py),
  igual que en el original.
- Los contadores en memoria (anti-spam, errores consecutivos) siguen
  siendo diccionarios en memoria del proceso, tal como en index.js.
  NOTA: si se despliega con múltiples workers/procesos, estos diccionarios
  no se comparten entre procesos. Para producción con >1 worker, migrar
  estos contadores a Redis o a la misma tabla de SQLite.
"""

import os
import re
import json
import time
import logging

from config import Config
from api import whatsapp
from database import session
from core import search_engine

logger = logging.getLogger(__name__)

# --- Estado en memoria (equivalente a userLastMessageTime y userErrors en JS) ---
_ultimo_mensaje_usuario = {}
_errores_usuario = {}

# --- Menú cargado en memoria (recargable sin reiniciar el proceso) ---
MENU_DATA = {}


def cargar_menu():
    """(Re)carga data/menu.json en memoria. Se llama al arrancar y cada vez
    que el panel de administrador guarda un cambio, para no tener que
    reiniciar el bot."""
    global MENU_DATA
    with open(Config.MENU_JSON_PATH, "r", encoding="utf-8") as f:
        MENU_DATA = json.load(f)


cargar_menu()

SALUDOS = {
    "hola", "ola", "jola", "holas", "buen dia", "buenas", "menu", "ayuda",
    "ayudar", "informacion", "buenos dias", "buenas tardes", "buenas noches",
    "necesito ayuda", "ola bot", "hola bot",
}

TEMAS_BLOQUEADOS = ("matricula", "mensualidad", "cuota", "tesoreria", "pension")

MAPA_NUMEROS_TEXTO = {
    "uno": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5",
    "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "cero": "0",
}

_OPCION_REGEX = re.compile(r"\b([0-9a-d])\b", re.IGNORECASE)


# ----------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------

def _reemplazar_nombre(texto: str, nombre: str) -> str:
    return re.sub(r"\[nombre\]", nombre, texto, flags=re.IGNORECASE)


def extraer_opcion(msg: str) -> str:
    """Traduce texto tipo 'uno', 'dos'... o dígitos/letras sueltas a la opción del menú."""
    normalizado = search_engine.normalizar_texto(msg)
    if normalizado in MAPA_NUMEROS_TEXTO:
        return MAPA_NUMEROS_TEXTO[normalizado]
    match = _OPCION_REGEX.search(normalizado)
    return match.group(1).lower() if match else normalizado


def resolver_pdf(nombre_solicitado: str):
    """Busca en Config.PDFS_DIR un archivo cuyo nombre coincida (exacto o parcial)."""
    if not os.path.isdir(Config.PDFS_DIR):
        return None

    archivos = os.listdir(Config.PDFS_DIR)
    buscado = search_engine.normalizar_texto(nombre_solicitado)

    encontrado = next((a for a in archivos if search_engine.normalizar_texto(a) == buscado), None)
    if not encontrado:
        encontrado = next((a for a in archivos if buscado in search_engine.normalizar_texto(a)), None)
    if not encontrado:
        encontrado = next((a for a in archivos if search_engine.normalizar_texto(a) in buscado), None)

    if not encontrado:
        return None
    return os.path.join(Config.PDFS_DIR, encontrado)


def _anti_spam(numero: str) -> bool:
    """Devuelve True si el mensaje debe bloquearse por llegar demasiado rápido."""
    ahora = time.time()
    ultimo = _ultimo_mensaje_usuario.get(numero, 0)
    if ahora - ultimo < Config.ANTI_SPAM_SEGUNDOS:
        return True
    _ultimo_mensaje_usuario[numero] = ahora
    return False


def _enviar_pdfs(numero: str, archivos_solicitados: list):
    """Resuelve y envía uno o varios PDFs, subiéndolos a Meta primero."""
    for nombre_pdf in archivos_solicitados:
        ruta = resolver_pdf(nombre_pdf)
        if ruta:
            whatsapp.enviar_texto(numero, "⏳ _Generando documento, por favor espere..._")
            media_id = whatsapp.subir_media(ruta)
            if media_id:
                whatsapp.enviar_documento_por_media_id(numero, media_id, os.path.basename(ruta))
            else:
                whatsapp.enviar_texto(
                    numero,
                    "⚠️ Ocurrió un problema técnico al enviar el documento. "
                    "Por favor solicítelo a: bibliotecacentral@undac.edu.pe"
                )
        else:
            whatsapp.enviar_texto(
                numero,
                "⚠️ _El documento se está actualizando y no se encuentra disponible "
                "temporalmente. Por favor solicítelo a: bibliotecacentral@undac.edu.pe_"
            )
    whatsapp.enviar_texto(
        numero,
        "_Archivo enviado. Escribe *0* para volver atrás, o *hola* para el menú principal._"
    )


# ----------------------------------------------------------------------
# Función principal
# ----------------------------------------------------------------------

def procesar_mensaje(numero: str, nombre: str, texto_usuario: str, message_id: str = None):
    """
    Punto de entrada llamado desde el webhook por cada mensaje entrante.
    Reproduce el flujo de estados de index.js de forma síncrona.
    """
    if message_id:
        whatsapp.marcar_como_leido(message_id)

    # --- Anti-spam (equivalente al bloque 4 de index.js) ---
    if _anti_spam(numero):
        whatsapp.enviar_texto(numero, "⏳ Por favor, envía un mensaje a la vez para no saturar el sistema.")
        return

    msg = (texto_usuario or "").strip()
    nombre = nombre or "Estudiante"

    current_state = session.get_user_state(numero)
    if not current_state:
        current_state = "main"

    is_returning_main = False
    normalizado = search_engine.normalizar_texto(msg)

    # --- 1. Confirmación pendiente de descarga de PDF ---
    if normalizado == "pdf" and current_state.startswith("pending_pdf_"):
        _errores_usuario[numero] = 0
        # current_state = pending_pdf_<contexto>_<payload>
        parts = current_state.split("_")
        parent_context = parts[2]
        payload = "_".join(parts[3:])

        try:
            files_to_send = json.loads(payload)
            if not isinstance(files_to_send, list):
                files_to_send = [payload]
        except (json.JSONDecodeError, TypeError):
            files_to_send = [payload]

        _enviar_pdfs(numero, files_to_send)
        session.set_user_state(numero, nombre, f"txt_{parent_context}")
        return

    # --- 2. Confirmación de resultado de búsqueda difusa (SI/NO) ---
    if current_state.startswith("confirm_fuzzy_"):
        if normalizado in ("si", "sí"):
            block_id = current_state.replace("confirm_fuzzy_", "")
            fuzzy_result = search_engine.obtener_bloque_por_id(block_id)

            if fuzzy_result:
                _errores_usuario[numero] = 0
                texto_final = fuzzy_result["texto"]
                if fuzzy_result.get("pdfs"):
                    texto_final += (
                        "\n\n_Escribe *pdf* si deseas descargar el documento, "
                        "o escribe *hola* para volver al menú._"
                    )
                    pdfs = fuzzy_result["pdfs"]
                    file_payload = pdfs[0] if len(pdfs) == 1 else json.dumps(pdfs)
                    session.set_user_state(numero, nombre, f"pending_pdf_main_{file_payload}")
                else:
                    session.set_user_state(numero, nombre, "main")

                whatsapp.enviar_texto(numero, texto_final)
                return
        elif normalizado == "no":
            whatsapp.enviar_texto(numero, "Entendido. Volviendo al menú principal...")
            current_state = "main"
            is_returning_main = True
        elif normalizado not in SALUDOS:
            whatsapp.enviar_texto(numero, "Por favor responde *SI* o *NO*, o escribe *hola* para volver al menú.")
            return

    # --- 3. Saludos / regreso al menú principal ---
    if normalizado in SALUDOS:
        current_state = "main"
        is_returning_main = True

    node = MENU_DATA.get(current_state)

    # --- 4a. Regreso directo al nodo actual (saludo o "no" en confirmación) ---
    if is_returning_main:
        _errores_usuario[numero] = 0
        session.set_user_state(numero, nombre, current_state)
        whatsapp.enviar_texto(numero, _reemplazar_nombre(node["text"], nombre))
        return

    # --- 4b. Navegación normal por el menú ---
    opcion = extraer_opcion(msg)

    # Botón de retroceso inmediato para zonas finales (pending_pdf_ / txt_)
    if opcion == "0" and (current_state.startswith("pending_pdf_") or current_state.startswith("txt_")):
        _errores_usuario[numero] = 0
        if current_state.startswith("pending_pdf_"):
            context_str = current_state.split("_")[2]
        else:
            context_str = current_state.replace("txt_", "")

        if context_str in MENU_DATA:
            session.set_user_state(numero, nombre, context_str)
            next_node = MENU_DATA[context_str]
            whatsapp.enviar_texto(numero, _reemplazar_nombre(next_node["text"], nombre))
            return

    target_node = None
    target_option = None
    final_state_name = current_state

    # 1) Buscar en el nodo actual (prioridad local)
    if node and node.get("options", {}).get(opcion):
        target_node = node
        target_option = node["options"][opcion]
    else:
        # 2) Búsqueda de contexto (padre)
        context_str = "main"
        if "repositorio" in current_state or current_state in ("autorizaciones", "caratulas"):
            context_str = "repositorio"
        elif "biblioteca" in current_state:
            context_str = "biblioteca"

        context_node = MENU_DATA.get(context_str)
        if context_node and context_node.get("options", {}).get(opcion):
            target_node = context_node
            target_option = context_node["options"][opcion]
            final_state_name = context_str
        else:
            # 3) Búsqueda global (salto entre áreas), no permitida desde 'main'
            if current_state != "main":
                for area in ("repositorio", "biblioteca", "main"):
                    area_node = MENU_DATA.get(area)
                    if area_node and area_node.get("options", {}).get(opcion):
                        target_node = area_node
                        target_option = area_node["options"][opcion]
                        final_state_name = area
                        break

    if target_option:
        _errores_usuario[numero] = 0
        tipo = target_option.get("type")

        if tipo == "submenu":
            session.set_user_state(numero, nombre, target_option["next"])
            next_node = MENU_DATA[target_option["next"]]
            whatsapp.enviar_texto(numero, _reemplazar_nombre(next_node["text"], nombre))

        elif tipo in ("pdf", "pdf_group"):
            file_payload = target_option["file"] if tipo == "pdf" else json.dumps(target_option["files"])
            prefix = (
                "main" if final_state_name == "main" or final_state_name.startswith("txt_")
                else final_state_name.replace("txt_", "")
            )
            session.set_user_state(numero, nombre, f"pending_pdf_{prefix}_{file_payload}")
            respuesta = (target_option.get("explicacion", "") +
                         "\n\n_Escribe *pdf* para descargar, *0* para volver atrás, "
                         "o *hola* para el menú principal._")
            whatsapp.enviar_texto(numero, _reemplazar_nombre(respuesta, nombre))

        elif tipo == "texto":
            prefix = (
                "main" if final_state_name == "main" or final_state_name.startswith("txt_")
                else final_state_name.replace("txt_", "")
            )
            session.set_user_state(numero, nombre, f"txt_{prefix}")
            respuesta = (target_option.get("explicacion", "") +
                         "\n\n_Escribe *0* para volver atrás, o *hola* para el menú principal._")
            whatsapp.enviar_texto(numero, _reemplazar_nombre(respuesta, nombre))

    else:
        # --- Bloqueo de temas no relacionados a Biblioteca ---
        t_blocked = search_engine.normalizar_texto(msg)
        if any(tema in t_blocked for tema in TEMAS_BLOQUEADOS):
            whatsapp.enviar_texto(
                numero,
                "⚠️ Ese trámite no corresponde a la Biblioteca Central. Para pagos de "
                "matrícula, cuotas, mensualidades o deudas académicas generales, por "
                "favor comunícate con la Dirección de tu Escuela."
            )
            return

        # --- Búsqueda difusa sobre la base de conocimiento ---
        fuzzy_result = search_engine.buscar_respuesta(msg)
        if fuzzy_result:
            _errores_usuario[numero] = 0
            session.set_user_state(numero, nombre, f"confirm_fuzzy_{fuzzy_result['id']}")
            confirm_msg = (
                f"🤔 Encontré información sobre *{fuzzy_result['titulo']}*.\n\n"
                "¿Es esto lo que buscas?\nResponde *SI* o *NO*."
            )
            whatsapp.enviar_texto(numero, confirm_msg)
        else:
            errores = _errores_usuario.get(numero, 0) + 1
            if errores >= Config.MAX_ERRORES_CONSECUTIVOS:
                whatsapp.enviar_texto(
                    numero,
                    "⚠️ Veo que tienes problemas para encontrar lo que buscas. Te sugiero "
                    "contactar directamente a un asesor en bibliotecacentral@undac.edu.pe "
                    "o escribe la palabra *menu* para empezar de cero."
                )
                _errores_usuario[numero] = 0
            else:
                _errores_usuario[numero] = errores
                whatsapp.enviar_texto(
                    numero,
                    "No logré identificar tu consulta con seguridad.\n\n"
                    "Puedes escribir un número del menú principal o usar palabras clave como:\n"
                    "🔸 hola / menú\n🔸 no adeudo\n🔸 repositorio\n🔸 carnet de biblioteca\n"
                    "🔸 auditorio\n🔸 turnitin\n\n"
                    "📧 Para consultas del Repositorio: repositorio@undac.edu.pe\n"
                    "📧 Para consultas de la Biblioteca: bibliotecacentral@undac.edu.pe\n\n"
                    "_Si tu consulta es sobre pagos de matrícula o cuotas, debes consultar "
                    "con la Dirección de tu Escuela._"
                )
