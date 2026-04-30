import uuid
import requests
from io import BytesIO
from PIL import Image

from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.utils.translation import gettext_lazy as _

# ================= YARDAMCHI FUNKSIYALAR =================
def validate_file_size(value):
    filesize = value.size
    if filesize > 10 * 1024 * 1024:
        raise ValidationError(_("Maksimal fayl hajmi 10 MB bo'lishi kerak!"))

def compress_image(image_field, max_size=(1024, 1024)):
    if not image_field:
        return image_field
        
    try:
        img = Image.open(image_field)
        img.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
            
        output = BytesIO()
        img.save(output, format='JPEG', quality=80)
        output.seek(0)
        
        clean_name = os.path.basename(image_field.name).split('.')[0] + '.jpg'
        return File(output, name=clean_name)
    except Exception:
        return image_field

# ================= SAAS ARXITEKTURASI (YANGI MODELLAR) =================

class Tariff(models.Model):
    name = models.CharField(max_length=100, verbose_name=_("Tarif nomi"))
    price = models.PositiveIntegerField(default=0, verbose_name=_("Tarif narxi (so'm/oy)"))
    
    max_conferences = models.PositiveIntegerField(default=1, verbose_name=_("Maksimal konferensiyalar soni"))
    max_articles = models.PositiveIntegerField(default=100, verbose_name=_("Maksimal maqolalar soni (har bir konf.)"))
    platform_fee_percentage = models.PositiveIntegerField(default=10, help_text=_("Sayt ushlab qoladigan komissiya foizi (0-100)"), verbose_name=_("Komissiya %"))
    
    brand_color = models.CharField(max_length=7, default="#2563eb", verbose_name=_("Premium Rang"))
    is_active = models.BooleanField(default=True, verbose_name=_("Faolmi?"))

    class Meta:
        verbose_name = _("Tarif")
        verbose_name_plural = _("Tariflar")

    @property
    def custom_css_gradient(self):
        return self.brand_color

    def __str__(self):
        return f"{self.name} - {self.price} UZS ({self.platform_fee_percentage}% komissiya)"


class Tenant(models.Model):
    name = models.CharField(max_length=255, verbose_name=_("Tashkilot/Universitet nomi"))
    subdomain = models.CharField(max_length=100, unique=True, verbose_name=_("Subdomen (masalan: tdiu)"))
    owner = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name=_("Tashkilot egasi (Admin)"))
    tariff = models.ForeignKey(Tariff, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("Joriy Tarifi"))
    is_active = models.BooleanField(default=True, verbose_name=_("Faolmi?"))
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Yaratilgan vaqt"))

    class Meta:
        verbose_name = _("Tashkilot (Tenant)")
        verbose_name_plural = _("Tashkilotlar")

    def __str__(self):
        return f"{self.name} ({self.subdomain}.conf.uz)"


class PromoCode(models.Model):
    CODE_TYPES = (
        ('b2b', _("Tashkilotlar uchun (Tarif xaridi)")),
        ('b2c', _("Mualliflar uchun (Maqola to'lovi)")),
    )
    code = models.CharField(max_length=50, unique=True, verbose_name=_("Promokod"))
    discount_percent = models.PositiveIntegerField(default=10, help_text=_("Chegirma foizi (0-100)"), verbose_name=_("Chegirma %"))
    code_type = models.CharField(max_length=10, choices=CODE_TYPES, default='b2c', verbose_name=_("KOD turi"))
    
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, null=True, blank=True, help_text=_("Faqat shu tashkilot mualliflari ishlata oladi (B2C bo'lsa)"), verbose_name=_("Tashkilot"))
    
    usage_limit = models.PositiveIntegerField(default=100, verbose_name=_("Ishlatish limiti"))
    used_count = models.PositiveIntegerField(default=0, verbose_name=_("Ishlatildi"))
    is_active = models.BooleanField(default=True, verbose_name=_("Faolmi?"))

    class Meta:
        verbose_name = _("Promokod")
        verbose_name_plural = _("Promokodlar")

    def is_valid(self):
        return self.is_active and self.used_count < self.usage_limit

    def __str__(self):
        return f"{self.code} (-{self.discount_percent}%)"


