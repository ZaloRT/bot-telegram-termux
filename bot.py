"""
Bot de Telegram + mini servidor de archivos para Termux (Samsung A51).

Comandos:
  /start o /ayuda       -> muestra los comandos
  /ping                 -> comprueba que el bot está vivo
  /bateria              -> estado y temperatura de la batería
  /recordar MIN TEXTO   -> recordatorio dentro de MIN minutos
  /archivos [carpeta]   -> lista lo que hay guardado en el servidor
  /descargar RUTA       -> te envía un archivo del servidor
  /espacio              -> espacio libre en el celular

Además:
  - Si le mandas un archivo, foto, video o audio, lo guarda en el servidor.
  - Cada 5 minutos revisa la temperatura y te avisa si pasa de 40 °C.
  - Te avisa si la batería baja a 20 % (y a 10 %) sin estar cargando.

Variables de entorno:
  BOT_TOKEN     (obligatoria) token de @BotFather
  OWNER_ID      (obligatoria) tu ID de Telegram
  SERVIDOR_DIR  (opcional) carpeta del servidor.
                Por defecto: ~/storage/shared/Servidor  (visible en "Mis archivos")
"""

import asyncio
import json
import logging
import os
import shutil
import subprocess
import time
from datetime import datetime

from telegram import BotCommand, BotCommandScopeChat, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# --- Configuración -----------------------------------------------------------

TOKEN = os.environ.get("BOT_TOKEN")
OWNER_ID = os.environ.get("OWNER_ID")

if not TOKEN or not OWNER_ID:
    raise SystemExit("Faltan BOT_TOKEN u OWNER_ID en ~/.bashrc.")

OWNER_ID = int(OWNER_ID)
SOLO_DUENO = filters.User(user_id=OWNER_ID)
INICIO = datetime.now()

SERVIDOR_DIR = os.path.realpath(
    os.path.expanduser(os.environ.get("SERVIDOR_DIR", "~/storage/shared/Servidor"))
)

# Alertas de temperatura
INTERVALO_REVISION = 5 * 60   # cada 5 minutos
TEMP_ALERTA = 40.0            # avisa desde esta temperatura
TEMP_NORMAL = 37.0            # avisa cuando vuelve a bajar de esta
ESPERA_ENTRE_ALERTAS = 30 * 60  # no repite la alerta antes de 30 min

# Alertas de batería
BATERIA_BAJA = 20             # avisa cuando baja a este % o menos sin cargador
BATERIA_CRITICA = 10          # segundo aviso, más urgente

# Límites de Telegram para bots
MAX_ENVIO = 50 * 1024 * 1024    # el bot puede enviarte hasta 50 MB
MAX_RECIBO = 20 * 1024 * 1024   # el bot puede descargar hasta 20 MB

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

tareas_pendientes: set[asyncio.Task] = set()


def lanzar_tarea(coro) -> None:
    """Crea una tarea en segundo plano y guarda la referencia."""
    tarea = asyncio.create_task(coro)
    tareas_pendientes.add(tarea)
    tarea.add_done_callback(tareas_pendientes.discard)


# --- Utilidades --------------------------------------------------------------

def leer_bateria() -> dict | None:
    """Devuelve los datos de termux-battery-status o None si falla."""
    try:
        salida = subprocess.run(
            ["termux-battery-status"], capture_output=True, text=True, timeout=15
        )
        return json.loads(salida.stdout)
    except (FileNotFoundError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return None


def ruta_segura(relativa: str) -> str | None:
    """
    Convierte una ruta escrita por el usuario en una ruta real dentro de
    SERVIDOR_DIR. Devuelve None si intenta salirse de la carpeta (ej: ../../).
    """
    completa = os.path.realpath(os.path.join(SERVIDOR_DIR, relativa.strip("/")))
    if os.path.commonpath([completa, SERVIDOR_DIR]) != SERVIDOR_DIR:
        return None
    return completa


def tamano_legible(n: float) -> str:
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unidad}" if unidad == "B" else f"{n:.1f} {unidad}"
        n /= 1024
    return f"{n:.1f} TB"


