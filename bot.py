import telebot
import json
import os
import threading
import time
import requests
from datetime import datetime
from telebot import types

# --- БАПТАУ ---
API_TOKEN = '7876953157:AAE2NMqruIb2CxfHQnDyAoCZK1BW3HM267c'
GROQ_API_KEY = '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'
GROQ_MODEL = 'llama3-8b-8192'

bot = telebot.TeleBot(API_TOKEN)
DATA_FILE = 'health_pro_data.json'

ai_mode_users = set()

# --- GROQ AI ---
def ask_groq(user_message: str, mode: str = "question") -> str:
    if mode == "tip":
        system_prompt = (
            "Сен — денсаулық бойынша AI кеңесшісісің. "
            "Қазақ тілінде бір ғана пайдалы денсаулық кеңесін бер. "
            "Кеңес нақты, қысқа (2-3 сөйлем) және практикалық болсын. "
            "Тамақтану, ұйқы, жаттығу, су ішу, стресс, витаминдер тақырыптарынан бер. "
            "Тек кеңестің өзін жаз, басқа ештеңе қоспа."
        )
        user_msg = "Маған бір пайдалы денсаулық кеңесін бер."
    else:
        system_prompt = (
            "Сен — Health Pro денсаулық ботының AI көмекшісісің. "
            "Қазақ тілінде жауап бер. "
            "Денсаулыққа қатысты сұрақтарға нақты, пайдалы жауап бер. "
            "Маңызды жағдайларда дәрігерге жүгінуді ескерт. "
            "Жауабың түсінікті және қысқа болсын."
        )
        user_msg = user_message

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg}
        ],
        "temperature": 0.9,
        "max_tokens": 512
    }
    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers,
            json=payload,
            timeout=30
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except requests.exceptions.Timeout:
        return "⏳ Сервер баяу жауап берді. Кейінірек қайталап көріңіз."
    except requests.exceptions.HTTPError:
        return "❌ Groq API кілті қате немесе лимит толды."
    except Exception as e:
        return f"❌ Қате: {e}"

# --- ДЕРЕКТЕРМЕН ЖҰМЫС ---
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"users": {}, "logs": {}}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

db = load_data()

# --- УАҚЫТТЫ ТЕКСЕРУ ---
def scheduler():
    while True:
        now = datetime.now().strftime("%H:%M")
        changed = False
        for chat_id, user_info in db["users"].items():
            for med_name, info in user_info.get("meds", {}).items():
                # Поддержка нескольких времён приёма (times — список)
                times = info.get("times", [info.get("time")] if info.get("time") else [])
                notified_times = info.get("notified_times", {})

                for t in times:
                    if t == now and not notified_times.get(t, False):
                        markup = types.InlineKeyboardMarkup()
                        btn = types.InlineKeyboardButton("✅ Іштім", callback_data=f"done_{med_name}")
                        markup.add(btn)
                        text = (
                            f"🔔 *УАҚЫТ БОЛДЫ!*\n\n"
                            f"💊 Дәрі: *{med_name}*\n"
                            f"⏰ Уақыт: *{t}*\n"
                            f"📦 Қалды: *{info['count']} таб.*"
                        )
                        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)
                        notified_times[t] = True
                        changed = True

                info["notified_times"] = notified_times

        if now == "00:00":
            for uid in db["users"]:
                for m in db["users"][uid].get("meds", {}):
                    db["users"][uid]["meds"][m]["notified_times"] = {}
            changed = True

        if changed:
            save_data(db)
        time.sleep(30)

# --- БАТЫРМАЛАР ---
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("➕ Дәрі қосу", "📋 Тізім")
    markup.add("😊 Көңіл-күй", "💡 Пайдалы кеңес")
    return markup

# --- START ---
@bot.message_handler(commands=['start'])
def start(message):
    uid = str(message.chat.id)
    if uid not in db["users"]:
        db["users"][uid] = {"meds": {}, "mood": []}
    save_data(db)
    bot.send_message(
        message.chat.id,
        "🌟 *Health Pro* ботына қош келдіңіз!\n\n"
        "💡 *Пайдалы кеңес* — AI өзі кеңес береді және сұрақтарға жауап береді.",
        reply_markup=main_menu(),
        parse_mode="Markdown"
    )

@bot.message_handler(commands=['help'])
def help_command(message):
    bot.send_message(message.chat.id,
        "❓ *Көмек:*\n\n"
        "➕ *Дәрі қосу* — дәрі қосу\n"
        "📋 *Тізім* — дәрілер тізімі\n"
        "😊 *Көңіл-күй* — күй белгілеу\n"
        "💡 *Пайдалы кеңес* — AI кеңес + сұрақ-жауап\n\n"
        "⚠️ Ескерту келгенде 'Іштім' басыңыз.",
        parse_mode="Markdown"
    )

