from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.conf.urls.i18n import i18n_patterns # <-- YANGI IMPORT (Tillar uchun)
from conference.views import ai_assistant # Tepadagi importlar qatoriga qo'shing

from django.urls import path, include
from conference.forms import CustomPasswordResetForm
from conference.views import (
    home, register, login_view, logout_view, dashboard, 
    profile_view, edit_article, download_certificate, 
    download_invitation, verify_document, 
    generate_book, admin_book_view,
    download_extract, request_revision,
    reviewer_dashboard, check_plagiarism,
    upload_receipt, admin_statistics,
    telegram_webhook, make_payment, click_webhook,
    bot_login
)

# ================= 1. TILLARGA BOG'LIQ BO'LMAGAN URL'lar =================
urlpatterns = [
    path('webhook/telegram/', telegram_webhook, name='telegram_webhook'),
    path('webhook/click/', click_webhook, name='click_webhook'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('bot-login/<str:token>/', bot_login, name='bot_login'),
    path('ai-assistant/', ai_assistant, name='ai_assistant'),

]

# ================= 2. TILLARGA QARAB O'ZGARADIGAN URL'lar =================
# Foydalanuvchilar kiradigan barcha sahifalar
urlpatterns += i18n_patterns(
    path('admin/logout/', auth_views.LogoutView.as_view(next_page='/'), name='admin_logout'),
    path('admin/', admin.site.urls),
    
    # Asosiy sahifalar
    path('', home, name='home'),
    path('register/', register, name='register'),
    path('login/', login_view, name='login'),
    path('logout/', logout_view, name='logout'),
    
    # Kabinet va Profillar
    path('dashboard/', dashboard, name='dashboard'),
    path('profile/', profile_view, name='profile'),
    
    # Maqola amallari
    path('article/edit/<int:pk>/', edit_article, name='edit_article'),
    path('article/request-revision/<int:pk>/', request_revision, name='request_revision'),
    path('article/upload-receipt/<int:pk>/', upload_receipt, name='upload_receipt'),
    
    # Yuklab olishlar
    path('certificate/<int:pk>/', download_certificate, name='download_certificate'),
    path('invitation/<int:pk>/', download_invitation, name='download_invitation'),
    path('extract/<int:pk>/', download_extract, name='download_extract'),
    
    # Tekshiruv
    path('verify/<str:code>/', verify_document, name='verify_document'),

    # Kitob generatsiyasi
    path('book/view/<int:conf_id>/', admin_book_view, name='admin_book_view'),
    path('book/<int:conf_id>/', generate_book, name='generate_book'),
    
    # Taqrizchi va Statistika panellari
    path('reviewer/', reviewer_dashboard, name='reviewer_dashboard'),
    path('plagiarism/<int:pk>/', check_plagiarism, name='check_plagiarism'),
    path('statistics/', admin_statistics, name='admin_statistics'),
    
    # To'lov ssilkasi
    path('pay/<int:article_id>/<str:system>/', make_payment, name='make_payment'),

    # Parolni tiklash
    path('password-reset/', auth_views.PasswordResetView.as_view(template_name='password_reset.html', form_class=CustomPasswordResetForm), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='password_reset_done.html'), name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='password_reset_confirm.html'), name='password_reset_confirm'),
    path('password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(template_name='password_reset_complete.html'), name='password_reset_complete'),
    
    prefix_default_language=False # "uz" asosiy til bo'lgani uchun URLda ko'rinmaydi. Lekin ruscha qilsa "/ru/dashboard/" bo'ladi.
)

# ================= QO'SHIMCHA SOZLAMALAR =================
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    admin.site.site_header = "ConfUZ Boshqaruv Paneli"
    admin.site.site_title = "ConfUZ Admin"
    admin.site.index_title = "Platformani Boshqarish"

