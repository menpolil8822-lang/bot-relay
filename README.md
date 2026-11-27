# Telegram Bot Relay

Бот для релейной связи пользователь ↔ админ. Пользователи пишут боту → сообщения уходят админам карточками с кнопками → админы отвечают реплаем → ответы возвращаются пользователям.

## Возможности

- Приём любых типов сообщений (текст, фото, видео, документы, аудио, голосовые, стикеры, GIF, видео-кружки, контакты, локации)
- Пересылка сообщений всем админам с inline-кнопками: **Ответить**, **Заблокировать**, **Спам**
- Режим ответа: админ реплает на сообщение бота → ответ уходит пользователю
- Блокировка пользователей с логированием
- Антиспам: sliding window (10 сообщений/минуту на пользователя)
- Админ-команды: `/stats`, `/broadcast`, `/unblock`, `/logs`, `/admin_add`, `/admin_del`, `/admin_list`
- SQLite + SQLAlchemy 2.0 (async)
- Логирование с ротацией (файл + stdout)
- Деплой: Docker, docker-compose, systemd

## Требования

- Python 3.11+
- Telegram Bot Token (от @BotFather)
- User ID админов (от @userinfobot)

## Установка и запуск

### 1. Клонирование и настройка

```bash
cd bot
cp .env.example .env
# Отредактируйте .env: вставьте BOT_TOKEN и ADMIN_IDS
```

### 2. Локальный запуск

```bash
pip install -r requirements.txt
python main.py
```

### 3. Docker

```bash
docker-compose up -d --build
docker-compose logs -f
```

### 4. Systemd (Linux сервер)

```bash
sudo cp bot-relay.service /etc/systemd/system/
sudo mkdir -p /opt/bot-relay
sudo cp -r . /opt/bot-relay/
sudo useradd -r -s /bin/bash botuser
sudo chown -R botuser:botuser /opt/bot-relay
sudo systemctl daemon-reload
sudo systemctl enable --now bot-relay
sudo journalctl -u bot-relay -f
```

## Структура проекта

```
bot/
├── .env                    # Конфигурация (не в git)
├── .env.example           # Шаблон конфигурации
├── requirements.txt       # Зависимости
├── Dockerfile
├── docker-compose.yml
├── bot-relay.service      # systemd unit
├── main.py                # Точка входа
├── config.py              # Настройки (pydantic-settings)
├── logging_config.py      # Настройка логирования
├── db/
│   ├── models.py          # SQLAlchemy модели
│   ├── database.py        # Async engine, session
│   └── crud.py            # CRUD операции
├── handlers/
│   ├── user.py            # Пользовательские сообщения
│   ├── admin.py           # Админ-команды
│   └── callbacks.py       # Callback queries
├── middlewares/
│   ├── rate_limit.py      # Антиспам
│   ├── admin_check.py     # Проверка админа
│   └── error_handler.py   # Обработка ошибок
├── keyboards/
│   └── admin.py           # Inline клавиатуры
├── utils/
│   └── helpers.py         # Утилиты форматирования
├── data/
│   └── bot.db             # SQLite база
└── logs/
    └── bot.log            # Логи
```

## Переменные окружения (.env)

```env
BOT_TOKEN=123456:ABC-DEF...     # Обязательно, от @BotFather
ADMIN_IDS=123456789,987654321   # Обязательно, через запятую
DATABASE_URL=sqlite+aiosqlite:///./data/bot.db
LOG_LEVEL=INFO
LOG_FILE=logs/bot.log
RATE_LIMIT_MESSAGES=10
RATE_LIMIT_WINDOW=60
BROADCAST_DELAY=0.05
```

## Админ-команды

| Команда | Описание |
|---------|----------|
| `/stats` | Статистика: пользователи, заблокированные, сообщения за 24ч/всего |
| `/broadcast <текст>` | Рассылка всем неблокированным пользователям |
| `/unblock <user_id>` | Разблокировать пользователя |
| `/logs [N]` | Последние N записей админ-лога (по умолчанию 20) |
| `/admin_add <user_id>` | Добавить админа (в runtime и .env) |
| `/admin_del <user_id>` | Удалить админа |
| `/admin_list` | Список текущих админов |

## Inline-кнопки на карточке сообщения

- **✉️ Ответить** — переход в режим ответа (бот ждёт реплай)
- **🚫 Заблокировать** — бан пользователя + лог
- **🗑 Спам** — бан + пометка "спам" в логе

## Как ответить пользователю

1. Админ получает сообщение с кнопками
2. Нажимает **Ответить**
3. Бот просит: "Напишите ответ (реплай на это сообщение будет отправлен пользователю)"
4. Админ пишет ответ (текст или медиа)
5. Бот отправляет пользователю

## Логирование

- Формат: `%(asctime)s | %(levelname)-8s | %(name)s | %(message)s`
- Ротация: 5 МБ на файл, 5 бэкапов
- Вывод: файл (`logs/bot.log`) + stdout
- Уровни: DEBUG, INFO, WARNING, ERROR

## База данных

4 таблицы:
- `users` — пользователи бота
- `messages` — история сообщений (связь user ↔ admin_message_id)
- `blocked_users` — заблокированные пользователи
- `admin_logs` — логи действий админов

## Лицензия

MIT