# --- ПАЙДАЛЫ КЕҢЕС (тек AI) ---
@bot.message_handler(func=lambda m: m.text == "💡 Пайдалы кеңес")
def send_tip(message):
    uid = str(message.chat.id)
    ai_mode_users.add(uid)
    loading_msg = bot.send_message(message.chat.id, "🤔 AI кеңес дайындап жатыр...")

    def process():
        tip = ask_groq("", mode="tip")
        try:
            bot.delete_message(message.chat.id, loading_msg.message_id)
        except:
            pass
        bot.send_message(
            message.chat.id,
            f"💡 *AI Кеңесі:*\n\n{tip}\n\n"
            f"🤖 _Денсаулыққа қатысты сұрағыңыз болса жазыңыз!_",
            parse_mode="Markdown"
        )

    threading.Thread(target=process, daemon=True).start()

# --- AI СҰРАҚТАРДЫ ӨҢДЕУ ---
MENU_BUTTONS = {"➕ Дәрі қосу", "📋 Тізім", "😊 Көңіл-күй", "💡 Пайдалы кеңес"}

@bot.message_handler(func=lambda m: str(m.chat.id) in ai_mode_users)
def handle_ai_question(message):
    uid = str(message.chat.id)
    if message.text in MENU_BUTTONS:
        ai_mode_users.discard(uid)
        handlers = {
            "➕ Дәрі қосу": add_step1,
            "📋 Тізім": list_meds,
            "😊 Көңіл-күй": mood_start,
            "💡 Пайдалы кеңес": send_tip,
        }
        handlers[message.text](message)
        return

    loading_msg = bot.send_message(message.chat.id, "🤔 AI жауап дайындап жатыр...")

    def process():
        answer = ask_groq(message.text, mode="question")
        try:
            bot.delete_message(message.chat.id, loading_msg.message_id)
        except:
            pass
        bot.send_message(
            message.chat.id,
            f"🤖 *AI жауабы:*\n\n{answer}\n\n_Келесі сұрағыңызды жазыңыз._",
            parse_mode="Markdown"
        )

    threading.Thread(target=process, daemon=True).start()

# --- ДӘРІ ҚОСУ ---
@bot.message_handler(func=lambda m: m.text == "➕ Дәрі қосу")
def add_step1(message):
    ai_mode_users.discard(str(message.chat.id))
    msg = bot.send_message(message.chat.id, "💊 Дәрінің атын жазыңыз:")
    bot.register_next_step_handler(msg, add_step2)

def add_step2(message):
    name = message.text
    msg = bot.send_message(message.chat.id, "🔢 Қорапта қанша таблетка бар?")
    bot.register_next_step_handler(msg, add_step3, name)

def add_step3(message, name):
    try:
        count = int(message.text)
        msg = bot.send_message(message.chat.id, "⏰ Ішу уақыты (мысалы, 08:00):")
        bot.register_next_step_handler(msg, add_step4, name, count)
    except ValueError:
        msg = bot.send_message(message.chat.id, "❌ Тек сан жазыңыз:")
        bot.register_next_step_handler(msg, add_step3, name)

def add_step4(message, name, count):
    uid = str(message.chat.id)
    time_val = message.text.strip()
    db["users"][uid]["meds"][name] = {
        "count": count,
        "times": [time_val],   # список времён
        "notified_times": {}
    }
    save_data(db)
    bot.send_message(message.chat.id, f"✅ *{name}* сәтті қосылды!", reply_markup=main_menu(), parse_mode="Markdown")

# --- DONE CALLBACK ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('done_'))
def handle_done(call):
    med_name = call.data.replace('done_', '', 1)
    uid = str(call.message.chat.id)
    if med_name in db["users"][uid]["meds"]:
        db["users"][uid]["meds"][med_name]["count"] -= 1
        count = db["users"][uid]["meds"][med_name]["count"]
        bot.answer_callback_query(call.id, "Ас болсын! Сақталды.")
        bot.edit_message_text(
            f"✅ Дәрі қабылданды: *{med_name}*\n📦 Қалған саны: *{count}*",
            call.message.chat.id, call.message.message_id, parse_mode="Markdown"
        )
        if count <= 3:
            bot.send_message(uid, f"⚠️ *ЕСКЕРТУ!* {med_name} таусылып жатыр ({count} таб. қалды)!", parse_mode="Markdown")
        save_data(db)

# ============================================================
# --- ТІЗІМ + УПРАВЛЕНИЕ ЛЕКАРСТВОМ ---
# ============================================================

