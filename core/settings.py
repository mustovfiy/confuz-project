from pathlib import Path
from django.utils.translation import gettext_lazy as _
import os
from dotenv import load_dotenv

# .env faylini o'qiymiz
load_dotenv()

# Loyihaning asosiy papkasi
BASE_DIR = Path(__file__).resolve().parent.parent

# Xavfsizlik kaliti
SECRET_KEY = 'django-insecure-test-key-for-development-only'

# Dasturlash rejimi
DEBUG = True

# Ruxsat etilgan manzillar
ALLOWED_HOSTS = ['*']
CSRF_TRUSTED_ORIGINS = ['https://c2e6355997f598.lhr.life']

# O'rnatilgan dasturlar
INSTALLED_APPS = [
    'jazzmin',  # Admin panel dizayni uchun (doim birinchi turishi kerak)
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'conference', 
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',           
    'django.middleware.common.CommonMiddleware',           
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

# Dizayn (HTML) fayllar turadigan papka
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'], 
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

# Ma'lumotlar bazasi
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Parol xavfsizligi tekshiruvlari
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# ================= KO'P TILLI TIZIM (i18n) SOZLAMALARI =================
LANGUAGE_CODE = 'uz' 

TIME_ZONE = 'Asia/Tashkent'

USE_I18N = True
USE_TZ = True

LANGUAGES = [
    ('uz', _("O'zbekcha")),
    ('ru', _("Русский")),
    ('en', _("English")),
]

LOCALE_PATHS = [
    os.path.join(BASE_DIR, 'locale'),
]

STATIC_URL = 'static/'

# Yuklangan fayllar uchun joy
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ================= EMAIL SOZLAMALARI =================
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = 'mustovfiy@gmail.com'  
EMAIL_HOST_PASSWORD = 'ffhc ltbo hweh kvyg' 
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

LOGIN_URL = 'login'

# ================= TELEGRAM =================
TELEGRAM_BOT_TOKEN = '8439208629:AAFK-uSlJUjHsw0Ls0nxFoLWRICMqnHTx3I' 
TELEGRAM_BOT_USERNAME = '@confuz_platform_bot'

# ================= CELERY VA REDIS SOZLAMALARI =================
CELERY_BROKER_URL = 'redis://localhost:6379/0'
CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE

# ================= SESSIYA VA KUKI SOZLAMALARI =================
SESSION_SERIALIZER = 'django.contrib.sessions.serializers.JSONSerializer'
LANGUAGE_COOKIE_NAME = 'confuz_lang'
LANGUAGE_COOKIE_AGE = 31536000 
LANGUAGE_COOKIE_SECURE = False  

# ================= ADMIN PANEL (JAZZMIN) SOZLAMALARI =================
JAZZMIN_SETTINGS = {
    "site_title": "ConfUz Boshqaruvi",
    "site_header": "ConfUz",
    "site_brand": "SaaS Admin",
    
    # QISQA HAVOLALAR (Ixcham va chiroyli)
    "topmenu_links": [
        {"name": "Saytga", "url": "/", "new_window": True, "icon": "fas fa-globe"},
        {"name": "Statistika", "url": "/statistics/", "icon": "fas fa-chart-line"},
        {"name": "Ekspertlar", "url": "/reviewer/", "icon": "fas fa-user-shield"},
    ],
    
    "welcome_sign": "Tizimga xush kelibsiz",
    "copyright": "ConfUz Platformasi",
    "search_model": ["conference.Article", "auth.User", "conference.Conference"],
    "show_sidebar": True,
    "navigation_expanded": True,
    
    "icons": {
        "auth": "fas fa-users-cog",
        "auth.user": "fas fa-user",
        "conference.Conference": "fas fa-building",
        "conference.Article": "fas fa-file-alt",
        "conference.Profile": "fas fa-id-card",
        "conference.Transaction": "fas fa-money-check-alt",
        "conference.Tenant": "fas fa-sitemap",
        "conference.Tariff": "fas fa-tags",
        "conference.PromoCode": "fas fa-ticket-alt",
        "conference.LegalDocument": "fas fa-file-signature",
        "conference.SiteSettings": "fas fa-cogs",
    },
    "show_ui_builder": False, # <-- DERAZACHA O'CHIRILDI
}

JAZZMIN_UI_TWEAKS = {
    "theme": "default",
    "dark_mode_theme": None,
    "sidebar_nav_child_indent": True,
    "sidebar_nav_compact_style": True,
    "sidebar": "sidebar-dark-primary",
}
GEMINI_API_KEY = "AIzaSyBvP5caNyzV7L7JmucdhEXAZ9eMOt53AHw"