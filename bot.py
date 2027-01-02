import asyncio
import logging
import sys
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

import config
import db
from keyboards import (
    admin_home_kb,
    admin_order_actions_kb,
    admin_ticket_actions_kb,
    client_main_kb,
    confirm_order_kb,
    executor_home_kb,
    executor_order_kb,
    phone_request_kb,
    services_kb,
    support_kb,
    tariffs_kb,
)

logging.basicConfig(level=logging.INFO, stream=sys.stdout)
dp = Dispatcher()

ADMIN_IDS = config.ADMIN_IDS
BOT_TOKEN = config.BOT_TOKEN
TARIFFS = config.TARIFFS
WORK_HOURS = config.WORK_HOURS
ORDER_COOLDOWN_SECONDS = getattr(config, "DECLINE_COOLDOWN_SECONDS", 600)


class OrderStates(StatesGroup):
    custom_task = State()
    client_name = State()
    dog_name = State()
    address = State()
    desired_time = State()
    comment = State()
    phone = State()
    confirm = State()


class SupportStates(StatesGroup):
    waiting_message = State()


class AdminStates(StatesGroup):
    order_cooldown_minutes = State()
    client_cooldown_minutes = State()
    ban_target = State()
    unban_target = State()
    ticket_reply = State()


PRICES_TEXT = (
    f"✨ <b>ЦАРЁВО СЕРВИС · НАШИ ЦЕНЫ</b>\n"
    f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "🗑 <b>Вынос мусора</b>\n"
    "• 1 пакет — <b>50 ₽</b>\n"
    "• 2 пакета — <b>75 ₽</b>\n"
    "• 3 пакета — <b>100 ₽</b>\n"
    "• 4 пакета — <b>125 ₽</b>\n"
    "• 5 пакетов — <b>150 ₽</b>\n\n"
    "🐕 <b>Выгул собак</b>\n"
    "• 10 минут — <b>99 ₽</b>\n"
    "• 20 минут — <b>149 ₽</b>\n"
    "• 30 минут — <b>199 ₽</b>\n"
    "• 45 минут — <b>249 ₽</b>\n"
    "• 60 минут — <b>299 ₽</b>\n\n"
    "🚗 <b>Откапывание автомобиля от снега</b>\n"
    "• Откопать автомобиль — <b>200 ₽</b>\n\n"
    "❄️ <b>Уборка участка от снега</b>\n"
    "• Уборка участка — <b>500 ₽</b>\n\n"
    "✍️ <b>Своя задача (очередь, сопровождение, присмотр и др.)</b>\n"
    "• Стоимость — <b>по договорённости</b>"
)

ABOUT_TEXT = (
    "ℹ️ <b>ЦАРЁВО СЕРВИС · О НАС</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "«Царёво Сервис» — бытовые услуги для жителей <b>ЖК Царёво</b>.\n\n"
    "• 📥 Приём заявок: <b>круглосуточно</b>\n"
    f"• 🕒 Выполнение услуг: <b>{WORK_HOURS}</b>\n"
    "• 👷 Свои постоянные и проверенные исполнители"
)

FAQ_TEXT = (
    "❓ <b>ЦАРЁВО СЕРВИС · ЧАСТЫЕ ВОПРОСЫ</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    f"• 🕒 <b>Когда вы работаете?</b>\n"
    f"  Ежедневно с {WORK_HOURS.replace('–', ' до ')}.\n\n"
    "• 🐕 <b>Есть ли абонементы на выгул?</b>\n"
    "  Нет, каждая прогулка оформляется отдельно.\n\n"
    "• ✏️ <b>Можно ли исправить заказ?</b>\n"
    "  Да, перед отправкой вы увидите сводку и сможете всё проверить."
)

STATUS_EMOJI = {
    "Новый": "🆕",
    "Принят": "✅",
    "Назначен исполнитель": "👤",
    "В работе": "🚀",
    "Выполнен": "🏁",
    "Отменён": "❌",
}


async def safe_edit_text(
    message: Message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = "HTML",
) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


def format_price(price: int | float | None) -> str:
    val = int(price or 0)
    return "<b>по договорённости</b>" if val <= 0 else f"<b>{val} ₽</b>"


def format_cd(seconds: int) -> str:
    mins, secs = divmod(max(0, seconds), 60)
    return f"{mins} мин {secs:02d} сек" if mins else f"{secs} сек"


def get_cooldown_left(order_id: int) -> int:
    return int(db.get_order_cooldown_left(order_id))


def get_client_cd_left(uid: int) -> int:
    return int(db.get_user_order_cooldown_left(uid, ADMIN_IDS))


