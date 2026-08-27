"""
Motor de búsqueda difusa sobre la base de conocimiento (knowledge.txt).
Traducción de motorBusqueda.js: normalización de texto, distancia de
Levenshtein y puntuación por similitud de palabras.
"""

import os
import re
import unicodedata
import logging

from config import Config

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "que", "para", "como", "sobre", "del", "las", "los", "una", "uno", "con", "por",
    "cual", "este", "esta", "estos", "estas", "sus", "tus", "mis", "son",
    "mas", "muy", "pero", "porque", "cuando", "donde", "quien", "ayuda", "ayudar",
    "puedes", "puede", "hacer", "haces", "hola", "ola", "buenos", "buenas", "dias",
    "tardes", "noches", "quiero", "necesito", "favor", "informacion", "dime", "saber"
}

_PDF_REGEX = re.compile(r"\[PDF:\s*(.+?)\]")
_SEPARADOR_SECCIONES = re.compile(r"=+")

_bloques_conocimiento = []


def normalizar_texto(texto: str = "") -> str:
    """Minúsculas, sin tildes, sin puntuación. Equivalente a normalizarTexto en JS."""
    texto = texto.lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")  # quitar tildes
    texto = re.sub(r"[^a-z0-9\s]", "", texto)
    return texto.strip()


def _distancia_levenshtein(a: str, b: str) -> int:
    """Distancia de edición clásica (programación dinámica), igual que en JS."""
    if len(a) == 0:
        return len(b)
    if len(b) == 0:
        return len(a)

    matriz = [[0] * (len(a) + 1) for _ in range(len(b) + 1)]
    for i in range(len(b) + 1):
        matriz[i][0] = i
    for j in range(len(a) + 1):
        matriz[0][j] = j

    for i in range(1, len(b) + 1):
        for j in range(1, len(a) + 1):
            if b[i - 1] == a[j - 1]:
                matriz[i][j] = matriz[i - 1][j - 1]
            else:
                matriz[i][j] = min(
                    matriz[i - 1][j - 1] + 1,
                    matriz[i][j - 1] + 1,
                    matriz[i - 1][j] + 1,
                )
    return matriz[len(b)][len(a)]


def _similitud_palabra(palabra: str, objetivo: str) -> bool:
    """Determina si dos palabras son 'suficientemente parecidas'."""
    if palabra == objetivo:
        return True
    if objetivo and palabra in objetivo and len(palabra) > 4:
        return True

    if len(palabra) >= 4:
        dist = _distancia_levenshtein(palabra, objetivo)
        if dist <= 2 and len(palabra) >= 6:
            return True
        if dist <= 1 and len(palabra) >= 4:
            return True
    return False


def cargar_base_conocimiento():
    """
    Lee knowledge.txt, lo divide por secciones ('===...===') y construye
    la lista de bloques indexados con sus palabras normalizadas.
    Debe llamarse una vez al arrancar la aplicación.
    """
    global _bloques_conocimiento
    _bloques_conocimiento = []

    file_path = Config.KNOWLEDGE_TXT_PATH
    if not os.path.exists(file_path):
        logger.warning("No se encontró knowledge.txt en %s", file_path)
        return

    with open(file_path, "r", encoding="utf-8") as f:
        contenido = f.read()

    secciones = _SEPARADOR_SECCIONES.split(contenido)

    for sec in secciones:
        texto = sec.strip()
        if len(texto) > 20 and "SECCIÓN " not in texto:
            pdfs = []
            for match in _PDF_REGEX.finditer(texto):
                pdfs.extend(s.strip() for s in match.group(1).split(","))

            texto_limpio = _PDF_REGEX.sub("", texto).strip()

            lineas = texto_limpio.split("\n")
            titulo_original = lineas[0] if lineas else ""
            if lineas:
                lineas[0] = f"*{lineas[0].strip()}*"
                texto_limpio = "\n".join(lineas)

            norm = normalizar_texto(texto_limpio)
            titulo_norm = normalizar_texto(titulo_original)

            _bloques_conocimiento.append({
                "id": str(len(_bloques_conocimiento)),
                "titulo": titulo_original.strip(),
                "texto_original": texto_limpio,
                "pdfs": pdfs,
                "palabras": [w for w in norm.split() if len(w) > 2 and w not in STOP_WORDS],
                "palabras_titulo": [w for w in titulo_norm.split() if len(w) > 2 and w not in STOP_WORDS],
            })

    logger.info("Base de conocimiento cargada: %d bloques", len(_bloques_conocimiento))


def buscar_respuesta(mensaje_usuario: str):
    """
    Busca el bloque de conocimiento más relevante para el mensaje del usuario.
    Devuelve un dict {id, titulo, texto, pdfs} o None si no hay coincidencia suficiente.
    """
    norm = normalizar_texto(mensaje_usuario)
    palabras_usuario = [w for w in norm.split() if len(w) > 2 and w not in STOP_WORDS]

    if not palabras_usuario:
        return None

    mejor_bloque = None
    max_puntos = 0

    for bloque in _bloques_conocimiento:
        puntos = 0

        for user_word in palabras_usuario:
            in_title = False
            for title_word in bloque["palabras_titulo"]:
                if _similitud_palabra(user_word, title_word):
                    puntos += 3  # alto peso a coincidencias en el título
                    in_title = True
                    break

            if not in_title:
                for block_word in bloque["palabras"]:
                    if _similitud_palabra(user_word, block_word):
                        puntos += 1
                        break

        if len(norm) > 5 and norm in normalizar_texto(bloque["texto_original"]):
            puntos += 5

        if puntos > max_puntos:
            max_puntos = puntos
            mejor_bloque = bloque
        elif puntos == max_puntos and puntos > 0 and mejor_bloque:
            # Empate: nos quedamos con el bloque más conciso/corto
            if len(bloque["texto_original"]) < len(mejor_bloque["texto_original"]):
                mejor_bloque = bloque

    if max_puntos >= 2 or (max_puntos >= 1 and len(palabras_usuario) == 1):
        return {
            "id": mejor_bloque["id"],
            "titulo": mejor_bloque["titulo"],
            "texto": "🤖 *Respuesta Automática:*\n\n" + mejor_bloque["texto_original"],
            "pdfs": mejor_bloque["pdfs"],
        }

    return None


def obtener_bloque_por_id(bloque_id: str):
    """Recupera un bloque de conocimiento específico por su id."""
    bloque = next((b for b in _bloques_conocimiento if b["id"] == bloque_id), None)
    if bloque is None:
        return None
    return {
        "texto": "🤖 *Respuesta Automática:*\n\n" + bloque["texto_original"],
        "pdfs": bloque["pdfs"],
    }
