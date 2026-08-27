"""
Configuración central del bot: tokens, IDs y constantes de Meta.
Los valores sensibles se cargan desde variables de entorno (.env)
para evitar exponer credenciales en el código fuente.
"""

import os
from dotenv import load_dotenv

# Carga las variables definidas en un archivo .env ubicado en la raíz del proyecto
load_dotenv()


class Config:
    # --- Verificación del Webhook (Meta) ---
    TOKEN_VERIFICACION = os.getenv("TOKEN_VERIFICACION", "undac_secreto_2026")

    # --- Credenciales de la API de WhatsApp Cloud ---
    TOKEN_META = os.getenv("TOKEN_META")
    ID_NUMERO_TELEFONO = os.getenv("ID_NUMERO_TELEFONO")

    # --- Endpoints de la Graph API ---
    GRAPH_API_VERSION = os.getenv("GRAPH_API_VERSION", "v20.0")
    GRAPH_API_URL = (
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{ID_NUMERO_TELEFONO}/messages"
    )
    GRAPH_MEDIA_URL = (
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{ID_NUMERO_TELEFONO}/media"
    )

    # --- Rutas de datos ---
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, "data")
    MENU_JSON_PATH = os.path.join(DATA_DIR, "menu.json")
    KNOWLEDGE_TXT_PATH = os.path.join(DATA_DIR, "knowledge.txt")

    # Carpeta donde se guardan físicamente los PDFs que el bot puede enviar
    # (equivalente a la carpeta ../PDFs referenciada en index.js)
    PDFS_DIR = os.path.join(BASE_DIR, "PDFs")

    # --- Base de datos ---
    DB_PATH = os.path.join(BASE_DIR, "biblioteca.db")

    # --- Lógica de negocio (equivalente a TIMEOUT_MS en database.js) ---
    TIMEOUT_SESION_SEGUNDOS = 30 * 60  # 30 minutos

    # --- Anti-spam (equivalente a userLastMessageTime en index.js) ---
    ANTI_SPAM_SEGUNDOS = 1.5

    # --- Límite de errores consecutivos antes de sugerir contacto humano ---
    MAX_ERRORES_CONSECUTIVOS = 3

    # --- Panel de administrador ---
    SECRET_KEY = os.getenv("SECRET_KEY", "cambia-esta-clave-en-produccion")
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

    @classmethod
    def validar(cls):
        """Verifica que las credenciales críticas estén presentes al arrancar."""
        faltantes = []
        if not cls.TOKEN_META:
            faltantes.append("TOKEN_META")
        if not cls.ID_NUMERO_TELEFONO:
            faltantes.append("ID_NUMERO_TELEFONO")
        if faltantes:
            raise EnvironmentError(
                f"Faltan variables de entorno obligatorias: {', '.join(faltantes)}. "
                "Revisa tu archivo .env"
            )
