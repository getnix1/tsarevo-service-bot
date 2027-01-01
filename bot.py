import asyncio
import logging
import sys
from aiogram import Bot, Dispatcher, F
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

from config import ADMIN_IDS, BOT_TOKEN, TARIFFS, WORK_HOURS
from db import (
    assign_executor,
    create_order,
    get_order,
    get_stats,
    get_user_role,
    init_db,
    list_executors,
    list_orders,
    set_user_role,
    update_order_status,
    upsert_user,
)
from keyboards import (
    admin_home_kb,
    admin_order_actions_kb,
    client_main_kb,
    confirm_order_kb,
    executor_home_kb,
    executor_order_kb,
    phone_request_kb,
    services_kb,
    tariffs_kb,
)

logging.basicConfig(level=logging.INFO, stream=sys.stdout)
dp = Dispatcher()


class OrderStates(StatesGroup):
    client_name = State()
    dog_name = State()
    address = State()
    desired_time = State()
    comment = State()
    phone = State()
    confirm = State()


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
    "• Уборка участка — <b>500 ₽</b>"
)

ABOUT_TEXT = (
    "ℹ️ <b>ЦАРЁВО СЕРВИС · О НАС</b>\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "«Царёво Сервис» — бытовые услуги для жителей <b>ЖК Царёво</b>.\n\n"
    f"• 📥 Приём заявок: <b>круглосуточно</b>\n"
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


def format_order(o: dict) -> str:
    st_emoji = STATUS_EMOJI.get(o["status"], "📌")
    return (
        f"🧾 <b>Заказ {o['order_code']}</b> · {st_emoji} <code>{o['status']}</code>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>Услуга:</b> {o['service_type']} — {o['tariff_name']}\n"
        f"💰 <b>Стоимость:</b> <b>{o['price']} ₽</b>\n"
        f"👤 <b>Клиент:</b> {o['client_name']} ({o['phone']})\n"
        f"📍 <b>Адрес:</b> {o['address']}\n"
        f"🕒 <b>Время:</b> {o['desired_time']}\n"
        f"📝 <b>Комментарий:</b> {o['comment'] or '—'}\n"
        f"👷 <b>Исполнитель ID:</b> {o['executor_id'] or 'не назначен'}"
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


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = message.from_user
    upsert_user(u.id, u.username, u.full_name, admin_ids=ADMIN_IDS)
    role = get_user_role(u.id, ADMIN_IDS)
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
    set_user_role(exec_id, "executor", name)
    await message.answer(f"✅ Пользователь <b>{exec_id}</b> ({name}) назначен исполнителем.", parse_mode="HTML")


@dp.callback_query(F.data.startswith("c:"))
async def client_callbacks(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":")
    action = parts[1]
    uid = callback.from_user.id
    role = get_user_role(uid, ADMIN_IDS)

    if action == "main":
        await state.clear()
        await callback.message.edit_text(
            "✨ <b>ЦС | ЦАРЁВО СЕРВИС</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n"
            "👇 Главное меню:",
            reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
            parse_mode="HTML",
        )
    elif action == "prices":
        await callback.message.edit_text(
            PRICES_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✨ Заказать услугу", callback_data="c:order")],
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")],
            ]),
            parse_mode="HTML",
        )
    elif action == "about":
        await callback.message.edit_text(
            ABOUT_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")]
            ]),
            parse_mode="HTML",
        )
    elif action == "faq":
        await callback.message.edit_text(
            FAQ_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")]
            ]),
            parse_mode="HTML",
        )
    elif action == "support":
        await callback.message.edit_text(
            "💬 <b>ЦС · Поддержка</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🕒 Часы работы: <b>{WORK_HOURS}</b>\n\n"
            "Напишите ваш вопрос — мы передадим его администратору.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="c:main")]
            ]),
            parse_mode="HTML",
        )
    elif action == "order":
        await callback.message.edit_text(
            "✨ <b>Выберите услугу:</b>",
            reply_markup=services_kb(),
            parse_mode="HTML",
        )
    elif action == "srv":
        srv_key = parts[2]
        await callback.message.edit_text(
            f"<b>{TARIFFS[srv_key]['title']}</b>\nВыберите подходящий тариф:",
            reply_markup=tariffs_kb(srv_key),
            parse_mode="HTML",
        )
    elif action == "tar":
        srv_key, idx = parts[2], int(parts[3])
        tariff_name, price = TARIFFS[srv_key]["options"][idx]
        await state.update_data(
            client_id=uid,
            service_key=srv_key,
            service_type=TARIFFS[srv_key]["title"],
            tariff_name=tariff_name,
            price=price,
        )
        await state.set_state(OrderStates.client_name)
        await callback.message.edit_text(
            f"Выбрано: <b>{TARIFFS[srv_key]['title']}</b> · {tariff_name} (<b>{price} ₽</b>)\n\n"
            "👤 Введите ваше <b>имя</b>:",
            parse_mode="HTML",
        )
    elif action == "edit":
        await state.set_state(OrderStates.client_name)
        await callback.message.edit_text("✏️ Исправим данные. Введите ваше <b>имя</b>:", parse_mode="HTML")
    elif action == "confirm":
        data = await state.get_data()
        if not data.get("phone") or not data.get("address"):
            await callback.answer("Не заполнены обязательные поля", show_alert=True)
            return
        order = create_order(data)
        await state.clear()
        await callback.message.edit_text(
            f"🎉 Заказ <b>{order['order_code']}</b> успешно создан!\n\n{format_order(order)}",
            reply_markup=client_main_kb(is_admin=(role == "admin"), is_executor=(role == "executor")),
            parse_mode="HTML",
        )
        await notify_admins(bot=callback.bot, text=f"🆕 <b>Новый заказ!</b>\n\n{format_order(order)}")
    await callback.answer()


