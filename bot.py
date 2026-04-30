import os
import django
import telebot
from telebot import types

# 1. Django sozlamalarini ulaymiz
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings') 
django.setup()

from conference.models import Profile, Article
from conference.views import render_to_pdf_bytes, generate_qr_base64

# 2. Bot sozlamalari
BOT_TOKEN = '8439208629:AAFK-uSlJUjHsw0Ls0nxFoLWRICMqnHTx3I'
ADMIN_CHAT_ID = '6263090598' 

bot = telebot.TeleBot(BOT_TOKEN)
user_states = {}

# --- ASOSIY MENYU ---
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("📄 Mening maqolalarim"), types.KeyboardButton("📊 Navbatimni bilish"))
    markup.add(types.KeyboardButton("📩 Adminga xabar yozish"), types.KeyboardButton("🌐 Saytga o'tish"))
    return markup

# --- START (ULANISH) ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    args = message.text.split()
    if len(args) > 1:
        token = args[1]
        try:
            profile = Profile.objects.get(telegram_token=token)
            profile.telegram_chat_id = str(message.chat.id)
            profile.save()
            bot.reply_to(message, f"✅ Assalomu alaykum, <b>{profile.user.get_full_name()}</b>!\nHisobingiz muvaffaqiyatli ulandi.", parse_mode="HTML", reply_markup=main_menu())
        except Profile.DoesNotExist:
            bot.reply_to(message, "❌ Noto'g'ri token yoki havola eskirgan.")
    else:
        try:
            Profile.objects.get(telegram_chat_id=str(message.chat.id))
            bot.reply_to(message, "Siz allaqachon ulangansiz. Asosiy menyudasiz.", reply_markup=main_menu())
        except Profile.DoesNotExist:
            msg = "Assalomu alaykum! Botdan foydalanish uchun saytdagi shaxsiy kabinetingizdan <b>'Botga ulanish'</b> tugmasini bosing."
            bot.reply_to(message, msg, parse_mode="HTML")

# --- SAYTGA O'TISH ---
@bot.message_handler(func=lambda message: message.text == "🌐 Saytga o'tish")
def go_to_site(message):
    bot.reply_to(message, "Saytimiz manzili: http://127.0.0.1:8080/")

# --- NAVBAT ---
@bot.message_handler(func=lambda message: message.text == "📊 Navbatimni bilish")
def check_queue(message):
    try:
        profile = Profile.objects.get(telegram_chat_id=str(message.chat.id))
        pending_my_articles = Article.objects.filter(user=profile.user, status='pending')
        
        if not pending_my_articles:
            bot.reply_to(message, "Sizda kutilayotgan (navbatdagi) maqola yo'q.")
            return

        for art in pending_my_articles:
            queue_position = Article.objects.filter(conference=art.conference, status='pending', submitted_at__lt=art.submitted_at).count() + 1
            text = f"📌 <b>{art.title}</b>\nSizning navbatingiz: <b>{queue_position}-o'rinda</b>.\n⏳ Iltimos, taqrizchilar javobini kuting."
            bot.send_message(message.chat.id, text, parse_mode="HTML")
    except Profile.DoesNotExist:
        bot.reply_to(message, "⚠️ Hisobingiz ulanmagan. Iltimos, avval saytdan ro'yxatdan o'ting.")

# --- ADMIN BILAN ALOQA ---
@bot.message_handler(func=lambda message: message.text == "📩 Adminga xabar yozish")
def contact_admin_start(message):
    user_states[message.chat.id] = 'waiting_for_admin_message'
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("❌ Bekor qilish"))
    bot.send_message(message.chat.id, "Adminga yubormoqchi bo'lgan murojaatingizni yozing:", reply_markup=markup)

@bot.message_handler(func=lambda message: user_states.get(message.chat.id) == 'waiting_for_admin_message')
def contact_admin_receive(message):
    if message.text == "❌ Bekor qilish":
        user_states.pop(message.chat.id, None)
        bot.send_message(message.chat.id, "Bekor qilindi.", reply_markup=main_menu())
        return

    try:
        profile = Profile.objects.get(telegram_chat_id=str(message.chat.id))
        admin_text = f"🚨 <b>YANGI MUROJAAT</b>\n👤 Foydalanuvchi: {profile.user.get_full_name()}\n💬 Xabar: {message.text}"
        bot.send_message(ADMIN_CHAT_ID, admin_text, parse_mode="HTML")
        bot.send_message(message.chat.id, "✅ Xabaringiz yuborildi!", reply_markup=main_menu())
    except Exception as e:
        bot.send_message(message.chat.id, "Xabarni yuborib bo'lmadi.", reply_markup=main_menu())
    user_states.pop(message.chat.id, None)

# --- MAQOLALAR VA HUJJATLAR ---
@bot.message_handler(func=lambda message: message.text == "📄 Mening maqolalarim")
def my_articles(message):
    try:
        profile = Profile.objects.get(telegram_chat_id=str(message.chat.id))
        articles = Article.objects.filter(user=profile.user).order_by('-submitted_at')
        if not articles:
            bot.reply_to(message, "Sizda maqolalar topilmadi.")
            return
        for art in articles:
            emoji = "✅" if art.status == 'approved' else "⏳"
            text = f"📌 <b>{art.title}</b>\nHolati: {emoji} {art.get_status_display()}"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("📥 Taklif xati", callback_data=f"inv_{art.id}"))
            if art.status == 'approved' and art.payment_status == 'paid':
                markup.add(types.InlineKeyboardButton("🏅 Sertifikat", callback_data=f"cert_{art.id}"))
            bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=markup)
    except Profile.DoesNotExist:
        bot.reply_to(message, "Hisobingiz ulanmagan. Iltimos, saytdan 'Botga ulanish'ni bosing.")

# --- CALLBACK (CERT/INV) ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('cert_') or call.data.startswith('inv_'))
def handle_docs(call):
    action, art_id = call.data.split('_')
    bot.answer_callback_query(call.id, "Hujjat tayyorlanmoqda...")
    try:
        article = Article.objects.select_related('user', 'conference').get(id=int(art_id))
        ver_url = f"http://127.0.0.1:8080/verify/{article.verification_code}/"
        
        context = {
            'ism': article.user.get_full_name(),
            'mavzu': article.title,
            'konferensiya': article.conference.title,
            'qr_code': generate_qr_base64(ver_url),
        }

        if action == 'cert':
            context['bg_path'] = article.conference.cert_background.path if article.conference.cert_background else None
            pdf_bytes = render_to_pdf_bytes('certificate_pdf.html', context)
            filename = f"Sertifikat_{article.user.last_name}.pdf"
        else:
            context['bg_path'] = article.conference.invitation_background.path if article.conference.invitation_background else None
            pdf_bytes = render_to_pdf_bytes('invitation_pdf.html', context)
            filename = f"Taklifnoma_{article.user.last_name}.pdf"

        bot.send_document(call.message.chat.id, (filename, pdf_bytes))
    except Exception as e:
        bot.send_message(call.message.chat.id, f"Xujjat yaratishda xatolik: {e}")

# --- HAR QANDAY XABARGA JAVOB (DEBUG) ---
@bot.message_handler(func=lambda message: True)
def echo_all(message):
    bot.reply_to(message, "Tushunarsiz buyruq. Iltimos, menyudan foydalaning.", reply_markup=main_menu())

if __name__ == '__main__':
    print("🤖 Telegram Bot ishga tushdi...")
    bot.infinity_polling()