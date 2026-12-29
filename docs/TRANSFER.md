# OPS Assistant · код, почта и перенос

## Где что менять

| Файл | Назначение |
|---|---|
| bot.py | Точка входа main(). poll() получает события Telegram, handle() проверяет личный чат и команды, callback() обрабатывает нажатия. reply() проверяет разрешённые адреса, send_digest() собирает письмо и выбирает почтовый сервис. |
| ops/access.py | Роли, проверка Telegram ID, подтверждение выдачи и отзыва гостевого доступа. |
| ops/runtime.py | Проверка времени последнего опроса Telegram и защита от второй копии в той же папке. |
| ops/kb.py | KnowledgeBase загружает архив, обрабатывает дубли, считает бенч, утилизацию и рентабельность. answer() выбирает сценарий, lookup() отправляет в OpenRouter подходящие фрагменты для отбора. |
| data/kb_data.zip | Учебные сотрудники, проекты, диапазоны ставок, правила, FAQ и заметки. При замене данных сохраните имена файлов и столбцов, проверьте коэффициенты в ops/kb.py и перезапустите бота. |
| ops/menu.py | Тексты и раскладка кнопок, карточка бенча, одноразовое подтверждение отправки. |
| ops/recipient.py | Ввод и проверка получателя. После подтверждения меняет порядок адресов в ALLOWED_EMAILS. |
| ops/digest.py | HTML-оформление и таблица письма. Команда python -m ops.digest создаёт submission/digest-preview.html без отправки. Тема и обычный текст письма задаются в bot.py. |
| ops/gmail_api.py | Вход через Google, сохранение и обновление токена, отправка через HTTPS с правом gmail.send. |
| tools/setup_telegram.py | Привязка личного чата. Для нового бота обновите USERNAME в этом файле. |
| tools/setup_gmail.py, tools/check_gmail.py | Отдельная настройка и проверка Gmail SMTP. Для Gmail API эти скрипты не нужны. |
| data/questions.txt, tests/test_bot.py | Семь вопросов и автотесты. При изменении порядка вопросов проверьте TITLES в ops/menu.py и тесты. |
| requirements.txt, .env.example, .gitignore | Зависимости, шаблон настроек и исключения Git. |
| README.md | Установка, сценарий демонстрации и правила расчётов. |

Бот запускается из bot.py. Для проверки используйте /status в Telegram или `python bot.py --status` в отдельном терминале.

## Смена почты

**Кому отправлять.** В личном чате откройте «Дайджест» → «Изменить почту» или /email. Введите адрес и подтвердите. Для удаления старого адреса уберите его из ALLOWED_EMAILS в .env. Первый адрес используется в кнопке отправки. Команда /digest с явным разрешённым адресом отправляет письмо сразу.

**С какого аккаунта отправлять.** Текущий режим — Gmail API. Один адрес в SMTP_FROM не выдаёт доступа к почтовому ящику.

1. В терминале с ботом нажмите Ctrl+C. Укажите адрес нового аккаунта в SMTP_FROM в .env. Оставьте USE_GMAIL_API=1. ALLOWED_EMAILS меняйте, только если меняется и получатель.
2. Если приложение в режиме External / Testing, в [Google Auth Platform → Audience](https://console.cloud.google.com/auth/audience) выберите проект OPS Bot и добавьте новый Gmail в Test users.
3. Из папки проекта с активным виртуальным окружением запустите `python -m ops.gmail_api`. В браузере выберите именно новый аккаунт и разрешите отправку. При успехе скрипт заменит private/gmail_token.json. Для того же OAuth-проекта подходит прежний private/credentials.json.
4. Если вход не завершился, не запускайте отправку с новым SMTP_FROM и старым токеном. Повторите вход либо верните прежний адрес и авторизуйте соответствующий аккаунт.
5. Запустите `python bot.py`. Отправьте дайджест на свой разрешённый адрес и проверьте поле «От» в полученном письме. Для возврата к прежнему аккаунту повторите эти шаги с его адресом.

## Перенос

**Только пользоваться ботом с другого телефона или компьютера.** Войдите в тот же аккаунт Telegram и откройте существующий чат. Компьютер с bot.py должен оставаться включённым и подключённым к сети.

**Запуск на другом компьютере.** Распакуйте source.zip в новую папку. Установите Python 3.10+ и откройте терминал в папке с bot.py. Ниже команды для новой установки. Не перезаписывайте уже заполненный .env.

macOS или Linux

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
chmod 600 .env
python -m unittest -q
python bot.py --demo
```

Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m unittest -q
.\.venv\Scripts\python.exe bot.py --demo
```

В Windows вместо python в следующих шагах используйте `.\.venv\Scripts\python.exe`.

1. На новом устройстве заполните .env. Для того же бота и владельца нужны прежние TELEGRAM_BOT_TOKEN и CHAT_ID. Укажите OPENROUTER_API_KEY, OPENROUTER_MODEL=openrouter/free, SMTP_FROM и ALLOWED_EMAILS. Передавайте секреты отдельно через защищённое хранилище. Не загружайте их в общий архив.
2. Для Gmail API создайте рядом с bot.py папку private и сохраните файл OAuth-клиента Desktop app из своего проекта Google в private/credentials.json. На собственное доверенное устройство его можно перенести защищённым способом. Если файла нет, создайте новый Desktop app в [Clients](https://console.cloud.google.com/auth/clients). Авторизуйте Gmail командой `python -m ops.gmail_api`. Скрипт сам выставит USE_GMAIL_API=1. Старый private/gmail_token.json, пароль приложения Gmail и ключ Brevo для этого варианта не нужны.
3. При переносе своего бота с тем же CHAT_ID список гостей можно перенести отдельно в private/guests.json. Без него гостям нужно заново выдать доступ через /access. Остановите bot.py на старом компьютере через Ctrl+C. Запустите `python bot.py` на новом. Две копии с одним токеном конфликтуют при получении сообщений.
4. В Telegram проверьте /start, /bench, свободный вопрос и отправку дайджеста себе. При необходимости остановите новую копию перед возвратом к прежней.

**Если проект получает другой человек.** Для самостоятельной копии передайте только source.zip. Новый владелец создаёт своего бота, указывает его USERNAME в tools/setup_telegram.py, выполняет `python -m tools.setup_telegram` и подключает свои OpenRouter и Google. Пересылка исходников не передаёт владение существующим ботом. Не передавайте личные .env, private/credentials.json или private/gmail_token.json.