def nombre_libre(carpeta: str, nombre: str) -> str:
    """Si el archivo ya existe, agrega (1), (2)... para no sobrescribirlo."""
    base, ext = os.path.splitext(nombre)
    candidato, i = nombre, 1
    while os.path.exists(os.path.join(carpeta, candidato)):
        candidato = f"{base} ({i}){ext}"
        i += 1
    return candidato


# --- Comandos básicos --------------------------------------------------------

async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hola, soy tu bot corriendo en el A51 🤖\n\n"
        "📟 Celular\n"
        "/ping – ver si estoy vivo\n"
        "/bateria – estado y temperatura\n"
        "/espacio – espacio libre\n\n"
        "📁 Servidor de archivos\n"
        "/archivos – ver lo guardado\n"
        "/archivos fotos – ver una carpeta\n"
        "/descargar fotos/playa.jpg – recibir un archivo\n"
        "Mándame cualquier archivo, foto o video y lo guardo.\n"
        "Pon una carpeta en el pie de foto (ej: fotos) para guardarlo ahí.\n\n"
        "⏰ Otros\n"
        "/recordar 30 estudiar – recordatorio en 30 min\n\n"
        f"Te aviso solo si la temperatura pasa de {TEMP_ALERTA:.0f} °C "
        f"o si la batería baja a {BATERIA_BAJA} % sin cargador."
    )


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    activo = datetime.now() - INICIO
    horas, resto = divmod(int(activo.total_seconds()), 3600)
    await update.message.reply_text(f"🏓 Pong. Llevo {horas} h {resto // 60} min encendido.")


