"""Waze Manager - VK Chat Manager (Long Poll, один файл)."""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
from datetime import datetime, timedelta
from typing import Any

from vkbottle.bot import Bot, Message
from vkbottle import Keyboard, KeyboardButtonColor, Text

# ---------- Конфигурация ----------
VK_TOKEN = "ВСТАВЬ_НОВЫЙ_ТОКЕН_СООБЩЕСТВА"
GROUP_ID = 235273986
OWNER_ID = 1113797537

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "waze_db.json")

bot = Bot(token=VK_TOKEN)


# ---------- Хранилище ----------
def _default_db() -> dict[str, Any]:
    return {"chats": {}}


def load_db() -> dict[str, Any]:
    if not os.path.exists(DB_FILE):
        db = _default_db()
        save_db(db)
        return db
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        db = _default_db()
        save_db(db)
        return db


def save_db(db: dict[str, Any]) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def ensure_chat(db: dict[str, Any], peer_id: int) -> dict[str, Any]:
    key = str(peer_id)
    if key not in db["chats"]:
        db["chats"][key] = {
            "active": True,
            "owner": None,
            "welcome": "",
            "pinned": None,
            "roles": {},
            "nicknames": {},
            "bans": {},
            "mutes": {},
            "warns": {},
            "custom_roles": {},
            "cmd_priority": {
                "kick": 30, "ban": 40, "unban": 40,
                "mute": 40, "unmute": 40, "warn": 40,
                "snick": 20, "gnick": 20, "rnick": 20, "nlist": 20,
                "role": 40, "rr": 40, "roles": 20, "admins": 20,
                "pin": 70, "unpin": 70, "welcome": 90, "editcmd": 65,
            },
            "base_roles": {
                "100": "Создатель",
                "90": "Зам.Создателя",
                "60": "Главный Администратор",
                "40": "Администратор",
                "20": "Модератор",
                "0": "Пользователь",
            },
        }
    return db["chats"][key]


def user_priority(chat: dict[str, Any], user_id: int) -> int:
    return int(chat["roles"].get(str(user_id), 0))


def has_priority(chat: dict[str, Any], user_id: int, cmd: str) -> bool:
    required = int(chat["cmd_priority"].get(cmd, 0))
    return user_priority(chat, user_id) >= required


# ---------- Парсер аргументов ----------
ID_RE = re.compile(r"^id(\d+)$", re.IGNORECASE)
LINK_ID_RE = re.compile(r"vk\.com/id(\d+)")
LINK_NICK_RE = re.compile(r"vk\.com/([a-zA-Z0-9_.]+)")


async def parse_target(text: str) -> int | None:
    """Получить user_id из упоминания, ссылки, числа или ответа."""
    if not text:
        return None
    text = text.strip()

    m = re.search(r"\[id(\d+)\|", text)
    if m:
        return int(m.group(1))

    m = LINK_ID_RE.search(text)
    if m:
        return int(m.group(1))

    m = LINK_NICK_RE.search(text)
    if m:
        nick = m.group(1)
        try:
            users = await bot.api.users.get(user_ids=nick)
            if users:
                return users[0].id
        except Exception:
            return None

    m = ID_RE.match(text)
    if m:
        return int(m.group(1))

    if text.isdigit():
        return int(text)

    return None

@bot.on.message(text=["/start", "начать", "/начать"])
async def cmd_start(message: Message) -> None:
    if message.from_id == OWNER_ID:
        db = load_db()
        chat = ensure_chat(db, message.peer_id)
        chat["active"] = True
        chat["owner"] = message.from_id
        chat["roles"][str(message.from_id)] = 100
        save_db(db)
        await message.answer("Waze Manager активирован. Владельцу выдана роль 100.")
        return

    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    chat["active"] = True
    save_db(db)
    await message.answer("Waze Manager активирован. Используйте /help.")


@bot.on.message(text=["/help", "help", "/помощь", "помощь"])
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Команды Waze Manager:\n"
        "/start - активировать бота\n"
        "/id - узнать свой ID\n"
        "/kick @id - кикнуть\n"
        "/ban @id дни причина - забанить\n"
        "/unban @id - разбанить\n"
        "/mute @id минуты причина - замутить\n"
        "/unmute @id - размутить\n"
        "/warn @id причина - предупреждение\n"
        "/snick @id ник - установить ник\n"
        "/gnick @id - показать ник\n"
        "/rnick @id - удалить ник\n"
        "/nlist - список ников\n"
        "/role @id приоритет - выдать роль\n"
        "/rr @id - снять роль\n"
        "/roles - список ролей\n"
        "/admins - список администраторов\n"
        "/pin - закрепить (reply)\n"
        "/unpin - открепить\n"
        "/welcome текст - приветствие\n"
        "/editcmd команда приоритет - изменить приоритет"
    )


