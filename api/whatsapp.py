"""
Capa de comunicación con la API oficial de WhatsApp Cloud (Meta).
Traducción y adaptación de las funciones enviar_texto, enviar_lista
y enviar_documento que existían en bot.py.
"""

import os
import logging
import requests

from config import Config

logger = logging.getLogger(__name__)

TIMEOUT_REQUEST = 10  # segundos, para no bloquear el webhook indefinidamente


def _headers() -> dict:
    """Genera los headers en cada llamada (evita cachear un token viejo)."""
    return {
        "Authorization": f"Bearer {Config.TOKEN_META}",
        "Content-Type": "application/json",
    }


def _post(payload: dict) -> bool:
    """
    Función interna centralizada para enviar cualquier payload a la Graph API.
    Devuelve True si Meta aceptó el mensaje (HTTP 2xx), False en caso contrario.
    """
    try:
        respuesta = requests.post(
            Config.GRAPH_API_URL,
            json=payload,
            headers=_headers(),
            timeout=TIMEOUT_REQUEST,
        )
        respuesta.raise_for_status()
        return True
    except requests.exceptions.HTTPError as e:
        logger.error(
            "Error HTTP al enviar mensaje a WhatsApp: %s - Respuesta: %s",
            e, getattr(e.response, "text", "sin cuerpo")
        )
    except requests.exceptions.RequestException as e:
        logger.error("Error de conexión al enviar mensaje a WhatsApp: %s", e)
    return False


def enviar_texto(numero: str, texto: str) -> bool:
    """Envía un mensaje de texto simple."""
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "text",
        "text": {"body": texto},
    }
    return _post(payload)


def enviar_documento(numero: str, url_pdf: str, nombre_archivo: str, caption: str = None) -> bool:
    """Envía un documento (PDF) por enlace público."""
    documento = {
        "link": url_pdf,
        "filename": nombre_archivo,
    }
    if caption:
        documento["caption"] = caption

    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "document",
        "document": documento,
    }
    return _post(payload)


def enviar_lista(numero: str, header: str, body: str, boton: str, secciones: list) -> bool:
    """
    Envía un mensaje interactivo tipo lista.
    'secciones' debe seguir el formato de Meta:
    [{"title": "...", "rows": [{"id": "...", "title": "...", "description": "..."}]}]
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "header": {"type": "text", "text": header},
            "body": {"text": body},
            "footer": {"text": "Asistente Virtual"},
            "action": {
                "button": boton,
                "sections": secciones,
            },
        },
    }
    return _post(payload)


def subir_media(ruta_archivo: str) -> str | None:
    """
    Sube un archivo local (ej. un PDF de la carpeta /data/PDFs) a los servidores
    de Meta y devuelve el media_id para poder enviarlo después.
    Es el equivalente a leer el buffer del archivo con fs.readFileSync en Baileys.
    """
    try:
        with open(ruta_archivo, "rb") as archivo:
            files = {"file": (os.path.basename(ruta_archivo), archivo, "application/pdf")}
            data = {"messaging_product": "whatsapp"}
            respuesta = requests.post(
                Config.GRAPH_MEDIA_URL,
                headers={"Authorization": f"Bearer {Config.TOKEN_META}"},
                data=data,
                files=files,
                timeout=TIMEOUT_REQUEST,
            )
            respuesta.raise_for_status()
            return respuesta.json().get("id")
    except FileNotFoundError:
        logger.error("Archivo no encontrado al subir media: %s", ruta_archivo)
    except requests.exceptions.RequestException as e:
        logger.error("Error subiendo media a Meta: %s", e)
    return None


def enviar_documento_por_media_id(numero: str, media_id: str, nombre_archivo: str, caption: str = None) -> bool:
    """Envía un documento previamente subido, referenciado por su media_id."""
    documento = {
        "id": media_id,
        "filename": nombre_archivo,
    }
    if caption:
        documento["caption"] = caption

    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "document",
        "document": documento,
    }
    return _post(payload)


def marcar_como_leido(message_id: str) -> bool:
    """Marca un mensaje entrante como leído (doble check azul)."""
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
    }
    return _post(payload)


def enviar_botones(numero: str, texto_cuerpo: str, botones: list) -> bool:
    """
    Envía un mensaje interactivo tipo botones de respuesta rápida.
    'botones' es una lista de hasta 3 dicts: {"id": "...", "title": "..."}
    Útil para los menús numerados de menu.json (máx 3 opciones por mensaje).
    """
    reply_buttons = [
        {"type": "reply", "reply": {"id": b["id"], "title": b["title"][:20]}}
        for b in botones[:3]
    ]
    payload = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": texto_cuerpo},
            "action": {"buttons": reply_buttons},
        },
    }
    return _post(payload)
