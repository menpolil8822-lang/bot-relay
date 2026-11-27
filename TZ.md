# ТЗ: Бот связи пользователь ↔ админ (aiogram 3 + SQLite)

## Общая идея
Telegram-бот для релейной связи: пользователи пишут боту → сообщения уходят админам карточками с кнопками → админы отвечают реплаем → ответы возвращаются пользователям.

---

## 1. Архитектура и стек
- **Python**: 3.11+
- **Framework**: aiogram 3.x (long polling)
- **DB**: SQLite + SQLAlchemy 2.0 (async) + aiosqlite
- **Config**: pydantic-settings + .env
- **Logging**: rotating file handler (stdout + file)
- **Deploy**: Dockerfile, docker-compose.yml, systemd unit

---

## 2. База данных (4 таблицы)

### users
| Поле | Тип | Описание |
|------|-----|----------|
| id | BIGINT PK | Telegram user_id |
| username | VARCHAR(255) | @username |
| first_name | VARCHAR(255) | |
| last_name | VARCHAR(255) | |
| is_blocked | BOOLEAN | заблокирован ли пользователь |
| created_at | DATETIME | |

### messages
| Поле | Тип | Описание |
|------|-----|----------|
| id | INT PK AI | |
| user_id | BIGINT FK | → users.id |
| admin_message_id | BIGINT UQ | ID сообщения у админа (для реплая) |
| content_type | VARCHAR(50) | text, photo, video, document, audio, voice, sticker, animation, video_note, contact, location |
| file_id | VARCHAR(255) | Telegram file_id для медиа |
| text | TEXT | текст/подпись |
| created_at | DATETIME | |

### blocked_users
| Поле | Тип | Описание |
|------|-----|----------|
| id | INT PK AI | |
| user_id | BIGINT FK UQ | → users.id |
| blocked_by | BIGINT | admin_id, кто заблокировал |
| reason | TEXT | причина |
| created_at | DATETIME | |

### admin_logs
| Поле | Тип | Описание |
|------|-----|----------|
| id | INT PK AI | |
| admin_id | BIGINT | |
| action | VARCHAR(100) | block, unblock, reply, broadcast, admin_add, admin_del |
| target_user_id | BIGINT NULL | |
| details | TEXT | |
| created_at | DATETIME | |

---

## 3. Пользовательский флоу
1. Пользователь пишет боту (любой контент: текст, фото, видео, документ, аудио, голосовое, стикер, гифка, видео-кружок, контакт, локация)
2. Бот сохраняет в БД, пересылает **всем** админам карточкой с inline-кнопками:
   - **Ответить** (callback: `reply:<msg_id>`) — админ реплает на это сообщение
   - **Заблокировать** (callback: `block:<user_id>`) — бан пользователя
   - **Спам** (callback: `spam:<user_id>`) — бан + пометка спам
3. Админ нажимает **Ответить** → бот ждёт реплай на это сообщение → при реплае отправляет пользователю
4. Если пользователь заблокирован — его сообщения игнорируются (логируются)
5. Антиспам: sliding window 10 сообщений/мин на пользователя

---

## 4. Админ-функции (inline кнопки)
- **Ответить** — переход в режим реплая (подсказка "Ответьте реплаем на это сообщение")
- **Заблокировать** — запись в blocked_users, is_blocked=true, лог
- **Спам** — то же + пометка в логе

---

## 5. Админ-команды
| Команда | Описание |
|---------|----------|
| `/stats` | Пользователей всего, заблокировано, сообщений за 24ч, за всё время |
| `/broadcast <текст>` | Рассылка всем НЕзаблокированным (delay 0.05с, лог успехов/ошибок) |
| `/unblock <user_id>` | Разблокировать пользователя |
| `/logs [N]` | Последние N записей admin_logs (по умолчанию 20) |
| `/admin_add <user_id>` | Добавить админа (в runtime + .env) |
| `/admin_del <user_id>` | Удалить админа |
| `/admin_list` | Список текущих админов |

---

## 6. Конфигурация (.env)
```env
BOT_TOKEN=...
ADMIN_IDS=123456789,987654321  # comma-separated
DATABASE_URL=sqlite+aiosqlite:///./data/bot.db
LOG_LEVEL=INFO
LOG_FILE=logs/bot.log
RATE_LIMIT_MESSAGES=10
RATE_LIMIT_WINDOW=60
BROADCAST_DELAY=0.05
```

---

## 7. Логирование
- RotatingFileHandler: maxBytes=5MB, backupCount=5
- Формат: `%(asctime)s | %(levelname)-8s | %(name)s | %(message)s`
- Уровни: DEBUG/INFO/WARNING/ERROR
- В файл + stdout

---

## 8. Деплой
- **Dockerfile**: python:3.11-slim, non-root user, healthcheck
- **docker-compose.yml**: volume для data/ и logs/, restart: unless-stopped
- **systemd**: `bot-relay.service`, WorkingDirectory, ExecStart, Restart=on-failure

---

## 9. Структура проекта
```
bot/
├── .env
├── .env.example
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── bot-relay.service
├── README.md
├── main.py
├── config.py
├── logging_config.py
├── db/
│   ├── __init__.py
│   ├── models.py
│   ├── database.py
│   └── crud.py
├── handlers/
│   ├── __init__.py
│   ├── user.py
│   ├── admin.py
│   └── callbacks.py
├── middlewares/
│   ├── __init__.py
│   ├── rate_limit.py
│   ├── admin_check.py
│   └── error_handler.py
├── keyboards/
│   ├── __init__.py
│   └── admin.py
├── utils/
│   ├── __init__.py
│   └── helpers.py
├── data/
│   └── bot.db
└── logs/
    └── bot.log
```