def get_med_times_str(info):
    """Возвращает строку с временами приёма."""
    times = info.get("times", [info.get("time")] if info.get("time") else [])
    return ", ".join(times) if times else "—"

@bot.message_handler(func=lambda m: m.text == "📋 Тізім")
def list_meds(message):
    ai_mode_users.discard(str(message.chat.id))
    uid = str(message.chat.id)
    meds = db["users"].get(uid, {}).get("meds", {})
    if not meds:
        bot.send_message(message.chat.id, "📭 Тізім әлі бос.")
        return

    # Показываем каждое лекарство отдельной карточкой с кнопкой "Басқару"
    for med_name, info in meds.items():
        times_str = get_med_times_str(info)
        text = (
            f"💊 *{med_name}*\n"
            f"⏰ Уақыттар: {times_str}\n"
            f"📦 Қалды: {info['count']} таб."
        )
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton("⚙️ Басқару", callback_data=f"manage_{med_name}")
        )
        bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=markup)

def send_manage_menu(chat_id, med_name, message_id=None):
    """Отправляет или редактирует меню управления лекарством."""
    uid = str(chat_id)
    info = db["users"].get(uid, {}).get("meds", {}).get(med_name)
    if not info:
        bot.send_message(chat_id, "❌ Дәрі табылмады.")
        return

    times = info.get("times", [info.get("time")] if info.get("time") else [])
    times_str = "\n".join([f"  • {t}" for t in times]) if times else "  — жоқ"
    text = (
        f"⚙️ *{med_name}* — басқару\n\n"
        f"⏰ *Уақыттар:*\n{times_str}\n\n"
        f"📦 Қалды: *{info['count']}* таб."
    )

    markup = types.InlineKeyboardMarkup(row_width=2)

    # Кнопка удалить время — для каждого времени
    for t in times:
        markup.add(
            types.InlineKeyboardButton(f"🗑 {t} өшіру", callback_data=f"deltime_{med_name}_{t}")
        )

    markup.add(
        types.InlineKeyboardButton("➕ Уақыт қосу", callback_data=f"addtime_{med_name}"),
        types.InlineKeyboardButton("✏️ Санын өзгерту", callback_data=f"editcount_{med_name}")
    )
    markup.add(
        types.InlineKeyboardButton("🗑 Дәріні жою", callback_data=f"deletemed_{med_name}")
    )
    markup.add(
        types.InlineKeyboardButton("🔙 Артқа", callback_data="back_to_list")
    )

    if message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, parse_mode="Markdown", reply_markup=markup)
        except:
            bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)
    else:
        bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=markup)

# --- Открыть меню управления ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('manage_'))
def handle_manage(call):
    med_name = call.data.replace('manage_', '', 1)
    send_manage_menu(call.message.chat.id, med_name, call.message.message_id)
    bot.answer_callback_query(call.id)

# --- Удалить лекарство ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('deletemed_'))
def handle_delete_med(call):
    med_name = call.data.replace('deletemed_', '', 1)
    uid = str(call.message.chat.id)

    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Иә, жою", callback_data=f"confirmdelete_{med_name}"),
        types.InlineKeyboardButton("❌ Жоқ", callback_data=f"manage_{med_name}")
    )
    bot.edit_message_text(
        f"⚠️ *{med_name}* дәрісін жоясыз ба?",
        call.message.chat.id, call.message.message_id,
        parse_mode="Markdown", reply_markup=markup
    )
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('confirmdelete_'))
def handle_confirm_delete(call):
    med_name = call.data.replace('confirmdelete_', '', 1)
    uid = str(call.message.chat.id)
    if med_name in db["users"].get(uid, {}).get("meds", {}):
        del db["users"][uid]["meds"][med_name]
        save_data(db)
        bot.edit_message_text(
            f"🗑 *{med_name}* жойылды.",
            call.message.chat.id, call.message.message_id, parse_mode="Markdown"
        )
    bot.answer_callback_query(call.id)

# --- Удалить время приёма ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('deltime_'))
def handle_delete_time(call):
    # формат: deltime_{med_name}_{time}
    parts = call.data.split('_', 2)  # ['deltime', med_name, time]
    if len(parts) < 3:
        bot.answer_callback_query(call.id, "Қате деректер.")
        return
    _, med_name, time_to_delete = parts
    uid = str(call.message.chat.id)
    info = db["users"].get(uid, {}).get("meds", {}).get(med_name)
    if info:
        times = info.get("times", [])
        if time_to_delete in times:
            times.remove(time_to_delete)
            info["times"] = times
            # Удаляем из notified_times
            info.get("notified_times", {}).pop(time_to_delete, None)
            save_data(db)
            bot.answer_callback_query(call.id, f"{time_to_delete} өшірілді.")
        else:
            bot.answer_callback_query(call.id, "Уақыт табылмады.")
    send_manage_menu(call.message.chat.id, med_name, call.message.message_id)