@dp.message(OrderStates.client_name)
async def step_name(message: Message, state: FSMContext):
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
        await message.answer(
            "🚗 Укажите <b>местонахождение автомобиля</b> (корпус, парковка, ориентиры):",
            parse_mode="HTML",
        )
    elif data["service_key"] == "plot_snow":
        await state.set_state(OrderStates.address)
        await message.answer(
            "❄️ Укажите <b>адрес участка</b> (улица, дом/участок, ориентиры):",
            parse_mode="HTML",
        )
    else:
        await state.set_state(OrderStates.address)
        await message.answer(
            "📍 Укажите <b>адрес</b> (корпус, подъезд, этаж, квартира):",
            parse_mode="HTML",
        )


@dp.message(OrderStates.dog_name)
async def step_dog_name(message: Message, state: FSMContext):
    dog_name = (message.text or "").strip()
    if not dog_name:
        await message.answer("Кличка обязательна. Введите кличку собаки:")
        return
    await state.update_data(dog_name=dog_name)
    await state.set_state(OrderStates.address)
    await message.answer("📍 Укажите <b>адрес</b>:", parse_mode="HTML")


@dp.message(OrderStates.address)
async def step_address(message: Message, state: FSMContext):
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
    t = (message.text or "").strip()
    if not t:
        await message.answer(f"Укажите желаемое время (в пределах {WORK_HOURS}):")
        return
    await state.update_data(desired_time=t)
    await state.set_state(OrderStates.comment)
    data = await state.get_data()
    if data["service_key"] == "dog":
        prompt = "📝 Укажите <b>особенности и инструкции по собаке</b> (или «-»):"
    elif data["service_key"] == "snow":
        prompt = "📝 Укажите <b>марку, госномер и детали откапывания</b> (или «-»):"
    elif data["service_key"] == "plot_snow":
        prompt = "📝 Укажите <b>размер участка, куда сгребать снег и прочие детали</b> (или «-»):"
    else:
        prompt = "📝 Добавьте <b>дополнительный комментарий</b> (или «-»):"
    await message.answer(prompt, parse_mode="HTML")