@bot.on.message(text=["/id", "id", "/айди", "айди"])
async def cmd_id(message: Message) -> None:
    await message.answer(f"Ваш ID: {message.from_id}\nЧат: {message.peer_id}")


@bot.on.message(text=["/kick <args>", "/кик <args>", "/kick", "/кик"])
async def cmd_kick(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "kick"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Укажите пользователя: /kick @id")
        return

    if user_priority(chat, message.from_id) < user_priority(chat, target_id):
        await message.answer("Нельзя кикнуть пользователя с ролью выше вашей.")
        return

    try:
        await bot.api.messages.remove_chat_user(
            chat_id=message.peer_id - 2000000000,
            user_id=target_id,
        )
    except Exception as exc:
        await message.answer(f"Ошибка кика: {exc}")
        return

    chat["roles"].pop(str(target_id), None)
    chat["nicknames"].pop(str(target_id), None)
    save_db(db)
    await message.answer(f"Пользователь @id{target_id} исключён.")


@bot.on.message(text=["/ban <args>", "/бан <args>", "/ban", "/бан"])
async def cmd_ban(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "ban"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Формат: /ban @id [дни] [причина]")
        return

    if user_priority(chat, message.from_id) < user_priority(chat, target_id):
        await message.answer("Нельзя забанить пользователя с ролью выше вашей.")
        return

    rest = parts[1:] if parts and (await parse_target(parts[0])) else parts
    days = None
    reason_parts: list[str] = []
    for token in rest:
        if days is None and token.lstrip("-").isdigit():
            days = int(token)
            continue
        reason_parts.append(token)

    reason = " ".join(reason_parts).strip() or "не указана"
    until = None
    if days is None or days != -1:
        until = (datetime.now() + timedelta(days=days if days is not None else 0)).isoformat()

    chat["bans"][str(target_id)] = {"until": until, "reason": reason}
    save_db(db)

    try:
        await bot.api.messages.remove_chat_user(
            chat_id=message.peer_id - 2000000000,
            user_id=target_id,
        )
    except Exception:
        pass

    until_text = "навсегда" if until is None else f"до {until[:16].replace('T', ' ')}"
    await message.answer(f"@id{target_id} забанен ({until_text}). Причина: {reason}")


@bot.on.message(text=["/unban <args>", "/унбан <args>", "/unban", "/унбан"])
async def cmd_unban(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "unban"):
        return

    target_id = await resolve_target(message, args.split())
    if not target_id:
        await message.answer("Формат: /unban @id")
        return

    if str(target_id) not in chat["bans"]:
        await message.answer("Пользователь не в бане.")
        return

    chat["bans"].pop(str(target_id), None)
    save_db(db)
    await message.answer(f"@id{target_id} разбанен.")


@bot.on.message(text=["/mute <args>", "/мут <args>", "/mute", "/мут"])
async def cmd_mute(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "mute"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Формат: /mute @id <минуты> [причина]")
        return

    rest = parts[1:] if parts and (await parse_target(parts[0])) else parts
    if not rest or not rest[0].isdigit():
        await message.answer("Укажите минуты: /mute @id 10 причина")
        return

    minutes = int(rest[0])
    reason = " ".join(rest[1:]).strip() or "не указана"

    until = (datetime.now() + timedelta(minutes=minutes)).isoformat()
    chat["mutes"][str(target_id)] = {"until": until, "reason": reason}
    save_db(db)

    try:
        await bot.api.messages.change_conversation_member_restrictions(
            peer_id=message.peer_id,
            member_ids=target_id,
            for_=minutes * 60,
            action="ro",
        )
    except Exception:
        pass

    await message.answer(f"@id{target_id} замучен на {minutes} мин. Причина: {reason}")


@bot.on.message(text=["/unmute <args>", "/унмут <args>", "/unmute", "/унмут"])
async def cmd_unmute(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "unmute"):
        return

    target_id = await resolve_target(message, args.split())
    if not target_id:
        await message.answer("Формат: /unmute @id")
        return

    chat["mutes"].pop(str(target_id), None)
    save_db(db)
    try:
        await bot.api.messages.change_conversation_member_restrictions(
            peer_id=message.peer_id,
            member_ids=target_id,
            for_=0,
            action="rw",
        )
    except Exception:
        pass

    await message.answer(f"@id{target_id} размучен.")


@bot.on.message(text=["/warn <args>", "/варн <args>", "/warn", "/варн"])
async def cmd_warn(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "warn"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Формат: /warn @id [причина]")
        return

    reason = " ".join(parts[1:]).strip() or "не указана"
    count = int(chat["warns"].get(str(target_id), 0)) + 1
    chat["warns"][str(target_id)] = count
    save_db(db)

    if count >= 3:
        chat["warns"].pop(str(target_id), None)
        save_db(db)
        try:
            await bot.api.messages.remove_chat_user(
                chat_id=message.peer_id - 2000000000,
                user_id=target_id,
            )
        except Exception:
            pass
        await message.answer(f"@id{target_id} получил 3/3 и исключён. Причина: {reason}")
    else:
        await message.answer(f"@id{target_id} предупреждение {count}/3. Причина: {reason}")


@bot.on.message(text=["/snick <args>", "/сник <args>", "/snick", "/сник"])
async def cmd_snick(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "snick"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Формат: /snick @id Ник")
        return

    nick = " ".join(parts[1:]).strip()
    if not nick:
        await message.answer("Укажите ник.")
        return

    chat["nicknames"][str(target_id)] = nick[:100]
    save_db(db)
    await message.answer(f"@id{target_id} установлен ник: {nick[:100]}")


@bot.on.message(text=["/gnick <args>", "/гник <args>", "/gnick", "/гник"])
async def cmd_gnick(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "gnick"):
        return

    target_id = await resolve_target(message, args.split())
    if not target_id:
        await message.answer("Формат: /gnick @id")
        return

    nick = chat["nicknames"].get(str(target_id))
    await message.answer(f"@id{target_id}: {nick}" if nick else "Ник не установлен.")


@bot.on.message(text=["/rnick <args>", "/рник <args>", "/rnick", "/рник"])
async def cmd_rnick(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "rnick"):
        return

    target_id = await resolve_target(message, args.split())
    if not target_id:
        await message.answer("Формат: /rnick @id")
        return

    if str(target_id) not in chat["nicknames"]:
        await message.answer("У пользователя нет ника.")
        return

    chat["nicknames"].pop(str(target_id), None)
    save_db(db)
    await message.answer(f"Ник @id{target_id} удалён.")


@bot.on.message(text=["/nlist", "нлист", "/нлист", "nicklist"])
async def cmd_nlist(message: Message) -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "nlist"):
        return

    if not chat["nicknames"]:
        await message.answer("Никнеймов нет.")
        return

    lines = [f"@id{uid}: {nick}" for uid, nick in chat["nicknames"].items()]
    await message.answer("Никнеймы:\n" + "\n".join(lines))


@bot.on.message(text=["/role <args>", "/роль <args>", "/role", "/роль"])
async def cmd_role(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "role"):
        return

    parts = args.split()
    target_id = await resolve_target(message, parts)
    if not target_id:
        await message.answer("Формат: /role @id приоритет")
        return

    rest = parts[1:] if parts and (await parse_target(parts[0])) else parts
    if not rest or not rest[0].lstrip("-").isdigit():
        await message.answer("Укажите приоритет числом.")
        return

    priority = int(rest[0])
    if priority > user_priority(chat, message.from_id):
        await message.answer("Нельзя выдать роль выше своей.")
        return

    if str(priority) not in chat["base_roles"] and str(priority) not in chat["custom_roles"]:
        await message.answer("Такой роли нет. Создайте её через /addrole.")
        return

    chat["roles"][str(target_id)] = priority
    save_db(db)
    await message.answer(f"@id{target_id} получил роль {priority}.")


@bot.on.message(text=["/rr <args>", "/снятьроль <args>", "/rr", "/снятьроль"])
async def cmd_rr(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "rr"):
        return

    target_id = await resolve_target(message, args.split())
    if not target_id:
        await message.answer("Формат: /rr @id")
        return

    if user_priority(chat, message.from_id) < user_priority(chat, target_id):
        await message.answer("Нельзя снять роль у пользователя выше вас.")
        return

    chat["roles"].pop(str(target_id), None)
    save_db(db)
    await message.answer(f"Роль @id{target_id} снята.")


@bot.on.message(text=["/roles", "роли", "/роли", "rolelist"])
async def cmd_roles(message: Message) -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "roles"):
        return

    lines = ["Роли:"]
    all_roles = {**chat["base_roles"], **chat["custom_roles"]}
    for p, name in sorted(all_roles.items(), key=lambda x: int(x[0]), reverse=True):
        lines.append(f"- {p}: {name}")
    await message.answer("\n".join(lines))


@bot.on.message(text=["/admins", "админы", "/админы", "staff"])
async def cmd_admins(message: Message) -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "admins"):
        return

    if not chat["roles"]:
        await message.answer("Администраторов нет.")
        return

    lines = ["Администраторы:"]
    for uid, p in sorted(chat["roles"].items(), key=lambda x: int(x[1]), reverse=True):
        lines.append(f"- @id{uid}: {p}")
    await message.answer("\n".join(lines))


@bot.on.message(text=["/pin <text>", "/pin", "/закрепить <text>", "/закрепить"])
async def cmd_pin(message: Message, text: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "pin"):
        return

    if message.reply_message:
        cmid = message.reply_message.conversation_message_id
    elif text:
        sent = await bot.api.messages.send(peer_id=message.peer_id, message=text, random_id=random.randint(-100000, 100000))
        cmid = sent[0].conversation_message_id if isinstance(sent, list) else sent.conversation_message_id
    else:
        await message.answer("Ответьте на сообщение или укажите текст.")
        return

    try:
        await bot.api.messages.pin(peer_id=message.peer_id, conversation_message_id=cmid)
    except Exception as exc:
        await message.answer(f"Ошибка закрепления: {exc}")
        return

    chat["pinned"] = cmid
    save_db(db)
    await message.answer("Сообщение закреплено.")


@bot.on.message(text=["/unpin", "открепить", "/открепить"])
async def cmd_unpin(message: Message) -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "unpin"):
        return

    if message.reply_message:
        cmid = message.reply_message.conversation_message_id
    elif chat.get("pinned"):
        cmid = chat["pinned"]
    else:
        await message.answer("Нет закреплённого сообщения.")
        return

    try:
        await bot.api.messages.unpin(peer_id=message.peer_id, conversation_message_id=cmid)
    except Exception as exc:
        await message.answer(f"Ошибка открепления: {exc}")
        return

    chat["pinned"] = None
    save_db(db)
    await message.answer("Сообщение откреплено.")


@bot.on.message(text=["/welcome <text>", "/welcome", "/приветствие <text>", "/приветствие"])
async def cmd_welcome(message: Message, text: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "welcome"):
        return

    if text.strip() == "del":
        chat["welcome"] = ""
        save_db(db)
        await message.answer("Приветствие удалено.")
        return

    if not text:
        await message.answer(f"Текущее приветствие:\n{chat['welcome'] or '—'}")
        return

    chat["welcome"] = text
    save_db(db)
    await message.answer("Приветствие установлено.")


@bot.on.message(text=["/editcmd <args>", "/editcmd"])
async def cmd_editcmd(message: Message, args: str = "") -> None:
    db = load_db()
    chat = ensure_chat(db, message.peer_id)
    if not has_priority(chat, message.from_id, "editcmd"):
        return

    parts = args.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Формат: /editcmd <команда> <приоритет>")
        return

    cmd = parts[0].lstrip("/").lower()
    if cmd not in chat["cmd_priority"]:
        await message.answer("Команда не найдена.")
        return

    chat["cmd_priority"][cmd] = int(parts[1])
    save_db(db)
    await message.answer(f"Приоритет команды {cmd} изменён на {parts[1]}.")

@bot.on.raw_event("message_new")
async def on_event(event: dict[str, Any]) -> None:
    """Обработка приглашения в чат (приветствие)."""
    obj = event.get("object") or {}
    message = obj.get("message") or {}
    action = message.get("action") or {}

    if action.get("type") in ("chat_invite_user", "chat_invite_user_by_link"):
        peer_id = message.get("peer_id")
        member_id = action.get("member_id")

        db = load_db()
        chat = ensure_chat(db, peer_id)

        if member_id == -int(event.get("group_id", 0)):
            save_db(db)
            await bot.api.messages.send(
                peer_id=peer_id,
                message="Waze Manager подключён. Напишите /start.",
                random_id=0,
            )
            return

        ban = chat["bans"].get(str(member_id))
        if ban:
            until = ban.get("until")
            if until is None or until > now_iso():
                try:
                    await bot.api.messages.remove_chat_user(
                        chat_id=peer_id - 2000000000,
                        user_id=member_id,
                    )
                except Exception:
                    pass
                save_db(db)
                return

        if chat["welcome"]:
            try:
                users = await bot.api.users.get(user_ids=member_id)
                if users:
                    u = users[0]
                    welcome = chat["welcome"]
                    welcome = welcome.replace("[name]", f"{u.first_name} {u.last_name}")
                    welcome = welcome.replace("[id]", str(u.id))
                    await bot.api.messages.send(peer_id=peer_id, message=welcome, random_id=0)
            except Exception:
                pass

        save_db(db)


if __name__ == "__main__":
    bot.run_forever()