# --- Добавить время приёма ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('addtime_'))
def handle_add_time(call):
    med_name = call.data.replace('addtime_', '', 1)
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        f"⏰ *{med_name}* үшін жаңа уақыт жазыңыз (мысалы, 14:00):",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, process_add_time, med_name, call.message.message_id)

def process_add_time(message, med_name, original_msg_id):
    uid = str(message.chat.id)
    new_time = message.text.strip()

    # Простая валидация HH:MM
    import re
    if not re.match(r'^\d{2}:\d{2}$', new_time):
        msg = bot.send_message(message.chat.id, "❌ Формат қате. Қайта жазыңыз (мысалы, 08:30):")
        bot.register_next_step_handler(msg, process_add_time, med_name, original_msg_id)
        return

    info = db["users"].get(uid, {}).get("meds", {}).get(med_name)
    if info:
        times = info.get("times", [])
        if new_time not in times:
            times.append(new_time)
            times.sort()
            info["times"] = times
            save_data(db)
            bot.send_message(message.chat.id, f"✅ *{new_time}* уақыты қосылды!", parse_mode="Markdown")
        else:
            bot.send_message(message.chat.id, f"⚠️ Бұл уақыт қазірдің өзінде бар.")
    send_manage_menu(message.chat.id, med_name)

# --- Изменить количество таблеток ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('editcount_'))
def handle_edit_count(call):
    med_name = call.data.replace('editcount_', '', 1)
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        f"🔢 *{med_name}* үшін жаңа таблетка санын жазыңыз:",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, process_edit_count, med_name, call.message.message_id)

def process_edit_count(message, med_name, original_msg_id):
    uid = str(message.chat.id)
    try:
        new_count = int(message.text.strip())
    except ValueError:
        msg = bot.send_message(message.chat.id, "❌ Тек сан жазыңыз:")
        bot.register_next_step_handler(msg, process_edit_count, med_name, original_msg_id)
        return

    info = db["users"].get(uid, {}).get("meds", {}).get(med_name)
    if info:
        info["count"] = new_count
        save_data(db)
        bot.send_message(message.chat.id, f"✅ Таблетка саны *{new_count}* болып өзгертілді!", parse_mode="Markdown")
    send_manage_menu(message.chat.id, med_name)

# --- Назад к списку ---
@bot.callback_query_handler(func=lambda call: call.data == "back_to_list")
def handle_back_to_list(call):
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except:
        pass
    # Имитируем нажатие "Тізім"
    uid = str(call.message.chat.id)
    meds = db["users"].get(uid, {}).get("meds", {})
    if not meds:
        bot.send_message(call.message.chat.id, "📭 Тізім әлі бос.")
        return
    for med_name, info in meds.items():
        times_str = get_med_times_str(info)
        text = (
            f"💊 *{med_name}*\n"
            f"⏰ Уақыттар: {times_str}\n"
            f"📦 Қалды: {info['count']} таб."
        )
        markup = types.InlineKeyboardMarkup()
        markup.add(
            types.InlineKeyboardButton("⚙️ Басқару", callback_data=f"manage_{med_name}")
        )
        bot.send_message(call.message.chat.id, text, parse_mode="Markdown", reply_markup=markup)

# --- КӨҢІЛ-КҮЙ ---
@bot.message_handler(func=lambda m: m.text == "😊 Көңіл-күй")
def mood_start(message):
    ai_mode_users.discard(str(message.chat.id))
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("😊 Керемет", callback_data="mood_good"),
        types.InlineKeyboardButton("😐 Орташа", callback_data="mood_ok"),
        types.InlineKeyboardButton("😔 Шаршадым", callback_data="mood_bad")
    )
    bot.send_message(message.chat.id, "Бүгін өзіңізді қалай сезініп тұрсыз?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('mood_'))
def handle_mood(call):
    responses = {
        "good": "Керемет! Жақсы көңіл-күй — денсаулықтың кепілі! 🌟",
        "ok": "Түсінікті. Өзіңізге сәл уақыт бөліп, демалып алыңыз. ✨",
        "bad": "Өкінішті-ақ... Дәрігерге көрінуді ұмытпаңыз. ❤️"
    }
    status = call.data.split('_')[1]
    bot.edit_message_text(responses.get(status, "Сақталды."), call.message.chat.id, call.message.message_id)

# --- ІСКЕ ҚОСУ ---
if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    print("Health Pro + Groq AI қосылды...")
    bot.polling(none_stop=True)