class LegalDocument(models.Model):
    DOC_TYPES = (
        ('oferta', _('Ommaviy Oferta')),
        ('privacy', _('Maxfiylik Siyosati')),
    )
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, null=True, blank=True, verbose_name=_("Tashkilot (Bo'sh bo'lsa Global)"))
    document_type = models.CharField(max_length=20, choices=DOC_TYPES, verbose_name=_("Hujjat turi"))
    content = models.TextField(verbose_name=_("Hujjat matni (HTML)"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Oxirgi tahrir"))

    class Meta:
        verbose_name = _("Huquqiy Hujjat")
        verbose_name_plural = _("Huquqiy Hujjatlar")
        unique_together = ('tenant', 'document_type')

    def __str__(self):
        scope = self.tenant.name if self.tenant else "Global"
        return f"{self.get_document_type_display()} ({scope})"


# ================= ASOSIY MODELLAR =================

class Profile(models.Model):
    STATUS_CHOICES = (
        ('student', _('Talaba')), 
        ('teacher', _("Ustoz/O'qituvchi")), 
        ('researcher', _('Tadqiqotchi')), 
        ('other', _('Boshqa'))
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name=_("Foydalanuvchi"))
    phone = models.CharField(max_length=20, verbose_name=_("Telefon raqami"), blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, verbose_name=_("Maqomi"), default='student')
    image = models.ImageField(upload_to='profiles/', default='profiles/default.png', verbose_name=_("Profil rasmi"))
    
    telegram_chat_id = models.CharField(max_length=50, blank=True, null=True, verbose_name=_("Telegram Chat ID"))
    telegram_token = models.CharField(max_length=50, blank=True, null=True, unique=True, verbose_name=_("Telegram Token"))
    language = models.CharField(max_length=2, default='uz')

    class Meta:
        verbose_name = _("Profil")
        verbose_name_plural = _("Profillar")

    def save(self, *args, **kwargs):
        if not self.telegram_token:
            self.telegram_token = str(uuid.uuid4()).replace('-', '')[:10]
        if self.image and self.image.name != 'profiles/default.png':
            self.image = compress_image(self.image, max_size=(500, 500))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} profilingiz"


class Conference(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='conferences', null=True, blank=True, verbose_name=_("Tashkilot (Egasi)"))
    
    title = models.CharField(max_length=255, verbose_name=_("Konferensiya nomi"))
    image = models.ImageField(upload_to='confs/', verbose_name=_("Muqova rasmi"), null=True, blank=True)
    date = models.DateTimeField(verbose_name=_("Vaqti"))
    location = models.CharField(max_length=255, verbose_name=_("Manzil"))
    sections_list = models.TextField(verbose_name=_("Sho'balar"), help_text=_("Vergul bilan ajrating"))
    description = models.TextField(verbose_name=_("Batafsil"))
    
    preface = models.TextField(verbose_name=_("So'zboshi (Kirish)"), blank=True, null=True)
    final_book = models.FileField(upload_to='final_books/', verbose_name=_("Tayyor kitob (PDF/Word)"), blank=True, null=True)
    full_book_pdf = models.FileField(upload_to='books/', null=True, blank=True, verbose_name=_("To'liq kitob to'plami (PDF)"))
    
    cert_background = models.ImageField(upload_to='backgrounds/', verbose_name=_("Sertifikat foni"), blank=True, null=True)
    invitation_background = models.ImageField(upload_to='backgrounds/', verbose_name=_("Taklif xati foni"), blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name=_("Faolmi?"))
    admins = models.ManyToManyField(User, related_name='managed_conferences', limit_choices_to={'is_staff': True}, blank=True, verbose_name=_("Boshqaruvchilar"))
    is_paid = models.BooleanField(default=True, verbose_name=_("Pullikmi?"))
    price = models.PositiveIntegerField(default=0, verbose_name=_("Maqola narxi (so'mda)"))

    class Meta:
        verbose_name = _("Konferensiya")
        verbose_name_plural = _("Konferensiyalar")

    def save(self, *args, **kwargs):
        if self.image:
            self.image = compress_image(self.image, max_size=(1200, 1200))
        if self.cert_background:
            self.cert_background = compress_image(self.cert_background, max_size=(1754, 1240))
        if self.invitation_background:
            self.invitation_background = compress_image(self.invitation_background, max_size=(1240, 1754))
        super().save(*args, **kwargs)
        
    def get_sections(self):
        return [s.strip() for s in self.sections_list.split(',') if s.strip()]

    def __str__(self):
        return self.title


class Article(models.Model):
    STATUS_CHOICES = (
        ('pending', _('Kutilmoqda')), 
        ('approved', _('Tasdiqlangan')), 
        ('rejected', _('Rad etilgan')), 
        ('revision_requested', _("Tahrir so'ralmoqda"))
    )
    PAYMENT_STATUS_CHOICES = (
        ('unpaid', _("To'lanmagan")), 
        ('pending', _("Tekshirilmoqda")), 
        ('paid', _("To'langan"))
    )

    conference = models.ForeignKey(Conference, on_delete=models.CASCADE, verbose_name=_("Konferensiya"))
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name=_("Foydalanuvchi"))
    title = models.CharField(max_length=255, verbose_name=_("Maqola mavzusi"))
    abstract = models.TextField(verbose_name=_("Annotatsiya"))
    file = models.FileField(upload_to='articles/', verbose_name=_("Maqola fayli"), validators=[validate_file_size])
    co_authors_info = models.TextField(blank=True, null=True, verbose_name=_("Hammualliflar (Vergul bilan ajrating)"))
    section = models.CharField(max_length=255, verbose_name=_("Sho'ba"))
    language = models.CharField(max_length=2, choices=(('uz', _("O'zbek tili")), ('ru', _('Русский язык')), ('en', _('English'))), default='uz', verbose_name=_("Tili"))
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name=_("Holati"))
    verification_code = models.CharField(max_length=100, unique=True, blank=True, null=True, verbose_name=_("Verifikatsiya kodi"))
    submitted_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Yuborilgan vaqt"))
    
    start_page = models.IntegerField(null=True, blank=True, verbose_name=_("Boshlang'ich sahifa"))
    end_page = models.IntegerField(null=True, blank=True, verbose_name=_("Yakuniy sahifa"))

    user_message = models.TextField(blank=True, null=True, verbose_name=_("Foydalanuvchi izohi"))
    admin_comment = models.TextField(blank=True, null=True, verbose_name=_("Admin izohi"))
    admin_attachment = models.FileField(upload_to='admin_files/', blank=True, null=True, verbose_name=_("Admin biriktirgan fayl"))

    reviewer = models.ForeignKey(User, related_name='reviewed_articles', on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("Taqrizchi"))
    review_score = models.IntegerField(null=True, blank=True, verbose_name=_("Taqriz bali"))
    reviewer_comment = models.TextField(blank=True, null=True, verbose_name=_("Taqrizchi izohi"))
    plagiarism_score = models.IntegerField(null=True, blank=True, verbose_name=_("Plagiat %"))

    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid', verbose_name=_("To'lov holati"))
    payment_receipt = models.ImageField(upload_to='receipts/', blank=True, null=True, verbose_name=_("To'lov kvitansiyasi"))
    
    doi_number = models.CharField(max_length=255, blank=True, null=True, verbose_name=_("DOI raqami"))

    class Meta:
        verbose_name = _("Maqola")
        verbose_name_plural = _("Maqolalar")

    __original_status = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__original_status = self.status

    def save(self, *args, **kwargs):
        if self.conference and not self.conference.is_paid:
            self.payment_status = 'paid'
        if not self.verification_code:
            self.verification_code = str(uuid.uuid4()).replace('-', '')[:12].upper()
            
        try:
            original_status = getattr(self, '__original_status', None)
            status_changed = self.pk is not None and self.status != original_status
        except AttributeError:
            status_changed = False
            
        super().save(*args, **kwargs)
        self.__original_status = self.status
        
        # Sodiqlik dasturi va xabarnomalar
        if status_changed:
            self.send_notifications()
            
            # YANGI: Agar maqola tasdiqlangan bo'lsa, foydalanuvchining hamma tasdiqlangan maqolalarini sanaymiz
            if self.status == 'approved':
                approved_count = Article.objects.filter(user=self.user, status='approved').count()
                
                # Agar roppa-rosa 3 ta (yoki 6 ta, 9 ta...) bo'lsa, promokod sovg'a qilamiz!
                if approved_count > 0 and approved_count % 3 == 0:
                    promo_code_str = f"PRO-{self.user.id}-{uuid.uuid4().hex[:4].upper()}"
                    PromoCode.objects.create(
                        code=promo_code_str,
                        discount_percent=50, # 50% chegirma beramiz!
                        code_type='b2c',
                        tenant=self.conference.tenant, # O'sha universitet uchun beramiz
                        usage_limit=1,
                        is_active=True
                    )
                    
                    # Telegramga tabrik yuboramiz
                    try:
                        if hasattr(self.user, 'profile') and self.user.profile.telegram_chat_id:
                            bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', 'YOUR_TOKEN_HERE')
                            msg = (f"🎉 <b>TABRIKLAYMIZ!</b> Siz Faol Tadqiqotchi maqomini oldingiz!\n\n"
                                   f"Sizning 3 ta maqolangiz tasdiqlangani uchun sizga navbatdagi maqolangizga <b>50% CHEGIRMA</b> berildi!\n\n"
                                   f"🎁 Promokodingiz: <code>{promo_code_str}</code>")
                            requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage", data={'chat_id': self.user.profile.telegram_chat_id, 'text': msg, 'parse_mode': 'HTML'})
                    except Exception:
                        pass

    def send_notifications(self):
        try:
            subject = f"{_('Maqola holati')}: {self.get_status_display()} | {self.conference.title}"
            html_content = render_to_string('email_status.html', {'article': self, 'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000')}) 
            msg = EmailMultiAlternatives(subject, strip_tags(html_content), getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@localhost'), [self.user.email])
            msg.attach_alternative(html_content, "text/html")
            msg.send(fail_silently=True)
        except Exception:
            pass

        try:
            if hasattr(self.user, 'profile') and self.user.profile.telegram_chat_id:
                bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', 'YOUR_TOKEN_HERE')
                emoji = "✅" if self.status == 'approved' else "❌" if self.status == 'rejected' else "⏳"
                text = f"📢 <b>Maqolangiz holati yangilandi!</b>\n\n📌 <b>Mavzu:</b> {self.title}\n📊 <b>Holati:</b> {emoji} {self.get_status_display()}\n"
                if self.admin_comment:
                    text += f"💬 <b>Izoh:</b> {self.admin_comment}"
                requests.post(f"https://api.telegram.org/bot{bot_token}/sendMessage", data={'chat_id': self.user.profile.telegram_chat_id, 'text': text, 'parse_mode': 'HTML'})
        except Exception:
            pass


class Transaction(models.Model):
    SYSTEM_CHOICES = (
        ('click', 'Click'),
        ('payme', 'Payme'),
    )
    STATUS_CHOICES = (
        ('pending', _('Kutilmoqda')),
        ('paid', _("To'landi")),
        ('cancelled', _('Bekor qilindi')),
    )

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='transactions', verbose_name=_("Maqola"))
    amount = models.PositiveIntegerField(verbose_name=_("To'lov summasi (so'm)"))
    
    promo_code = models.ForeignKey(PromoCode, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("Qo'llanilgan Promokod"))
    
    system = models.CharField(max_length=10, choices=SYSTEM_CHOICES, verbose_name=_("To'lov tizimi"))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name=_("Holati"))
    transaction_id = models.CharField(max_length=255, blank=True, null=True, verbose_name=_("Tizim tranzaksiya ID"))
    
    create_time = models.DateTimeField(auto_now_add=True, verbose_name=_("Yaratilgan vaqt"))
    pay_time = models.DateTimeField(null=True, blank=True, verbose_name=_("To'langan vaqt"))

    class Meta:
        verbose_name = _("Tranzaksiya")
        verbose_name_plural = _("Tranzaksiyalar")

    def __str__(self):
        return f"{self.article.title} - {self.amount} UZS ({self.get_status_display()})"


