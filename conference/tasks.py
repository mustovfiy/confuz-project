from celery import shared_task
import requests
from django.conf import settings

@shared_task # Mana shu yozuv funksiyani orqa fonga (Celery'ga) o'tkazadi
def send_telegram_message_task(chat_id, text, reply_markup=None):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        'chat_id': chat_id, 
        'text': text, 
        'parse_mode': 'HTML'
    }
    if reply_markup:
        payload['reply_markup'] = reply_markup
        
    try:
        requests.post(url, json=payload)
    except Exception as e:
        print("Telegram API xatosi:", e)