def decline_order_with_cooldown(order_id: int) -> dict:
    order = db.set_order_cooldown(order_id, ORDER_COOLDOWN_SECONDS, reset_executor=True)
    return order or db.update_order_status(order_id, "Новый")


def build_admin_order_kb(order: dict) -> InlineKeyboardMarkup:
    oid = int(order["id"])
    client_id = int(order["client_id"])
    return admin_order_actions_kb(
        oid,
        has_cooldown=get_cooldown_left(oid) > 0,
        has_client_cooldown=get_client_cd_left(client_id) > 0,
    )


def format_order(o: dict) -> str:
    st_emoji = STATUS_EMOJI.get(o["status"], "📌")
    cd_left = get_cooldown_left(int(o["id"]))
    ccd_left = get_client_cd_left(int(o["client_id"]))
    cd_lines = []
    if cd_left > 0:
        cd_lines.append(f"⏱ <b>КД заказа:</b> <b>{format_cd(cd_left)}</b>")
    if ccd_left > 0:
        cd_lines.append(f"⏳ <b>КД клиента на новые заказы:</b> <b>{format_cd(ccd_left)}</b>")
    cd_block = ("\n".join(cd_lines) + "\n") if cd_lines else ""
    return (
        f"🧾 <b>Заказ {o['order_code']}</b> · {st_emoji} <code>{o['status']}</code>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>Услуга:</b> {o['service_type']} — {o['tariff_name']}\n"
        f"💰 <b>Стоимость:</b> {format_price(o['price'])}\n"
        f"👤 <b>Клиент:</b> {o['client_name']} ({o['phone']})\n"
        f"📍 <b>Адрес:</b> {o['address']}\n"
        f"🕒 <b>Время:</b> {o['desired_time']}\n"
        f"📝 <b>Комментарий:</b> {o['comment'] or '—'}\n"
        f"👷 <b>Исполнитель ID:</b> {o['executor_id'] or 'не назначен'}\n"
        f"{cd_block}"
    )


def format_ticket(t: dict) -> str:
    st_emoji = "🔓" if t["status"] == "Открыт" else "🔒"
    uname = f"@{t['username']}" if t.get("username") else "без username"
    reply_block = f"\n💬 <b>Ответ админа:</b> {t['admin_reply']}" if t.get("admin_reply") else ""
    return (
        f"🎫 <b>Тикет {t['ticket_code']}</b> · {st_emoji} <code>{t['status']}</code>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Клиент:</b> {t['full_name']} ({uname}, ID: <code>{t['client_id']}</code>)\n"
        f"📝 <b>Запрос:</b> {t['message']}"
        f"{reply_block}"
    )


async def notify_admins(bot: Bot, text: str) -> None:
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text, parse_mode="HTML")
        except Exception:
            logging.exception("Failed to notify admin %s", admin_id)


