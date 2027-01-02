import sqlite3
import time
from typing import Any
from config import COMPANY_SHARE, DB_PATH, DECLINE_COOLDOWN_SECONDS, EXECUTOR_SHARE, INITIAL_EXECUTORS


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                tg_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                phone TEXT,
                role TEXT NOT NULL DEFAULT 'client',
                order_cooldown_until INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS banned_users (
                tg_id INTEGER PRIMARY KEY,
                username TEXT,
                reason TEXT NOT NULL DEFAULT '',
                banned_by INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_code TEXT UNIQUE NOT NULL,
                client_id INTEGER NOT NULL,
                username TEXT,
                full_name TEXT NOT NULL,
                message TEXT NOT NULL,
                admin_reply TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Открыт',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT UNIQUE NOT NULL,
                client_id INTEGER NOT NULL,
                executor_id INTEGER,
                client_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                service_type TEXT NOT NULL,
                tariff_name TEXT NOT NULL,
                price INTEGER NOT NULL,
                company_share REAL NOT NULL,
                executor_share REAL NOT NULL,
                address TEXT NOT NULL,
                desired_time TEXT NOT NULL,
                comment TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Новый',
                declined_until INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (client_id) REFERENCES users(tg_id),
                FOREIGN KEY (executor_id) REFERENCES users(tg_id)
            );
            """
        )
        user_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "order_cooldown_until" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN order_cooldown_until INTEGER NOT NULL DEFAULT 0")

        order_cols = {r["name"] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        if "declined_until" not in order_cols:
            conn.execute("ALTER TABLE orders ADD COLUMN declined_until INTEGER NOT NULL DEFAULT 0")

        for exec_id, name in INITIAL_EXECUTORS:
            conn.execute(
                """
                INSERT INTO users (tg_id, full_name, role)
                VALUES (?, ?, 'executor')
                ON CONFLICT(tg_id) DO UPDATE SET role='executor', full_name=excluded.full_name
                """,
                (exec_id, name),
            )


def create_ticket(client_id: int, username: str | None, full_name: str, text: str) -> dict[str, Any]:
    clean_username = (username or "").lstrip("@") or None
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO support_tickets (ticket_code, client_id, username, full_name, message, status)
            VALUES ('TEMP', ?, ?, ?, ?, 'Открыт')
            """,
            (client_id, clean_username, full_name, text.strip()),
        )
        ticket_id = cur.lastrowid
        ticket_code = f"ТК-{ticket_id:06d}"
        conn.execute("UPDATE support_tickets SET ticket_code = ? WHERE id = ?", (ticket_code, ticket_id))
        row = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
        return dict(row)


def get_ticket(ticket_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)).fetchone()
        return dict(row) if row else None


def list_tickets(status: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    sql = "SELECT * FROM support_tickets"
    params: list[Any] = []
    if status:
        sql += " WHERE status = ?"
        params.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def set_ticket_status(ticket_id: int, status: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE support_tickets SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, ticket_id),
        )
    return get_ticket(ticket_id)


def reply_ticket(ticket_id: int, reply_text: str, reopen: bool = False) -> dict[str, Any] | None:
    status_sql = "status = 'Открыт'," if reopen else ""
    with get_conn() as conn:
        conn.execute(
            f"""
            UPDATE support_tickets
            SET admin_reply = ?, {status_sql} updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (reply_text.strip(), ticket_id),
        )
    return get_ticket(ticket_id)


def upsert_user(
    tg_id: int,
    username: str | None,
    full_name: str,
    phone: str | None = None,
    admin_ids: set[int] | None = None,
) -> None:
    admin_ids = admin_ids or set()
    clean_username = (username or "").lstrip("@").lower() or None
    with get_conn() as conn:
        row = conn.execute("SELECT role, phone FROM users WHERE tg_id = ?", (tg_id,)).fetchone()
        role = "admin" if tg_id in admin_ids else (row["role"] if row else "client")
        final_phone = phone or (row["phone"] if row else None)
        conn.execute(
            """
            INSERT INTO users (tg_id, username, full_name, phone, role)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(tg_id) DO UPDATE SET
                username=COALESCE(excluded.username, users.username),
                full_name=COALESCE(excluded.full_name, users.full_name),
                phone=COALESCE(excluded.phone, users.phone),
                role=excluded.role
            """,
            (tg_id, clean_username, full_name, final_phone, role),
        )


def get_user_role(tg_id: int, admin_ids: set[int]) -> str:
    if tg_id in admin_ids:
        return "admin"
    with get_conn() as conn:
        row = conn.execute("SELECT role FROM users WHERE tg_id = ?", (tg_id,)).fetchone()
        return row["role"] if row else "client"


def set_user_role(tg_id: int, role: str, full_name: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (tg_id, full_name, role)
            VALUES (?, ?, ?)
            ON CONFLICT(tg_id) DO UPDATE SET
                role=excluded.role,
                full_name=COALESCE(excluded.full_name, users.full_name)
            """,
            (tg_id, full_name or f"User {tg_id}", role),
        )


