"""
Manejo de sesiones/estado de usuario en SQLite.
Traducción de database.js (getUserState / setUserState) a Python.

Cada función abre y cierra su propia conexión: Flask puede atender
requests en distintos hilos y sqlite3 no permite compartir una única
conexión entre hilos de forma segura sin cuidado adicional.
"""

import sqlite3
import time
import logging
from contextlib import contextmanager

from config import Config

logger = logging.getLogger(__name__)

ESTADO_POR_DEFECTO = "main"


@contextmanager
def _get_connection():
    conn = sqlite3.connect(Config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def inicializar_base_datos():
    """
    Crea la tabla 'users' si no existe y realiza la migración simple
    de la columna 'last_updated' (equivalente al db.serialize de database.js).
    """
    with _get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                phone_id TEXT PRIMARY KEY,
                name TEXT,
                state TEXT DEFAULT 'main',
                last_updated INTEGER DEFAULT 0
            )
        """)

        # Migración: agregar la columna si la tabla es antigua.
        # Ignoramos el error si la columna ya existe (equivalente al callback vacío en JS).
        try:
            conn.execute("ALTER TABLE users ADD COLUMN last_updated INTEGER DEFAULT 0")
        except sqlite3.OperationalError as e:
            if "duplicate column name" not in str(e):
                logger.warning("Aviso inesperado en migración de 'users': %s", e)

    logger.info("Base de datos inicializada en %s", Config.DB_PATH)


def get_user_state(phone_id: str):
    """
    Devuelve el estado actual del usuario.
    Si pasaron más de TIMEOUT_SESION_SEGUNDOS desde la última actualización
    y el usuario no está en el menú principal, se resetea a 'main'.
    Devuelve None si el usuario no existe en la base de datos.
    """
    with _get_connection() as conn:
        row = conn.execute(
            "SELECT state, last_updated FROM users WHERE phone_id = ?",
            (phone_id,)
        ).fetchone()

        if row is None:
            return None

        ahora = int(time.time())
        segundos_transcurridos = ahora - (row["last_updated"] or 0)

        if row["state"] != ESTADO_POR_DEFECTO and segundos_transcurridos > Config.TIMEOUT_SESION_SEGUNDOS:
            conn.execute(
                "UPDATE users SET state = ?, last_updated = ? WHERE phone_id = ?",
                (ESTADO_POR_DEFECTO, ahora, phone_id)
            )
            return ESTADO_POR_DEFECTO

        return row["state"]


def set_user_state(phone_id: str, name: str, state: str):
    """
    Crea o actualiza el estado de un usuario (upsert),
    equivalente al INSERT ... ON CONFLICT de database.js.
    """
    ahora = int(time.time())
    with _get_connection() as conn:
        conn.execute("""
            INSERT INTO users (phone_id, name, state, last_updated)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(phone_id) DO UPDATE SET
                state = excluded.state,
                name = excluded.name,
                last_updated = excluded.last_updated
        """, (phone_id, name, state, ahora))
