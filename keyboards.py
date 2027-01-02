from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from config import TARIFFS


def client_main_kb(is_admin: bool = False, is_executor: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="✨ Заказать услугу", callback_data="c:order")],
        [
            InlineKeyboardButton(text="💰 Наши цены", callback_data="c:prices"),
            InlineKeyboardButton(text="ℹ️ О сервисе", callback_data="c:about"),
        ],
        [
            InlineKeyboardButton(text="❓ Частые вопросы", callback_data="c:faq"),
            InlineKeyboardButton(text="💬 Поддержка", callback_data="c:support"),
        ],
    ]
    if is_executor:
        rows.append([InlineKeyboardButton(text="🧰 Кабинет исполнителя", callback_data="e:home")])
    if is_admin:
        rows.append([InlineKeyboardButton(text="🛠 Панель администратора", callback_data="a:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def support_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✉️ Написать в поддержку", callback_data="c:ticket_new")],
            [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
        ]
    )


def services_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Вынос мусора · от 50 ₽", callback_data="c:srv:trash")],
            [InlineKeyboardButton(text="🐕 Выгул собак · от 99 ₽", callback_data="c:srv:dog")],
            [InlineKeyboardButton(text="🚗 Откапывание авто · 200 ₽", callback_data="c:srv:snow")],
            [InlineKeyboardButton(text="❄️ Уборка участка · 500 ₽", callback_data="c:srv:plot_snow")],
            [InlineKeyboardButton(text="✍️ Своя задача · по договорённости", callback_data="c:srv:custom")],
            [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
        ]
    )


def tariffs_kb(service_key: str) -> InlineKeyboardMarkup:
    opts = TARIFFS[service_key]["options"]
    rows = [
        [InlineKeyboardButton(text=f"🔹 {name} — {price} ₽", callback_data=f"c:tar:{service_key}:{idx}")]
        for idx, (name, price) in enumerate(opts)
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад к услугам", callback_data="c:order")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def phone_request_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Поделиться номером телефона", request_contact=True)],
            [KeyboardButton(text="❌ Отменить оформление")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def confirm_order_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить заказ", callback_data="c:confirm")],
            [
                InlineKeyboardButton(text="✏️ Изменить", callback_data="c:edit"),
                InlineKeyboardButton(text="❌ Отменить", callback_data="c:main"),
            ],
        ]
    )


def admin_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🆕 Новые заказы", callback_data="a:orders:new")],
            [InlineKeyboardButton(text="⏳ Текущие заказы", callback_data="a:orders:active")],
            [InlineKeyboardButton(text="📜 История заказов", callback_data="a:orders:history")],
            [
                InlineKeyboardButton(text="💬 Открытые тикеты", callback_data="a:tickets:open"),
                InlineKeyboardButton(text="📁 Закрытые тикеты", callback_data="a:tickets:closed"),
            ],
            [
                InlineKeyboardButton(text="🚫 Забанить", callback_data="a:ban_prompt"),
                InlineKeyboardButton(text="✅ Разбанить", callback_data="a:unban_prompt"),
            ],
            [
                InlineKeyboardButton(text="📋 Бан-лист", callback_data="a:ban_list"),
                InlineKeyboardButton(text="📊 Статистика", callback_data="a:stats"),
            ],
            [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
        ]
    )


def admin_ticket_actions_kb(ticket_id: int, status: str) -> InlineKeyboardMarkup:
    toggle_btn = (
        InlineKeyboardButton(text="🔒 Закрыть тикет", callback_data=f"a:tk_close:{ticket_id}")
        if status == "Открыт"
        else InlineKeyboardButton(text="🔓 Открыть тикет", callback_data=f"a:tk_open:{ticket_id}")
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✉️ Ответить клиенту", callback_data=f"a:tk_reply:{ticket_id}")],
            [toggle_btn],
            [InlineKeyboardButton(text="⬅️ К списку тикетов", callback_data="a:tickets:open")],
        ]
    )


def admin_order_actions_kb(
    order_id: int,
    has_cooldown: bool = False,
    has_client_cooldown: bool = False,
) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="✅ Принять", callback_data=f"a:st:{order_id}:Принят")],
        [InlineKeyboardButton(text="👤 Назначить исполнителя", callback_data=f"a:assign_list:{order_id}")],
        [
            InlineKeyboardButton(text="⏱ КД заказа (мин)", callback_data=f"a:cd_prompt:{order_id}"),
            InlineKeyboardButton(text="⏱ КД клиента (мин)", callback_data=f"a:ccd_prompt:{order_id}"),
        ],
    ]
    clear_row = []
    if has_cooldown:
        clear_row.append(InlineKeyboardButton(text="♻️ Снять КД заказа", callback_data=f"a:cd_clear:{order_id}"))
    if has_client_cooldown:
        clear_row.append(InlineKeyboardButton(text="♻️ Снять КД клиента", callback_data=f"a:ccd_clear:{order_id}"))
    if clear_row:
        rows.append(clear_row)
    rows.extend([
        [
            InlineKeyboardButton(text="🚀 В работу", callback_data=f"a:st:{order_id}:В работе"),
            InlineKeyboardButton(text="🏁 Выполнен", callback_data=f"a:st:{order_id}:Выполнен"),
        ],
        [InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"a:st:{order_id}:Отменён")],
        [InlineKeyboardButton(text="⬅️ Назад в админку", callback_data="a:home")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def executor_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Мои заказы", callback_data="e:orders")],
            [InlineKeyboardButton(text="💵 Мой заработок и история", callback_data="e:stats")],
            [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
        ]
    )


def executor_order_kb(order_id: int, status: str) -> InlineKeyboardMarkup:
    rows = []
    if status == "Назначен исполнитель":
        rows.append([
            InlineKeyboardButton(text="✅ Принять", callback_data=f"e:acc:{order_id}"),
            InlineKeyboardButton(text="↩️ Отклонить", callback_data=f"e:dec:{order_id}"),
        ])
    if status in ("Принят", "Назначен исполнитель"):
        rows.append([InlineKeyboardButton(text="🚀 Начать выполнение", callback_data=f"e:start:{order_id}")])
    if status == "В работе":
        rows.append([InlineKeyboardButton(text="🏁 Завершить работу", callback_data=f"e:done:{order_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="e:orders")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