async def bateria(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    datos = await asyncio.to_thread(leer_bateria)
    if datos is None:
        await update.message.reply_text(
            "No pude leer la batería. Revisa que estén instalados 'termux-api' "
            "y la app Termux:API, y que esta tenga permisos."
        )
        return

    temp = datos.get("temperature", 0)
    if temp >= 45:
        aviso = "🔥 Está muy caliente, conviene desconectarlo un rato."
    elif temp >= TEMP_ALERTA:
        aviso = "⚠️ Algo caliente, vigílalo."
    else:
        aviso = "✅ Temperatura normal."

    await update.message.reply_text(
        f"🔋 {datos.get('percentage')} % ({datos.get('status')})\n"
        f"🌡️ {temp:.1f} °C\n"
        f"❤️ Salud: {datos.get('health')}\n"
        f"🔌 Conectado: {datos.get('plugged')}\n\n"
        f"{aviso}"
    )


async def espacio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uso = shutil.disk_usage(SERVIDOR_DIR)
    usado_pct = uso.used / uso.total * 100
    await update.message.reply_text(
        f"💾 Libre: {tamano_legible(uso.free)} de {tamano_legible(uso.total)}\n"
        f"Usado: {usado_pct:.0f} %"
    )


async def recordar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args
    if len(args) < 2 or not args[0].isdigit():
        await update.message.reply_text("Uso: /recordar MINUTOS TEXTO\nEj: /recordar 20 sacar la ropa")
        return

    minutos = int(args[0])
    if not 1 <= minutos <= 1440:
        await update.message.reply_text("Los minutos deben estar entre 1 y 1440 (24 h).")
        return

    texto = " ".join(args[1:])
    chat_id = update.effective_chat.id

    async def enviar_aviso() -> None:
        await asyncio.sleep(minutos * 60)
        await context.bot.send_message(chat_id=chat_id, text=f"⏰ Recordatorio: {texto}")

    lanzar_tarea(enviar_aviso())
    await update.message.reply_text(f"Listo 👍 Te lo recuerdo en {minutos} min.")


# --- Servidor de archivos ----------------------------------------------------

async def archivos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    relativa = " ".join(context.args)
    carpeta = ruta_segura(relativa)
    if carpeta is None:
        await update.message.reply_text("⛔ Esa ruta está fuera del servidor.")
        return
    if not os.path.isdir(carpeta):
        await update.message.reply_text("No existe esa carpeta. Usa /archivos para ver las que hay.")
        return

    elementos = sorted(os.scandir(carpeta), key=lambda e: (not e.is_dir(), e.name.lower()))
    titulo = f"📂 /{relativa.strip('/')}" if relativa.strip("/") else "📂 Servidor"

    if not elementos:
        await update.message.reply_text(f"{titulo}\n\n(vacía) Mándame un archivo para guardarlo.")
        return

    lineas = []
    for e in elementos[:60]:
        if e.is_dir():
            lineas.append(f"📁 {e.name}/")
        else:
            lineas.append(f"📄 {e.name}  ({tamano_legible(e.stat().st_size)})")
    if len(elementos) > 60:
        lineas.append(f"… y {len(elementos) - 60} más")

    await update.message.reply_text(
        f"{titulo}\n\n" + "\n".join(lineas) +
        "\n\nPara recibir uno: /descargar " + (relativa.strip("/") + "/" if relativa.strip("/") else "") + "NOMBRE"
    )


async def descargar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    relativa = " ".join(context.args)
    if not relativa:
        await update.message.reply_text("Uso: /descargar RUTA\nEj: /descargar fotos/playa.jpg")
        return

    ruta = ruta_segura(relativa)
    if ruta is None:
        await update.message.reply_text("⛔ Esa ruta está fuera del servidor.")
        return
    if not os.path.isfile(ruta):
        await update.message.reply_text("No encontré ese archivo. Revisa el nombre con /archivos.")
        return
    if os.path.getsize(ruta) > MAX_ENVIO:
        await update.message.reply_text(
            "Pesa más de 50 MB y Telegram no deja que un bot lo envíe. "
            "Cópialo por SSH con scp."
        )
        return

    await update.message.reply_text("📤 Enviando…")
    with open(ruta, "rb") as f:
        await update.message.reply_document(document=f, filename=os.path.basename(ruta))


async def guardar_archivo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")

    if msg.document:
        adjunto, nombre = msg.document, msg.document.file_name or f"archivo_{marca}"
    elif msg.photo:
        adjunto, nombre = msg.photo[-1], f"foto_{marca}.jpg"  # [-1] = mejor calidad
    elif msg.video:
        adjunto, nombre = msg.video, msg.video.file_name or f"video_{marca}.mp4"
    elif msg.audio:
        adjunto, nombre = msg.audio, msg.audio.file_name or f"audio_{marca}.mp3"
    elif msg.voice:
        adjunto, nombre = msg.voice, f"nota_voz_{marca}.ogg"
    else:
        return

    if adjunto.file_size and adjunto.file_size > MAX_RECIBO:
        await msg.reply_text(
            "Pesa más de 20 MB y Telegram no deja que un bot lo descargue. "
            "Pásalo por SSH con scp."
        )
        return

    # El pie de foto/archivo indica la subcarpeta (opcional)
    subcarpeta = (msg.caption or "").strip()
    carpeta = ruta_segura(subcarpeta)
    if carpeta is None:
        await msg.reply_text("⛔ Esa carpeta está fuera del servidor.")
        return
    os.makedirs(carpeta, exist_ok=True)

    nombre = nombre_libre(carpeta, os.path.basename(nombre))
    destino = os.path.join(carpeta, nombre)

    archivo = await adjunto.get_file()
    await archivo.download_to_drive(destino)

    donde = f"{subcarpeta.strip('/')}/{nombre}" if subcarpeta else nombre
    await msg.reply_text(f"💾 Guardado: {donde} ({tamano_legible(os.path.getsize(destino))})")


async def desconocido(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("No conozco ese comando. Escribe /ayuda.")


# --- Vigilancia del celular (temperatura y batería) --------------------------

async def vigilar_celular(app: Application) -> None:
    ultima_alerta = 0.0
    en_alerta = False
    aviso_bateria = None   # None, "baja" o "critica": último aviso de batería enviado

    while True:
        datos = await asyncio.to_thread(leer_bateria)
        if datos:
            # --- Batería ---
            pct = datos.get("percentage", 100)
            cargando = datos.get("plugged") != "UNPLUGGED"

            if cargando:
                if aviso_bateria is not None:
                    await app.bot.send_message(
                        chat_id=OWNER_ID, text=f"🔌 Listo, ya está cargando ({pct} %)."
                    )
                aviso_bateria = None
            elif pct <= BATERIA_CRITICA and aviso_bateria != "critica":
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=f"🪫 Batería crítica: {pct} %. Ponlo a cargar ya o el bot se apagará.",
                )
                aviso_bateria = "critica"
            elif pct <= BATERIA_BAJA and aviso_bateria is None:
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=f"🔋 Batería baja: {pct} %. Ponlo a cargar cuando puedas.",
                )
                aviso_bateria = "baja"

            # --- Temperatura ---
            temp = datos.get("temperature", 0)
            ahora = time.time()

            if temp >= TEMP_ALERTA and ahora - ultima_alerta >= ESPERA_ENTRE_ALERTAS:
                consejo = (
                    "Desconéctalo del cargador y déjalo enfriar."
                    if datos.get("plugged") != "UNPLUGGED"
                    else "Ponlo en un lugar más ventilado."
                )
                await app.bot.send_message(
                    chat_id=OWNER_ID,
                    text=f"🔥 Alerta: el celular está a {temp:.1f} °C. {consejo}",
                )
                ultima_alerta = ahora
                en_alerta = True

            elif en_alerta and temp < TEMP_NORMAL:
                await app.bot.send_message(
                    chat_id=OWNER_ID, text=f"✅ Ya bajó a {temp:.1f} °C. Todo normal."
                )
                en_alerta = False

        await asyncio.sleep(INTERVALO_REVISION)


