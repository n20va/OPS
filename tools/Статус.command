#!/bin/zsh
cd "${0:A:h}/.." || exit 1
.venv/bin/python bot.py --status
read -r "?Нажмите Enter, чтобы закрыть окно."