class SiteSettings(models.Model):
    hero_title = models.CharField(max_length=255, default="Xalqaro Ilmiy-Amaliy Konferensiyalar Platformasi", verbose_name=_("Bosh sarlavha"))
    hero_subtitle = models.TextField(default="Olimlar, tadqiqotchilar va talabalar uchun o'z ilmiy ishlarini dunyoga yuzaga chiqarish imkoniyati.", verbose_name=_("Bosh sahifa matni"))
    about_text = models.TextField(default="Platformamiz yosh olimlar uchun yaratilgan.", verbose_name=_("Biz haqimizda matni"))
    deadline_date = models.DateField(verbose_name=_("Maqola qabul qilishning oxirgi sanasi"), null=True, blank=True)
    address = models.CharField(max_length=255, default="O'zbekiston, Toshkent shahri", verbose_name=_("Manzil"))
    phone = models.CharField(max_length=50, default="+998 90 123 45 67", verbose_name=_("Telefon raqam"))
    email = models.CharField(max_length=100, default="info@konferensiya.uz", verbose_name=_("Email manzil"))
    telegram_link = models.CharField(max_length=100, default="https://t.me/confuz_platform_bot", verbose_name=_("Telegram bot havolasi"))

    def save(self, *args, **kwargs):
        if not self.pk and SiteSettings.objects.exists():
            return
        super().save(*args, **kwargs)
        
    class Meta:
        verbose_name = _("Sayt Sozlamasi")
        verbose_name_plural = _("Sayt Sozlamalari")

    def __str__(self):
        return "Saytning asosiy sozlamalari"