MENU = [
    BotCommand("ayuda", "Ver todo lo que puedo hacer"),
    BotCommand("bateria", "Estado y temperatura de la batería"),
    BotCommand("archivos", "Ver archivos guardados (opcional: carpeta)"),
    BotCommand("descargar", "Recibir un archivo: /descargar carpeta/nombre"),
    BotCommand("espacio", "Espacio libre en el celular"),
    BotCommand("recordar", "Recordatorio: /recordar 30 texto"),
    BotCommand("ping", "Ver si el bot está vivo"),
]


async def al_iniciar(app: Application) -> None:
    os.makedirs(SERVIDOR_DIR, exist_ok=True)
    # Menú de comandos al escribir "/" (solo visible en tu chat)
    await app.bot.set_my_commands(MENU, scope=BotCommandScopeChat(chat_id=OWNER_ID))
    lanzar_tarea(vigilar_celular(app))
    await app.bot.send_message(chat_id=OWNER_ID, text="🟢 Bot encendido.")


async def manejar_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logging.error("Error: %s", context.error)


# --- Arranque ----------------------------------------------------------------

def main() -> None:
    app = Application.builder().token(TOKEN).post_init(al_iniciar).build()

    app.add_handler(CommandHandler(["start", "ayuda"], ayuda, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("ping", ping, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("bateria", bateria, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("espacio", espacio, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("recordar", recordar, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("archivos", archivos, filters=SOLO_DUENO))
    app.add_handler(CommandHandler("descargar", descargar, filters=SOLO_DUENO))

    adjuntos = (
        filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE
    )
    app.add_handler(MessageHandler(SOLO_DUENO & adjuntos, guardar_archivo))
    app.add_handler(MessageHandler(SOLO_DUENO & filters.COMMAND, desconocido))
    app.add_error_handler(manejar_error)

    logging.info("Bot iniciado. Servidor en %s", SERVIDOR_DIR)
    app.run_polling()


if __name__ == "__main__":
    main()