def set_user_order_cooldown(tg_id: int, seconds: int) -> None:
    until = int(time.time()) + max(0, int(seconds)) if seconds > 0 else 0
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (tg_id, full_name, role, order_cooldown_until)
            VALUES (?, ?, 'client', ?)
            ON CONFLICT(tg_id) DO UPDATE SET order_cooldown_until=excluded.order_cooldown_until
            """,
            (tg_id, f"User {tg_id}", until),
        )


def clear_user_order_cooldown(tg_id: int) -> None:
    set_user_order_cooldown(tg_id, 0)


def get_user_order_cooldown_left(tg_id: int, admin_ids: set[int] | None = None) -> int:
    if admin_ids and tg_id in admin_ids:
        return 0
    with get_conn() as conn:
        row = conn.execute("SELECT order_cooldown_until FROM users WHERE tg_id = ?", (tg_id,)).fetchone()
    if not row:
        return 0
    return max(0, int(row["order_cooldown_until"] or 0) - int(time.time()))


def find_user_by_target(target: str) -> dict[str, Any] | None:
    raw = target.strip()
    if not raw:
        return None
    with get_conn() as conn:
        if raw.isdigit():
            tg_id = int(raw)
            row = conn.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,)).fetchone()
            if row:
                return dict(row)
            ban_row = conn.execute("SELECT * FROM banned_users WHERE tg_id = ?", (tg_id,)).fetchone()
            return dict(ban_row) if ban_row else None

        username = raw.lstrip("@").lower()
        row = conn.execute("SELECT * FROM users WHERE LOWER(username) = ?", (username,)).fetchone()
        if row:
            return dict(row)
        ban_row = conn.execute("SELECT * FROM banned_users WHERE LOWER(username) = ?", (username,)).fetchone()
        return dict(ban_row) if ban_row else None


def is_user_banned(tg_id: int, username: str | None = None) -> bool:
    clean_username = (username or "").lstrip("@").lower()
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM banned_users WHERE tg_id = ?", (tg_id,)).fetchone():
            return True
        if clean_username and conn.execute(
            "SELECT 1 FROM banned_users WHERE LOWER(username) = ?", (clean_username,)
        ).fetchone():
            return True
    return False


def ban_user(target: str, banned_by: int, reason: str = "") -> dict[str, Any]:
    raw = target.strip()
    found = find_user_by_target(raw)
    if raw.isdigit():
        tg_id = int(raw)
        username = found.get("username") if found else None
    else:
        username = raw.lstrip("@").lower()
        tg_id = int(found["tg_id"]) if found and found.get("tg_id") else -abs(hash(username) % 10**9)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO banned_users (tg_id, username, reason, banned_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(tg_id) DO UPDATE SET
                username=COALESCE(excluded.username, banned_users.username),
                reason=excluded.reason,
                banned_by=excluded.banned_by
            """,
            (tg_id, username, reason.strip(), banned_by),
        )
        row = conn.execute("SELECT * FROM banned_users WHERE tg_id = ?", (tg_id,)).fetchone()
        return dict(row)


def unban_user(target: str) -> bool:
    raw = target.strip()
    with get_conn() as conn:
        if raw.isdigit():
            cur = conn.execute("DELETE FROM banned_users WHERE tg_id = ?", (int(raw),))
            return cur.rowcount > 0
        username = raw.lstrip("@").lower()
        cur = conn.execute("DELETE FROM banned_users WHERE LOWER(username) = ?", (username,))
        if cur.rowcount > 0:
            return True
        found = find_user_by_target(username)
        if found and found.get("tg_id"):
            cur = conn.execute("DELETE FROM banned_users WHERE tg_id = ?", (int(found["tg_id"]),))
            return cur.rowcount > 0
        return False


def list_banned_users(limit: int = 20) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM banned_users ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def list_executors() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM users WHERE role = 'executor' ORDER BY full_name").fetchall()
        return [dict(r) for r in rows]


