@echo off
REM --- Inicia el bot de WhatsApp (Waitress + ngrok) ---

REM 1. Levanta Waitress en una ventana minimizada
start "Waitress - Bot Biblioteca" /min cmd /k "cd /d C:\Users\USER\Downloads\chatbot_biblioteca\chatbot_biblioteca && call venv\Scripts\activate.bat && waitress-serve --host=0.0.0.0 --port=5000 app:app"

REM 2. Espera 5 segundos a que Waitress termine de arrancar
timeout /t 5 /nobreak > nul

REM 3. Levanta ngrok con tu dominio fijo, en otra ventana minimizada
start "Ngrok - Tunel Bot" /min cmd /k "ngrok http --url=https://mazedly-nonglutenous-cammy.ngrok-free.dev 5000"