async def notify_client_status(bot: Bot, order: dict, message: str) -> None:
    try:
        await bot.send_message(
            order["client_id"],
            f"🔔 <b>Заказ {order['order_code']}</b>: {message}",
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Failed to notify client %s", order["client_id"])


def is_blocked(user_id: int, username: str | None) -> bool:
    if user_id in ADMIN_IDS:
        return False
    return db.is_user_banned(user_id, username)


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    u = message.from_user
    if is_blocked(u.id, u.username):
        await message.answer("🚫 Доступ к боту ограничен.")
        return
    await state.clear()
    db.upsert_user(u.id, u.username, u.full_name, admin_ids=ADMIN_IDS)
    role = db.get_user_role(u.id, ADMIN_IDS)
    await message.answer(
        "✨ <b>ЦС | ЦАРЁВО СЕРВИС</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n"
        "Помогаем с бытовыми делами в ЖК Царёво.\n\n"
        "👇 Выберите нужный раздел:",
        reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
        parse_mode="HTML",
    )


@dp.message(Command("set_executor"))
async def cmd_set_executor(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: <code>/set_executor &lt;telegram_id&gt; [Имя]</code>", parse_mode="HTML")
        return
    exec_id = int(parts[1])
    name = parts[2] if len(parts) > 2 else f"Исполнитель {exec_id}"
    db.set_user_role(exec_id, "executor", name)
    await message.answer(f"✅ Пользователь <b>{exec_id}</b> ({name}) назначен исполнителем.", parse_mode="HTML")


@dp.message(Command("ban"))
async def cmd_ban(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2:
        await message.answer("Использование: <code>/ban &lt;@username|id&gt; [причина]</code>", parse_mode="HTML")
        return
    target = parts[1]
    reason = parts[2] if len(parts) > 2 else ""
    if target.isdigit() and int(target) in ADMIN_IDS:
        await message.answer("⚠️ Администратора забанить нельзя.")
        return
    rec = db.ban_user(target, message.from_user.id, reason)
    await message.answer(
        f"🚫 Забанен: <code>{rec['tg_id']}</code>" + (f" (@{rec['username']})" if rec.get("username") else ""),
        parse_mode="HTML",
    )


@dp.message(Command("unban"))
async def cmd_unban(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: <code>/unban &lt;@username|id&gt;</code>", parse_mode="HTML")
        return
    ok = db.unban_user(parts[1])
    await message.answer("✅ Пользователь разбанен." if ok else "ℹ️ Пользователь в бан-листе не найден.")


@dp.callback_query(F.data.startswith("c:"))
async def client_callbacks(callback: CallbackQuery, state: FSMContext):
    u = callback.from_user
    if is_blocked(u.id, u.username):
        await callback.answer("🚫 Доступ к боту ограничен.", show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[1]
    uid = u.id
    role = db.get_user_role(uid, ADMIN_IDS)

    if action == "main":
        await state.clear()
        await safe_edit_text(
            callback.message,
            "✨ <b>ЦС | ЦАРЁВО СЕРВИС</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n"
            "👇 Главное меню:",
            reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
        )
    elif action == "prices":
        await safe_edit_text(
            callback.message,
            PRICES_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✨ Заказать услугу", callback_data="c:order")],
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
            ]),
        )
    elif action == "about":
        await safe_edit_text(
            callback.message,
            ABOUT_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")]
            ]),
        )
    elif action == "faq":
        await safe_edit_text(
            callback.message,
            FAQ_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")]
            ]),
        )
    elif action == "support":
        await state.clear()
        await safe_edit_text(
            callback.message,
            "💬 <b>ЦС · Поддержка</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n\n"
            "Нажмите кнопку ниже, чтобы отправить обращение администратору.",
            reply_markup=support_kb(),
        )
    elif action == "ticket_new":
        await state.set_state(SupportStates.waiting_message)
        await safe_edit_text(
            callback.message,
            "✉️ <b>Новое обращение в поддержку</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Напишите ваш вопрос или проблему одним сообщением:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отмена", callback_data="c:support")]
            ]),
        )
    elif action == "order":
        cd_left = get_client_cd_left(uid)
        if cd_left > 0:
            await callback.answer(
                f"⏳ Вы уже создали заказ. Следующий можно оформить через {format_cd(cd_left)}.",
                show_alert=True,
            )
            return
        await safe_edit_text(callback.message, "✨ <b>Выберите услугу:</b>", reply_markup=services_kb())
    elif action == "srv":
        cd_left = get_client_cd_left(uid)
        if cd_left > 0:
            await callback.answer(f"⏳ КД на создание заказов: ещё {format_cd(cd_left)}.", show_alert=True)
            return
        srv_key = parts[2]
        if srv_key == "custom":
            await state.update_data(
                client_id=uid,
                service_key="custom",
                service_type="Своя задача",
                tariff_name="По договорённости",
                price=0,
                dog_name=None,
                custom_task=None,
            )
            await state.set_state(OrderStates.custom_task)
            await safe_edit_text(
                callback.message,
                "✍️ <b>Своя задача</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Опишите подробно, что именно нужно сделать:",
            )
            await callback.answer()
            return
        await state.update_data(dog_name=None, custom_task=None)
        await safe_edit_text(
            callback.message,
            f"<b>{TARIFFS[srv_key]['title']}</b>\nВыберите подходящий тариф:",
            reply_markup=tariffs_kb(srv_key),
        )
    elif action == "tar":
        cd_left = get_client_cd_left(uid)
        if cd_left > 0:
            await callback.answer(f"⏳ КД на создание заказов: ещё {format_cd(cd_left)}.", show_alert=True)
            return
        srv_key, idx = parts[2], int(parts[3])
        tariff_name, price = TARIFFS[srv_key]["options"][idx]
        await state.update_data(
            client_id=uid,
            service_key=srv_key,
            service_type=TARIFFS[srv_key]["title"],
            tariff_name=tariff_name,
            price=price,
            dog_name=None,
            custom_task=None,
        )
        await state.set_state(OrderStates.client_name)
        await safe_edit_text(
            callback.message,
            f"Выбрано: <b>{TARIFFS[srv_key]['title']}</b> · {tariff_name} (<b>{price} ₽</b>)\n\n"
            "👤 Введите ваше <b>имя</b>:",
        )
    elif action == "edit":
        await state.set_state(OrderStates.client_name)
        await safe_edit_text(callback.message, "✏️ Исправим данные. Введите ваше <b>имя</b>:")
    elif action == "confirm":
        cd_left = get_client_cd_left(uid)
        if cd_left > 0:
            await callback.answer(f"⏳ КД на создание заказов: ещё {format_cd(cd_left)}.", show_alert=True)
            return
        data = await state.get_data()
        if not data.get("phone") or not data.get("address"):
            await callback.answer("Не заполнены обязательные поля", show_alert=True)
            return
        cd_sec = 0 if uid in ADMIN_IDS else ORDER_COOLDOWN_SECONDS
        order = db.create_order(data, cooldown_seconds=cd_sec)
        await state.clear()
        await safe_edit_text(
            callback.message,
            f"🎉 Заказ <b>{order['order_code']}</b> успешно создан!\n\n{format_order(order)}",
            reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
        )
        await notify_admins(bot=callback.bot, text=f"🆕 <b>Новый заказ!</b>\n\n{format_order(order)}")
    await callback.answer()