def create_order(data: dict[str, Any], cooldown_seconds: int = DECLINE_COOLDOWN_SECONDS) -> dict[str, Any]:
    price = int(data["price"])
    client_id = int(data["client_id"])
    company_share = round(price * COMPANY_SHARE, 2)
    executor_share = round(price * EXECUTOR_SHARE, 2)

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO orders (
                order_code, client_id, client_name, phone, service_type, tariff_name,
                price, company_share, executor_share, address, desired_time, comment, status
            ) VALUES ('TEMP', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Новый')
            """,
            (
                client_id,
                data["client_name"],
                data["phone"],
                data["service_type"],
                data["tariff_name"],
                price,
                company_share,
                executor_share,
                data["address"],
                data["desired_time"],
                data.get("comment", ""),
            ),
        )
        order_id = cur.lastrowid
        order_code = f"ЦС-{order_id:06d}"
        conn.execute("UPDATE orders SET order_code = ? WHERE id = ?", (order_code, order_id))
        if cooldown_seconds > 0:
            until = int(time.time()) + int(cooldown_seconds)
            conn.execute(
                """
                INSERT INTO users (tg_id, full_name, role, order_cooldown_until)
                VALUES (?, ?, 'client', ?)
                ON CONFLICT(tg_id) DO UPDATE SET
                    order_cooldown_until = MAX(users.order_cooldown_until, excluded.order_cooldown_until)
                """,
                (client_id, data["client_name"], until),
            )
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row)


def get_order(order_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row) if row else None


def list_orders(
    statuses: list[str] | None = None,
    executor_id: int | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM orders WHERE 1=1"
    params: list[Any] = []
    if statuses:
        placeholders = ",".join("?" for _ in statuses)
        sql += f" AND status IN ({placeholders})"
        params.extend(statuses)
    if executor_id is not None:
        sql += " AND executor_id = ?"
        params.append(executor_id)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def update_order_status(order_id: int, status: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE orders SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, order_id),
        )
    return get_order(order_id)


def set_order_cooldown(order_id: int, seconds: int, reset_executor: bool = False) -> dict[str, Any] | None:
    until = int(time.time()) + max(0, int(seconds)) if seconds > 0 else 0
    with get_conn() as conn:
        if reset_executor:
            conn.execute(
                """
                UPDATE orders
                SET executor_id = NULL, status = 'Новый', declined_until = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (until, order_id),
            )
        else:
            conn.execute(
                """
                UPDATE orders
                SET declined_until = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (until, order_id),
            )
    return get_order(order_id)


def clear_order_cooldown(order_id: int) -> dict[str, Any] | None:
    return set_order_cooldown(order_id, 0, reset_executor=False)


def get_order_cooldown_left(order_id: int) -> int:
    order = get_order(order_id)
    if not order:
        return 0
    return max(0, int(order.get("declined_until") or 0) - int(time.time()))


def assign_executor(order_id: int, executor_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE orders
            SET executor_id = ?, status = 'Назначен исполнитель', updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (executor_id, order_id),
        )
    return get_order(order_id)


def get_stats(executor_id: int | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        if executor_id is None:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_orders,
                    SUM(CASE WHEN status = 'Выполнен' THEN 1 ELSE 0 END) AS done_orders,
                    SUM(CASE WHEN status = 'Отменён' THEN 1 ELSE 0 END) AS canceled_orders,
                    COALESCE(SUM(CASE WHEN status = 'Выполнен' THEN price ELSE 0 END), 0) AS revenue,
                    COALESCE(SUM(CASE WHEN status = 'Выполнен' THEN company_share ELSE 0 END), 0) AS company_income,
                    COALESCE(SUM(CASE WHEN status = 'Выполнен' THEN executor_share ELSE 0 END), 0) AS executors_income
                FROM orders
                """
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_orders,
                    SUM(CASE WHEN status = 'Выполнен' THEN 1 ELSE 0 END) AS done_orders,
                    SUM(CASE WHEN status = 'Отменён' THEN 1 ELSE 0 END) AS canceled_orders,
                    COALESCE(SUM(CASE WHEN status = 'Выполнен' THEN executor_share ELSE 0 END), 0) AS my_income
                FROM orders
                WHERE executor_id = ?
                """,
                (executor_id,),
            ).fetchone()
        data = dict(row) if row else {}
        for k in ("total_orders", "done_orders", "canceled_orders"):
            data[k] = int(data.get(k) or 0)
        for k in ("revenue", "company_income", "executors_income", "my_income"):
            if k in data:
                data[k] = round(float(data.get(k) or 0), 2)
        return data
