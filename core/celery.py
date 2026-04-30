import os
from celery import Celery

# Django sozlamalarini Celery'ga ulaymiz (agar loyiha papkangiz nomi 'core' bo'lmasa, shuni o'zgartiring)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

app = Celery('core')

# Celery sozlamalari settings.py dan olinishini aytamiz
app.config_from_object('django.conf:settings', namespace='CELERY')

# Django applaridagi 'tasks.py' fayllarini avtomat qidirib topish
app.autodiscover_tasks()