@dp.message(SupportStates.waiting_message)
async def step_support_message(message: Message, state: FSMContext):
    u = message.from_user
    if is_blocked(u.id, u.username):
        return
    text = (message.text or "").strip()
    if len(text) < 2:
        await message.answer("Напишите текст обращения подробнее:")
        return
    ticket = db.create_ticket(u.id, u.username, u.full_name, text)
    await state.clear()
    role = db.get_user_role(u.id, ADMIN_IDS)
    await message.answer(
        f"✅ Обращение <b>{ticket['ticket_code']}</b> отправлено! Администратор скоро ответит.",
        reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
        parse_mode="HTML",
    )
    await notify_admins(
        message.bot,
        f"🆕 <b>Новый тикет поддержки</b>\n\n{format_ticket(ticket)}",
    )


@dp.message(OrderStates.custom_task)
async def step_custom_task(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    task = (message.text or "").strip()
    if len(task) < 5:
        await message.answer("Опишите задачу чуть подробнее (хотя бы пару слов):")
        return
    await state.update_data(custom_task=task)
    await state.set_state(OrderStates.client_name)
    await message.answer("👤 Введите ваше <b>имя</b>:", parse_mode="HTML")


@dp.message(OrderStates.client_name)
async def step_name(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Имя обязательно. Введите корректное имя:")
        return
    await state.update_data(client_name=name)
    data = await state.get_data()
    if data["service_key"] == "dog":
        await state.set_state(OrderStates.dog_name)
        await message.answer("🐾 Введите <b>кличку собаки</b>:", parse_mode="HTML")
    elif data["service_key"] == "snow":
        await state.set_state(OrderStates.address)
        await message.answer("🚗 Укажите <b>местонахождение автомобиля</b>:", parse_mode="HTML")
    elif data["service_key"] == "plot_snow":
        await state.set_state(OrderStates.address)
        await message.answer("❄️ Укажите <b>адрес участка</b>:", parse_mode="HTML")
    else:
        await state.set_state(OrderStates.address)
        await message.answer("📍 Укажите <b>адрес</b>:", parse_mode="HTML")


@dp.message(OrderStates.dog_name)
async def step_dog_name(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    dog_name = (message.text or "").strip()
    if not dog_name:
        await message.answer("Кличка обязательна. Введите кличку собаки:")
        return
    await state.update_data(dog_name=dog_name)
    await state.set_state(OrderStates.address)
    await message.answer("📍 Укажите <b>адрес</b>:", parse_mode="HTML")


@dp.message(OrderStates.address)
async def step_address(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    addr = (message.text or "").strip()
    if len(addr) < 3:
        await message.answer("Адрес обязателен. Введите адрес или местонахождение:")
        return
    await state.update_data(address=addr)
    await state.set_state(OrderStates.desired_time)
    await message.answer(
        f"🕒 Укажите <b>желаемое время</b> выполнения (рабочее время: <b>{WORK_HOURS}</b>):",
        parse_mode="HTML",
    )


@dp.message(OrderStates.desired_time)
async def step_time(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    t = (message.text or "").strip()
    if not t:
        await message.answer(f"Укажите желаемое время (в пределах {WORK_HOURS}):")
        return
    await state.update_data(desired_time=t)
    await state.set_state(OrderStates.comment)
    await message.answer("📝 Добавьте <b>дополнительный комментарий</b> (или «-»):", parse_mode="HTML")


@dp.message(OrderStates.comment)
async def step_comment(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    raw = (message.text or "").strip()
    data = await state.get_data()
    comment = "" if raw == "-" else raw
    parts_comment = []
    if data.get("custom_task"):
        parts_comment.append(f"Задача: {data['custom_task']}")
    if data.get("dog_name"):
        parts_comment.append(f"Кличка: {data['dog_name']}")
    if comment:
        parts_comment.append(comment)
    await state.update_data(comment="; ".join(parts_comment))
    await state.set_state(OrderStates.phone)
    await message.answer("📱 Поделитесь номером телефона через кнопку ниже:", reply_markup=phone_request_kb())


@dp.message(OrderStates.phone)
async def step_phone(message: Message, state: FSMContext):
    if is_blocked(message.from_user.id, message.from_user.username):
        return
    if message.text == "❌ Отменить оформление":
        await state.clear()
        await message.answer("Оформление отменено.", reply_markup=ReplyKeyboardRemove())
        return
    if not message.contact or not message.contact.phone_number:
        await message.answer("Пожалуйста, нажмите кнопку «📱 Поделиться номером телефона».", reply_markup=phone_request_kb())
        return
    phone = message.contact.phone_number
    db.upsert_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.full_name,
        phone=phone,
        admin_ids=ADMIN_IDS,
    )
    await state.update_data(phone=phone)
    await state.set_state(OrderStates.confirm)
    data = await state.get_data()
    summary = (
        "📋 <b>Проверьте заказ перед отправкой:</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>Услуга:</b> {data['service_type']} — {data['tariff_name']}\n"
        f"💰 <b>Стоимость:</b> {format_price(data['price'])}\n"
        f"👤 <b>Имя:</b> {data['client_name']}\n"
        f"📱 <b>Телефон:</b> {phone}\n"
        f"📍 <b>Адрес:</b> {data['address']}\n"
        f"🕒 <b>Время:</b> {data['desired_time']}\n"
        f"📝 <b>Комментарий:</b> {data.get('comment') or '—'}"
    )
    await message.answer("✅ Данные получены.", reply_markup=ReplyKeyboardRemove())
    await message.answer(summary, reply_markup=confirm_order_kb(), parse_mode="HTML")


@dp.message(AdminStates.ticket_reply)
async def admin_ticket_reply_input(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    reply_text = (message.text or "").strip()
    if not reply_text:
        await message.answer("Введите текст ответа клиенту:")
        return
    data = await state.get_data()
    tid = int(data["reply_ticket_id"])
    ticket = db.reply_ticket(tid, reply_text, reopen=False)
    await state.clear()
    if not ticket:
        await message.answer("❌ Тикет не найден.")
        return
    try:
        await message.bot.send_message(
            ticket["client_id"],
            f"💬 <b>Ответ по тикету {ticket['ticket_code']}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{reply_text}",
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Failed to deliver ticket reply to %s", ticket["client_id"])
    await message.answer(
        f"✅ Ответ отправлен клиенту.\n\n{format_ticket(ticket)}",
        reply_markup=admin_ticket_actions_kb(tid, ticket["status"]),
        parse_mode="HTML",
    )


@dp.message(AdminStates.order_cooldown_minutes)
async def admin_set_order_cd_input(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Введите целое число минут больше 0 (например, <code>15</code>):", parse_mode="HTML")
        return
    minutes = int(raw)
    data = await state.get_data()
    oid = int(data["cd_order_id"])
    order = db.set_order_cooldown(oid, minutes * 60, reset_executor=False)
    await state.clear()
    if not order:
        await message.answer("❌ Заказ не найден.")
        return
    await message.answer(
        f"⏱ На заказ <b>{order['order_code']}</b> накинут КД: <b>{minutes} мин</b>.\n\n{format_order(order)}",
        reply_markup=build_admin_order_kb(order),
        parse_mode="HTML",
    )


@dp.message(AdminStates.client_cooldown_minutes)
async def admin_set_client_cd_input(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Введите целое число минут больше 0 (например, <code>30</code>):", parse_mode="HTML")
        return
    minutes = int(raw)
    data = await state.get_data()
    oid = int(data["ccd_order_id"])
    order = db.get_order(oid)
    await state.clear()
    if not order:
        await message.answer("❌ Заказ не найден.")
        return
    client_id = int(order["client_id"])
    db.set_user_order_cooldown(client_id, minutes * 60)
    await message.answer(
        f"⏳ Клиенту <code>{client_id}</code> накинут КД на новые заказы: <b>{minutes} мин</b>.\n\n{format_order(order)}",
        reply_markup=build_admin_order_kb(order),
        parse_mode="HTML",
    )


@dp.message(AdminStates.ban_target)
async def admin_ban_input(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    target = parts[0] if parts else ""
    reason = parts[1] if len(parts) > 1 else ""
    if not target:
        await message.answer("Укажите <code>@username</code> или <code>telegram_id</code>:", parse_mode="HTML")
        return
    if target.isdigit() and int(target) in ADMIN_IDS:
        await message.answer("⚠️ Администратора забанить нельзя.")
        return
    rec = db.ban_user(target, message.from_user.id, reason)
    await state.clear()
    await message.answer(
        f"🚫 Пользователь забанен: <code>{rec['tg_id']}</code>" + (f" (@{rec['username']})" if rec.get("username") else ""),
        reply_markup=admin_home_kb(),
        parse_mode="HTML",
    )


@dp.message(AdminStates.unban_target)
async def admin_unban_input(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    target = (message.text or "").strip()
    ok = db.unban_user(target)
    await state.clear()
    await message.answer(
        "✅ Пользователь разбанен." if ok else "ℹ️ Пользователь в бан-листе не найден.",
        reply_markup=admin_home_kb(),
    )


@dp.callback_query(F.data.startswith("a:"))
async def admin_callbacks(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Недостаточно прав", show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[1]

    if action == "home":
        await state.clear()
        await safe_edit_text(callback.message, "🛠 <b>ЦС · Панель администратора</b>", reply_markup=admin_home_kb())
    elif action == "tickets":
        mode = parts[2]
        status = "Открыт" if mode == "open" else "Закрыт"
        tickets = db.list_tickets(status=status, limit=15)
        if not tickets:
            await safe_edit_text(
                callback.message,
                f"📭 Тикетов со статусом «{status}» пока нет.",
                reply_markup=admin_home_kb(),
                parse_mode=None,
            )
        else:
            emoji = "🔓" if status == "Открыт" else "🔒"
            rows = [
                [
                    InlineKeyboardButton(
                        text=f"{emoji} {t['ticket_code']} · {t['full_name']}",
                        callback_data=f"a:tk_view:{t['id']}",
                    )
                ]
                for t in tickets
            ]
            rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="a:home")])
            await safe_edit_text(
                callback.message,
                f"<b>{emoji} Тикеты ({status})</b>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            )
    elif action == "tk_view":
        tid = int(parts[2])
        t = db.get_ticket(tid)
        if not t:
            await callback.answer("Тикет не найден", show_alert=True)
            return
        await safe_edit_text(callback.message, format_ticket(t), reply_markup=admin_ticket_actions_kb(tid, t["status"]))
    elif action == "tk_reply":
        tid = int(parts[2])
        t = db.get_ticket(tid)
        if not t:
            await callback.answer("Тикет не найден", show_alert=True)
            return
        await state.set_state(AdminStates.ticket_reply)
        await state.update_data(reply_ticket_id=tid)
        await safe_edit_text(
            callback.message,
            f"✉️ Напишите ответ клиенту по тикету <b>{t['ticket_code']}</b>:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отмена", callback_data=f"a:tk_view:{tid}")]
            ]),
        )
    elif action == "tk_open":
        tid = int(parts[2])
        t = db.set_ticket_status(tid, "Открыт")
        if t:
            try:
                await callback.bot.send_message(
                    t["client_id"],
                    f"🔓 Ваш тикет <b>{t['ticket_code']}</b> открыт, вопросом занимается администратор.",
                    parse_mode="HTML",
                )
            except Exception:
                logging.exception("Failed to notify client %s on ticket open", t["client_id"])
            await safe_edit_text(callback.message, format_ticket(t), reply_markup=admin_ticket_actions_kb(tid, t["status"]))
    elif action == "tk_close":
        tid = int(parts[2])
        t = db.set_ticket_status(tid, "Закрыт")
        if t:
            try:
                await callback.bot.send_message(
                    t["client_id"],
                    f"🔒 Ваш тикет <b>{t['ticket_code']}</b> закрыт.",
                    parse_mode="HTML",
                )
            except Exception:
                logging.exception("Failed to notify client %s on ticket close", t["client_id"])
            await safe_edit_text(callback.message, format_ticket(t), reply_markup=admin_ticket_actions_kb(tid, t["status"]))
    elif action == "orders":
        mode = parts[2]
        if mode == "new":
            orders = db.list_orders(["Новый"])
        elif mode == "active":
            orders = db.list_orders(["Принят", "Назначен исполнитель", "В работе"])
        else:
            orders = db.list_orders(["Выполнен", "Отменён"])
        if not orders:
            await safe_edit_text(callback.message, "📭 Заказов пока нет.", reply_markup=admin_home_kb(), parse_mode=None)
        else:
            rows = [
                [
                    InlineKeyboardButton(
                        text=f"{STATUS_EMOJI.get(o['status'], '📌')} {o['order_code']} · {o['price']} ₽ · {o['status']}",
                        callback_data=f"a:view:{o['id']}",
                    )
                ]
                for o in orders[:10]
            ]
            rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="a:home")])
            await safe_edit_text(callback.message, "<b>📋 Список заказов</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action == "view":
        oid = int(parts[2])
        o = db.get_order(oid)
        if not o:
            await callback.answer("Заказ не найден", show_alert=True)
            return
        await safe_edit_text(callback.message, format_order(o), reply_markup=build_admin_order_kb(o))
    elif action == "cd_prompt":
        oid = int(parts[2])
        await state.set_state(AdminStates.order_cooldown_minutes)
        await state.update_data(cd_order_id=oid)
        await safe_edit_text(
            callback.message,
            f"⏱ Введите количество минут КД для заказа <b>#{oid}</b> (например, <code>15</code>):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data=f"a:view:{oid}")]]),
        )
    elif action == "cd_clear":
        oid = int(parts[2])
        order = db.clear_order_cooldown(oid)
        if order:
            await safe_edit_text(callback.message, format_order(order), reply_markup=build_admin_order_kb(order))
    elif action == "ccd_prompt":
        oid = int(parts[2])
        order = db.get_order(oid)
        if not order:
            await callback.answer("Заказ не найден", show_alert=True)
            return
        await state.set_state(AdminStates.client_cooldown_minutes)
        await state.update_data(ccd_order_id=oid)
        await safe_edit_text(
            callback.message,
            f"⏳ Введите количество минут КД на новые заказы для клиента <code>{order['client_id']}</code>:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data=f"a:view:{oid}")]]),
        )
    elif action == "ccd_clear":
        oid = int(parts[2])
        order = db.get_order(oid)
        if order:
            db.clear_user_order_cooldown(int(order["client_id"]))
            await safe_edit_text(callback.message, format_order(order), reply_markup=build_admin_order_kb(order))
    elif action == "ban_prompt":
        await state.set_state(AdminStates.ban_target)
        await safe_edit_text(
            callback.message,
            "🚫 Введите <code>@username</code> или <code>telegram_id</code> для бана (можно через пробел указать причину):",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="a:home")]]),
        )
    elif action == "unban_prompt":
        await state.set_state(AdminStates.unban_target)
        await safe_edit_text(
            callback.message,
            "✅ Введите <code>@username</code> или <code>telegram_id</code> для разбана:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="a:home")]]),
        )
    elif action == "ban_list":
        banned = db.list_banned_users(limit=20)
        if not banned:
            text = "📋 <b>Бан-лист пуст.</b>"
        else:
            lines = ["📋 <b>Забаненные пользователи:</b>", "━━━━━━━━━━━━━━━━━━"]
            for b in banned:
                uname = f"@{b['username']}" if b.get("username") else "без username"
                reason = f" — {b['reason']}" if b.get("reason") else ""
                lines.append(f"• <code>{b['tg_id']}</code> ({uname}){reason}")
            text = "\n".join(lines)
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a:home")]]),
        )
    elif action == "assign_list":
        oid = int(parts[2])
        cd_left = get_cooldown_left(oid)
        if cd_left > 0:
            await callback.answer(f"⏱ На заказе КД: ещё {format_cd(cd_left)}", show_alert=True)
            return
        executors = db.list_executors()
        if not executors:
            await callback.answer("Нет исполнителей. Добавьте через /set_executor", show_alert=True)
            return
        rows = [
            [InlineKeyboardButton(text=f"👷 {e['full_name']} ({e['tg_id']})", callback_data=f"a:assign:{oid}:{e['tg_id']}")]
            for e in executors
        ]
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"a:view:{oid}")])
        await safe_edit_text(callback.message, "Выберите исполнителя:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode=None)
    elif action == "assign":
        oid, exec_id = int(parts[2]), int(parts[3])
        cd_left = get_cooldown_left(oid)
        if cd_left > 0:
            await callback.answer(f"⏱ На заказе КД: ещё {format_cd(cd_left)}", show_alert=True)
            return
        order = db.assign_executor(oid, exec_id)
        if order:
            await notify_client_status(callback.bot, order, "назначен исполнитель.")
            try:
                await callback.bot.send_message(
                    exec_id,
                    f"🆕 <b>Назначен новый заказ</b>\n\n{format_order(order)}",
                    parse_mode="HTML",
                )
            except Exception:
                logging.exception("Failed to notify executor %s", exec_id)
            await safe_edit_text(callback.message, format_order(order), reply_markup=build_admin_order_kb(order))
    elif action == "st":
        oid, status = int(parts[2]), parts[3]
        if status == "Новый":
            cd_left = get_cooldown_left(oid)
            if cd_left > 0:
                await callback.answer(f"⏱ На заказе КД: ещё {format_cd(cd_left)}", show_alert=True)
                return
        order = db.update_order_status(oid, status)
        if order:
            await notify_client_status(callback.bot, order, f"статус изменён на «{status}».")
            if order["executor_id"] and status == "Отменён":
                try:
                    await callback.bot.send_message(
                        order["executor_id"],
                        f"❌ Заказ {order['order_code']} отменён администратором.",
                    )
                except Exception:
                    pass
            await safe_edit_text(callback.message, format_order(order), reply_markup=build_admin_order_kb(order))
    elif action == "stats":
        s = db.get_stats()
        text = (
            "📊 <b>ЦС · Статистика и финансы</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"📦 Всего заказов: <b>{s['total_orders']}</b>\n"
            f"🏁 Выполнено: <b>{s['done_orders']}</b>\n"
            f"❌ Отменено: <b>{s['canceled_orders']}</b>\n\n"
            f"💰 Выручка (выполненные): <b>{s['revenue']} ₽</b>\n"
            f"🏢 Доход компании (35%): <b>{s['company_income']} ₽</b>\n"
            f"👷 Заработок исполнителей (65%): <b>{s['executors_income']} ₽</b>"
        )
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a:home")]]),
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("e:"))
async def executor_callbacks(callback: CallbackQuery):
    u = callback.from_user
    if is_blocked(u.id, u.username):
        await callback.answer("🚫 Доступ к боту ограничен.", show_alert=True)
        return
    uid = u.id
    parts = callback.data.split(":")
    action = parts[1]

    if action == "home":
        await safe_edit_text(callback.message, "🧰 <b>ЦС · Кабинет исполнителя</b>", reply_markup=executor_home_kb())
    elif action == "orders":
        orders = db.list_orders(executor_id=uid, limit=15)
        if not orders:
            await safe_edit_text(callback.message, "📭 Назначенных заказов пока нет.", reply_markup=executor_home_kb(), parse_mode=None)
        else:
            rows = [
                [
                    InlineKeyboardButton(
                        text=f"{STATUS_EMOJI.get(o['status'], '📌')} {o['order_code']} · {o['executor_share']} ₽",
                        callback_data=f"e:view:{o['id']}",
                    )
                ]
                for o in orders
            ]
            rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="e:home")])
            await safe_edit_text(callback.message, "<b>📋 Мои заказы</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action == "view":
        oid = int(parts[2])
        o = db.get_order(oid)
        if not o:
            await callback.answer("Заказ не найден", show_alert=True)
            return
        await safe_edit_text(callback.message, format_order(o), reply_markup=executor_order_kb(oid, o["status"]))
    elif action in ("acc", "dec", "start", "done"):
        oid = int(parts[2])
        o = db.get_order(oid)
        if not o:
            await callback.answer("Заказ не найден", show_alert=True)
            return
        if action == "acc":
            order = db.update_order_status(oid, "Принят")
            await notify_admins(callback.bot, f"✅ Исполнитель {uid} принял заказ {order['order_code']}.")
        elif action == "dec":
            order = decline_order_with_cooldown(oid)
            await notify_admins(
                callback.bot,
                f"↩️ Исполнитель {uid} отклонил заказ {order['order_code']}. КД: 10 мин.",
            )
            await safe_edit_text(
                callback.message,
                f"↩️ Заказ <b>{order['order_code']}</b> отклонён. Повторное назначение доступно через 10 мин.",
                reply_markup=executor_home_kb(),
            )
            await callback.answer()
            return
        elif action == "start":
            order = db.update_order_status(oid, "В работе")
            await notify_client_status(callback.bot, order, "исполнитель приступил к работе.")
        else:
            order = db.update_order_status(oid, "Выполнен")
            await notify_client_status(callback.bot, order, "заказ выполнен.")
            await notify_admins(
                callback.bot,
                f"🏁 Заказ {order['order_code']} выполнен (доля исполнителя: {order['executor_share']} ₽).",
            )
        await safe_edit_text(callback.message, format_order(order), reply_markup=executor_order_kb(oid, order["status"]))
    elif action == "stats":
        s = db.get_stats(executor_id=uid)
        text = (
            "💵 <b>Мой заработок и история</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"📦 Всего назначено: <b>{s['total_orders']}</b>\n"
            f"🏁 Выполнено: <b>{s['done_orders']}</b>\n"
            f"❌ Отменено: <b>{s['canceled_orders']}</b>\n"
            f"💰 Мой заработок (65%): <b>{s['my_income']} ₽</b>"
        )
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="e:home")]]),
        )
    await callback.answer()


async def main():
    logging.info("Starting Tsarevo Service bot...")
    db.init_db()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot, drop_pending_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
