# Chatbot Biblioteca UNDAC — Migración a WhatsApp Cloud API (Meta)

Migración del bot original (Node.js + Baileys, no oficial) a Python + Flask
usando la **API oficial de WhatsApp Cloud de Meta**.

## Arquitectura

```
chatbot_biblioteca/
├── app.py                 # Arranca Flask y recibe los Webhooks de Meta
├── config.py              # Tokens y configuración (vía variables de entorno)
├── requirements.txt
├── .env.example            # Plantilla de variables de entorno
├── api/
│   └── whatsapp.py         # Envío de texto, PDFs, listas y botones vía Graph API
├── core/
│   ├── bot_logic.py         # Máquina de estados y flujo de menús (traducción de index.js)
│   └── search_engine.py     # Búsqueda difusa por Levenshtein (traducción de motorBusqueda.js)
├── database/
│   └── session.py           # Estado de usuario en SQLite (traducción de database.js)
├── data/
│   ├── menu.json
│   └── knowledge.txt
└── PDFs/                   # Coloca aquí los PDFs físicos que el bot debe poder enviar
```

## Instalación

```bash
python3 -m venv venv
source venv/bin/activate        # En Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edita .env y completa TOKEN_META e ID_NUMERO_TELEFONO con tus credenciales reales
```

## Ejecutar en desarrollo

```bash
python app.py
```

Para exponerlo a Meta en desarrollo puedes usar `ngrok`:

```bash
ngrok http 5000
```

Y configurar en el panel de Meta for Developers:
- **Callback URL:** `https://<tu-subdominio>.ngrok-free.app/webhook`
- **Verify Token:** el mismo valor que pusiste en `TOKEN_VERIFICACION` (.env)

## Ejecutar en producción

```bash
gunicorn -w 1 -b 0.0.0.0:5000 app:app
```

⚠️ **Importante:** usa `-w 1` (un solo worker) o migra los contadores en memoria
(anti-spam y errores consecutivos, en `core/bot_logic.py`) a Redis o SQLite si
necesitas más de un worker/proceso, ya que actualmente viven en diccionarios
en memoria del proceso (igual que en el `index.js` original con Baileys).

## PDFs

Coloca los archivos físicos referenciados en `data/menu.json` y `data/knowledge.txt`
(por ejemplo `Documentos_remitir.pdf`, `Modelo_Indices.pdf`, etc.) dentro de la
carpeta `PDFs/`. El bot los sube automáticamente a los servidores de Meta
(`subir_media`) y luego los envía por `media_id`.

## Seguridad

- Ningún token va hardcodeado: todo se carga desde `.env` (no se sube a git).
- Si el `TOKEN_META` que estaba en el `bot.py` original llegó a compartirse
  o subirse a algún repositorio, **revócalo y genera uno nuevo** en Meta for
  Developers antes de desplegar esta versión.
