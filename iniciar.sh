#!/data/data/com.termux/files/usr/bin/bash
# Arranca (o reinicia) el bot dentro de tmux.
# Lo usa Termux:Boot al prender el celular, y también puedes correrlo a mano.

source ~/.bashrc

termux-wake-lock                     # que Android no lo duerma
pgrep -x sshd > /dev/null || sshd    # SSH encendido para entrar desde la laptop

# Si ya había una sesión "bot", la cierra para no tener dos copias (error Conflict)
tmux has-session -t bot 2>/dev/null && tmux kill-session -t bot

# Si el bot se cae (sin internet, error, etc.), vuelve a arrancar a los 10 s
tmux new -d -s bot "cd ~/bot && while true; do python bot.py; echo 'Reiniciando en 10 s...'; sleep 10; done"

echo "Bot iniciado. Míralo con: tmux attach -t bot"
