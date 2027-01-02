import os

BOT_TOKEN = (
    os.getenv("BOT_TOKEN")
    or "8660446916:AAE-eyxE3gTUx-S2Qf-i7y6TClMymzrhj4o"
).strip()

DB_PATH = (os.getenv("DB_PATH") or "tsarevo_service.db").strip()
WORK_HOURS = "10:00–21:00"
DECLINE_COOLDOWN_SECONDS = 600  # 10 минут

ADMIN_IDS: set[int] = {5127859662, 8865466808}
INITIAL_EXECUTORS: list[tuple[int, str]] = []

COMPANY_SHARE = 0.35
EXECUTOR_SHARE = 0.65

TARIFFS = {
    "trash": {
        "title": "🗑 Вынос мусора",
        "options": [
            ("1 пакет", 50),
            ("2 пакета", 75),
            ("3 пакета", 100),
            ("4 пакета", 125),
            ("5 пакетов", 150),
        ],
    },
    "dog": {
        "title": "🐕 Выгул собак",
        "options": [
            ("10 минут", 99),
            ("20 минут", 149),
            ("30 минут", 199),
            ("45 минут", 249),
            ("60 минут", 299),
        ],
    },
    "snow": {
        "title": "🚗 Откапывание автомобиля от снега",
        "options": [
            ("Откопать автомобиль", 200),
        ],
    },
    "plot_snow": {
        "title": "❄️ Уборка участка от снега",
        "options": [
            ("Уборка участка", 500),
        ],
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
