import os

BOT_TOKEN = os.getenv("8660446916:AAG9BuvzXWX56bRUzu1FTsV__D7AAmGfCLk") or "8660446916:AAG9BuvzXWX56bRUzu1FTsV__D7AAmGfCLk"
DB_PATH = os.getenv("DB_PATH", "tsarevo_service.db")

WORK_HOURS = "10:00–21:00"

# Telegram user_id администраторов (можно указать несколько через запятую)
ADMIN_IDS: set[int] = {5127859662,8865466808}

# Начальный список исполнителей: (telegram_id, "Имя Фамилия")
INITIAL_EXECUTORS: list[tuple[int, str]] = [
    # ("Нургалиев Давид"),
]

COMPANY_SHARE = 0.35
EXECUTOR_SHARE = 0.65
DELIVERY_PERCENT = 0.05  # 5% от суммы заказа

TARIFFS = {
    "trash": {
        "title": "Вынос мусора",
        "options": [
            ("1 пакет", 50),
            ("2 пакета", 75),
            ("3 пакета", 100),
            ("4 пакета", 125),
            ("5 пакетов", 150),
        ],
    },
    "dog": {
        "title": "Выгул собак",
        "options": [
            ("10 минут", 99),
            ("20 минут", 149),
            ("30 минут", 199),
            ("45 минут", 249),
            ("60 минут", 299),
        ],
    },
    "snow": {
        "title": "Откапывание автомобиля от снега",
        "options": [
            ("Откопать автомобиль", 200),
        ],
    },
    "plot_snow": {
        "title": "Уборка участка от снега",
        "options": [
            ("Уборка участка", 500),
        ],
    },
    "delivery": {
        "title": "Доставка продуктов",
        "options": [],
    },
}

STATUSES = [
    "Новый",
    "Принят",
    "Назначен исполнитель",
    "В работе",
    "Выполнен",
    "Отменён",
]
