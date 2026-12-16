# 🤖 Bot de Telegram en Termux (Android)

Bot personal de Telegram que corre las 24 horas en un **celular Android antiguo** (Samsung A51) usando **Termux**. Le da una segunda vida al equipo: lo convierte en un pequeño **servidor de archivos** y en un **monitor de su propio estado** (batería y temperatura), todo controlado desde Telegram.
![Bot respondiendo en Telegram](captura_bot.jpeg)
<img src="captura_bot.jpeg" alt="Bot respondiendo en Telegram" width="300">

## ✨ Funciones

**📟 Monitoreo del celular**
- `/bateria`: porcentaje, estado de carga, salud y temperatura de la batería.
- `/espacio`: espacio libre y usado del almacenamiento.
- `/ping`: confirma que el bot está activo y cuánto tiempo lleva encendido.
- **Alertas automáticas:** revisa el equipo cada 5 minutos y avisa si la temperatura pasa de 40 °C (y cuando vuelve a la normalidad) o si la batería baja a 20 % o 10 % sin cargador.

**📁 Servidor de archivos**
- Envíale al bot un archivo, foto, video, audio o nota de voz y lo guarda en el celular.
- Si escribes una carpeta en el pie de foto (por ejemplo `fotos`), lo guarda ahí.
- `/archivos [carpeta]`: lista lo guardado.
- `/descargar carpeta/archivo`: te envía un archivo guardado.

**⏰ Otros**
- `/recordar MINUTOS TEXTO`: recordatorio dentro de X minutos.

## 🔒 Seguridad

- **Solo responde a su dueño:** todos los comandos están filtrados por el ID de Telegram del propietario (`OWNER_ID`).
- **Sin datos sensibles en el código:** el token y el ID se leen desde variables de entorno.
- **Protección contra path traversal:** las rutas que escribe el usuario se validan para que no puedan salir de la carpeta del servidor (por ejemplo `../../`).
- **No sobrescribe archivos:** si ya existe uno con el mismo nombre, agrega `(1)`, `(2)`, etc.
- Respeta los límites de Telegram para bots (descarga de hasta 20 MB y envío de hasta 50 MB).

## 🛠️ Tecnologías

- **Python 3.10+** con programación asíncrona (`asyncio`)
- **[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot)** v21
- **Termux** y **Termux:API** (lectura de batería y temperatura)
- **Termux:Boot** + **tmux** para que arranque solo y se reinicie si se cae
- **Bash** para el script de arranque

## 🚀 Instalación en Termux

1. Instala **Termux**, **Termux:API** y **Termux:Boot** desde F-Droid.
2. En Termux:
   ```bash
   pkg update && pkg install python tmux termux-api openssh git
   termux-setup-storage
   git clone https://github.com/ZaloRT/bot-telegram-termux.git ~/bot
   cd ~/bot
   pip install -r requirements.txt
   ```
3. Crea tu bot con [@BotFather](https://t.me/BotFather) y obtén tu ID de Telegram (por ejemplo con @userinfobot).
4. Copia el contenido de `.env.example` al final de tu `~/.bashrc`, pon tus valores y ejecuta `source ~/.bashrc`.
5. Arranca el bot:
   ```bash
   chmod +x iniciar.sh
   ./iniciar.sh
   ```
6. *(Opcional)* Para que arranque solo al encender el celular:
   ```bash
   mkdir -p ~/.termux/boot
   cp iniciar.sh ~/.termux/boot/
   ```

Para ver el bot en vivo: `tmux attach -t bot` (salir sin detenerlo: `Ctrl+B` y luego `D`).

## 📂 Estructura

```
bot-telegram-termux/
├── bot.py            # Lógica del bot
├── iniciar.sh        # Arranque con tmux, wake-lock y reinicio automático
├── requirements.txt  # Dependencias de Python
├── .env.example      # Plantilla de variables de entorno
└── .gitignore
```

## 👤 Autor

**Gonzalo Reátegui Tello**, estudiante de Ingeniería de Sistemas de Información (UPC).
[LinkedIn](https://www.linkedin.com/in/gonzalo-reategui-tello) · [GitHub](https://github.com/ZaloRT)