@dp.message(OrderStates.comment)
async def step_comment(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    data = await state.get_data()
    comment = "" if raw == "-" else raw
    if data.get("dog_name"):
        comment = f"Кличка: {data['dog_name']}" + (f"; {comment}" if comment else "")
    await state.update_data(comment=comment)
    await state.set_state(OrderStates.phone)
    await message.answer(
        "📱 Поделитесь номером телефона через кнопку ниже:",
        reply_markup=phone_request_kb(),
    )


@dp.message(OrderStates.phone)
async def step_phone(message: Message, state: FSMContext):
    if message.text == "❌ Отменить оформление":
        await state.clear()
        await message.answer("Оформление отменено.", reply_markup=ReplyKeyboardRemove())
        return
    if not message.contact or not message.contact.phone_number:
        await message.answer(
            "Пожалуйста, нажмите кнопку «📱 Поделиться номером телефона».",
            reply_markup=phone_request_kb(),
        )
        return

    phone = message.contact.phone_number
    upsert_user(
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
        f"💰 <b>Стоимость:</b> <b>{data['price']} ₽</b>\n"
        f"👤 <b>Имя:</b> {data['client_name']}\n"
        f"📱 <b>Телефон:</b> {phone}\n"
        f"📍 <b>Адрес:</b> {data['address']}\n"
        f"🕒 <b>Время:</b> {data['desired_time']}\n"
        f"📝 <b>Комментарий:</b> {data.get('comment') or '—'}"
    )
    await message.answer("✅ Данные получены.", reply_markup=ReplyKeyboardRemove())
    await message.answer(summary, reply_markup=confirm_order_kb(), parse_mode="HTML")


@dp.callback_query(F.data.startswith("a:"))
async def admin_callbacks(callback: CallbackQuery):
    if get_user_role(callback.from_user.id, ADMIN_IDS) != "admin":
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]

    if action == "home":
        await callback.message.edit_text(
            "🛠 <b>ЦС · Панель администратора</b>",
            reply_markup=admin_home_kb(),
            parse_mode="HTML",
        )
    elif action == "orders":
        mode = parts[2]
        if mode == "new":
            orders = list_orders(["Новый"])
        elif mode == "active":
            orders = list_orders(["Принят", "Назначен исполнитель", "В работе"])
        else:
            orders = list_orders(["Выполнен", "Отменён"])

        if not orders:
            await callback.message.edit_text("📭 Заказов пока нет.", reply_markup=admin_home_kb())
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
            await callback.message.edit_text(
                "<b>📋 Список заказов</b>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                parse_mode="HTML",
            )
    elif action == "view":
        oid = int(parts[2])
        o = get_order(oid)
        if not o:
            await callback.answer("Заказ не найден", show_alert=True)
            return
        await callback.message.edit_text(format_order(o), reply_markup=admin_order_actions_kb(oid), parse_mode="HTML")
    elif action == "assign_list":
        oid = int(parts[2])
        executors = list_executors()
        if not executors:
            await callback.answer("Нет исполнителей. Добавьте через /set_executor", show_alert=True)
            return
        rows = [
            [InlineKeyboardButton(text=f"👷 {e['full_name']} ({e['tg_id']})", callback_data=f"a:assign:{oid}:{e['tg_id']}")]
            for e in executors
        ]
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"a:view:{oid}")])
        await callback.message.edit_text("Выберите исполнителя:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action == "assign":
        oid, exec_id = int(parts[2]), int(parts[3])
        order = assign_executor(oid, exec_id)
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
            await callback.message.edit_text(format_order(order), reply_markup=admin_order_actions_kb(oid), parse_mode="HTML")
    elif action == "st":
        oid, status = int(parts[2]), parts[3]
        order = update_order_status(oid, status)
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
            await callback.message.edit_text(format_order(order), reply_markup=admin_order_actions_kb(oid), parse_mode="HTML")
    elif action == "stats":
        s = get_stats()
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
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="a:home")]
            ]),
            parse_mode="HTML",
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("e:"))
async def executor_callbacks(callback: CallbackQuery):
    uid = callback.from_user.id
    if get_user_role(uid, ADMIN_IDS) not in ("executor", "admin"):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]

    if action == "home":
        await callback.message.edit_text(
            "🧰 <b>ЦС · Кабинет исполнителя</b>",
            reply_markup=executor_home_kb(),
            parse_mode="HTML",
        )
    elif action == "orders":
        orders = list_orders(executor_id=uid, limit=15)
        if not orders:
            await callback.message.edit_text("📭 Назначенных заказов пока нет.", reply_markup=executor_home_kb())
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
            await callback.message.edit_text(
                "<b>📋 Мои заказы</b>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                parse_mode="HTML",
            )
    elif action == "view":
        oid = int(parts[2])
        o = get_order(oid)
        if not o or (o["executor_id"] != uid and get_user_role(uid, ADMIN_IDS) != "admin"):
            await callback.answer("Нет доступа к заказу", show_alert=True)
            return
        await callback.message.edit_text(
            format_order(o),
            reply_markup=executor_order_kb(oid, o["status"]),
            parse_mode="HTML",
        )
    elif action in ("acc", "dec", "start", "done"):
        oid = int(parts[2])
        o = get_order(oid)
        if not o or o["executor_id"] != uid:
            await callback.answer("Нет доступа к заказу", show_alert=True)
            return
        if action == "acc":
            order = update_order_status(oid, "Принят")
            await notify_admins(callback.bot, f"✅ Исполнитель {uid} принял заказ {order['order_code']}.")
        elif action == "dec":
            order = update_order_status(oid, "Новый")
            await notify_admins(callback.bot, f"↩️ Исполнитель {uid} отклонил заказ {order['order_code']}.")
        elif action == "start":
            order = update_order_status(oid, "В работе")
            await notify_client_status(callback.bot, order, "исполнитель приступил к работе.")
        else:
            order = update_order_status(oid, "Выполнен")
            await notify_client_status(callback.bot, order, "заказ выполнен.")
            await notify_admins(
                callback.bot,
                f"🏁 Заказ {order['order_code']} выполнен (доля исполнителя: {order['executor_share']} ₽).",
            )
        await callback.message.edit_text(
            format_order(order),
            reply_markup=executor_order_kb(oid, order["status"]),
            parse_mode="HTML",
        )
    elif action == "stats":
        s = get_stats(executor_id=uid)
        text = (
            "💵 <b>Мой заработок и история</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"📦 Всего назначено: <b>{s['total_orders']}</b>\n"
            f"🏁 Выполнено: <b>{s['done_orders']}</b>\n"
            f"❌ Отменено: <b>{s['canceled_orders']}</b>\n"
            f"💰 Мой заработок (65%): <b>{s['my_income']} ₽</b>"
        )
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="e:home")]]
            ),
            parse_mode="HTML",
        )
    await callback.answer()


async def main():
    logging.info("Starting Tsarevo Service bot...")
    init_db()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
