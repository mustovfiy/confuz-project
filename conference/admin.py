import csv
import xml.etree.ElementTree as ET
from django.http import HttpResponse
from django.contrib import admin
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin
from django.contrib import messages
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _ 

# Dublikat import o'chirildi va barchasi bittaga jamlandi
from .models import Conference, Article, Profile, SiteSettings, Tenant, Tariff, PromoCode, LegalDocument, Transaction
from .views import generate_zenodo_doi, send_telegram_message
from .tasks import send_telegram_message_task

# ================= GLOBAL EXCEL (CSV) YUKLASH =================
@admin.action(description=_("Tanlanganlarni Excel (CSV) ga yuklash"))
def export_generic_csv(modeladmin, request, queryset):
    opts = modeladmin.model._meta
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="{opts.verbose_name_plural}.csv"'
    
    writer = csv.writer(response, delimiter=';')
    field_names = [field.name for field in opts.fields]
    
    # Sarlavhalarni yozish
    writer.writerow([field.verbose_name.title() for field in opts.fields])
    
    # Ma'lumotlarni yozish
    for obj in queryset:
        writer.writerow([getattr(obj, field) for field in field_names])
        
    return response

# ================= MAXSUS ARTICLE EXPORT =================
@admin.action(description=_("1. Tanlangan maqolalarni Excel (CSV) ga yuklash"))
def export_to_csv(modeladmin, request, queryset):
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="maqolalar_hisoboti.csv"'
    
    writer = csv.writer(response, delimiter=';')
    writer.writerow([_('ID'), _('Muallif'), _('Telefon'), _('Konferensiya'), _("Sho'ba"), _('Mavzu'), _("To'lov holati"), _('Plagiat'), _('Status')])
    
    for article in queryset:
        phone = article.user.profile.phone if hasattr(article.user, 'profile') else _("Kiritilmagan")
        plagiat = f"{article.plagiarism_score}%" if article.plagiarism_score is not None else _("Tekshirilmagan")
        
        writer.writerow([
            article.id, 
            article.user.get_full_name(), 
            phone, 
            article.conference.title, 
            article.section, 
            article.title, 
            article.get_payment_status_display(), 
            plagiat, 
            article.get_status_display()
        ])
        
    return response

@admin.action(description=_("2. 🇷🇺 RINC/eLibrary uchun XML formatda yuklash"))
def export_rinc_xml(modeladmin, request, queryset):
    root = ET.Element("articles")
    
    for article in queryset:
        art_elem = ET.SubElement(root, "article")
        ET.SubElement(art_elem, "title").text = article.title
        
        authors_elem = ET.SubElement(art_elem, "authors")
        # Asosiy muallif
        main_author = ET.SubElement(authors_elem, "author")
        ET.SubElement(main_author, "name").text = article.user.get_full_name()
        
        # Hammualliflar
        if article.co_authors_info:
            for co_author in article.co_authors_info.split(','):
                if co_author.strip():
                    ca_elem = ET.SubElement(authors_elem, "author")
                    ET.SubElement(ca_elem, "name").text = co_author.strip()
                    
        ET.SubElement(art_elem, "abstract").text = article.abstract
        ET.SubElement(art_elem, "section").text = article.section
        ET.SubElement(art_elem, "language").text = article.language
        ET.SubElement(art_elem, "doi").text = article.doi_number or ""
        ET.SubElement(art_elem, "pages").text = f"{article.start_page}-{article.end_page}" if article.start_page and article.end_page else ""
        
    tree = ET.ElementTree(root)
    response = HttpResponse(content_type='application/xml')
    response['Content-Disposition'] = 'attachment; filename="RINC_Export_ConfUz.xml"'
    tree.write(response, encoding='utf-8', xml_declaration=True)
    return response

# ================= TELEGRAM E'LON (BROADCAST) =================
@admin.action(description=_("📣 Tanlangan konferensiya e'lonini barchaga yuborish (Telegram)"))
def broadcast_conference(modeladmin, request, queryset):
    profiles = Profile.objects.exclude(telegram_chat_id__isnull=True).exclude(telegram_chat_id__exact='')
    
    for conf in queryset:
        narx_matni = "BEPUL 🎁" if not conf.is_paid else f"{conf.price} so'm"
        msg = (
            f"📢 <b>DIQQAT: YANGI KONFERENSIYA!</b>\n\n"
            f"📚 <b>Mavzu:</b> {conf.title}\n"
            f"📅 <b>Sana:</b> {conf.date}\n"
            f"💰 <b>Narxi:</b> {narx_matni}\n\n"
            f"👉 Platformaga kirib maqolangizni yuborishingiz mumkin!"
        )
        count = 0
        for profile in profiles:
            try:
                send_telegram_message(profile.telegram_chat_id, msg)
                count += 1
            except Exception as e:
                pass
                
        messages.success(request, f"'{conf.title}' e'loni {count} ta bot obunachisiga yuborildi!")

# ================= SAAS MODELLARI ADMINI =================

class TariffAdminForm(forms.ModelForm):
    class Meta:
        model = Tariff
        fields = '__all__'
        widgets = {
            'brand_color': forms.TextInput(attrs={'type': 'color', 'style': 'height: 40px; width: 60px; padding: 0; cursor: pointer;'}),
        }

@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    form = TariffAdminForm
    list_display = ('name', 'price', 'platform_fee_percentage', 'max_conferences', 'max_articles', 'is_active')
    list_editable = ('price', 'platform_fee_percentage', 'is_active')
    search_fields = ('name',)
    actions = [export_generic_csv]

@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ('name', 'subdomain', 'owner', 'tariff', 'is_active')
    list_filter = ('is_active', 'tariff')
    search_fields = ('name', 'subdomain', 'owner__username')
    actions = [export_generic_csv]

@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_percent', 'code_type', 'tenant', 'used_count', 'usage_limit', 'is_active')
    list_filter = ('code_type', 'is_active')
    search_fields = ('code',)
    actions = [export_generic_csv]

@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = ('document_type', 'tenant', 'updated_at')
    list_filter = ('document_type',)

# ================= JADVAL USERLAR UCHUN EXCEL =================
admin.site.unregister(User)
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    actions = [export_generic_csv]

# ================= CONFERENCE ADMIN =================
@admin.register(Conference)
class ConferenceAdmin(admin.ModelAdmin):
    list_display = ('title', 'tenant', 'date', 'is_paid', 'price', 'is_active', 'book_action')
    list_editable = ('is_paid', 'price', 'is_active')
    list_filter = ('tenant', 'is_active')
    filter_horizontal = ('admins',)
    actions = [broadcast_conference, export_generic_csv]
    
    fieldsets = (
        (_("SaaS Sozlamalari"), {
            'fields': ('tenant',) 
        }),
        (_("Asosiy ma'lumotlar"), {
            'fields': ('title', 'description', 'date', 'location', 'is_active', 'admins', 'sections_list')
        }),
        (_('Dizayn va Shablonlar'), {
            'fields': (
                'image',                 
                'cert_background',      
                'invitation_background', 
            )
        }),
        (_('Kitob fayllari'), {
            'fields': ('preface', 'final_book', 'full_book_pdf')
        }),
        (_("Moliyaviy sozlamalar"), {
            'fields': ('is_paid', 'price'),
            'description': _("Agar konferensiya bepul bo'lsa, 'Pullikmi?' belgisini olib tashlang.")
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser: return qs
        return qs.filter(admins=request.user)
        
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not request.user.is_superuser and not change: obj.admins.add(request.user)

    def book_action(self, obj):
        return format_html(
            '<a class="button" href="/book/view/{}" style="background-color: #4CAF50; color: white; padding: 5px 10px; border-radius: 5px; font-weight: bold;">{}</a>',
            obj.id,
            _("Kitobni Boshqarish")
        )
    book_action.short_description = _("Word To'plam")

# ================= ARTICLE ADMIN (GO'ZALLASHTIRILGAN) =================
@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'conference', 'user', 'plag_badge', 'plagiarism_action', 'payment_badge', 'status_badge')
    list_filter = ('status', 'payment_status', 'conference')
    search_fields = ('title', 'user__first_name', 'user__last_name')
    actions = [export_to_csv, export_rinc_xml] # RINC XML shu yerda qo'shildi!
    
    # Admin panelda Maqola oynasini chiroyli guruhlarga bo'lish
    fieldsets = (
        (_("📄 Asosiy Ma'lumotlar"), {
            'fields': ('conference', 'user', 'title', 'abstract', 'file', 'co_authors_info', 'section', 'language')
        }),
        (_("🔎 Ekspertiza va Holat"), {
            # verification_code shu yerga qo'shildi, yo'qolib qolmaydi
            'fields': ('status', 'reviewer', 'review_score', 'reviewer_comment', 'admin_comment', 'plagiarism_score', 'verification_code')
        }),
        (_("💰 Moliyaviy va Nashr"), {
            'fields': ('payment_status', 'payment_receipt', 'doi_number', 'start_page', 'end_page')
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser: return qs
        return qs.filter(conference__admins=request.user)

    def plagiarism_action(self, obj):
        return format_html(
            '<a href="/plagiarism/{}/" style="background: #f59e0b; color: white; padding: 4px 8px; border-radius: 4px; text-decoration: none; font-size: 12px; font-weight: bold;">{}</a>',
            obj.id,
            _("Tekshirish")
        )
    plagiarism_action.short_description = _("Plagiat Tekshiruvi")
    
    def status_badge(self, obj):
        colors = {'pending': 'orange', 'approved': 'green', 'rejected': 'red', 'revision_requested': 'purple'}
        color = colors.get(obj.status, "black")
        return format_html(
            '<span style="color: white; background-color: {}; padding: 3px 8px; border-radius: 4px; font-weight: bold;">{}</span>',
            color,
            obj.get_status_display()
        )
    
    def payment_badge(self, obj):
        colors = {'unpaid': 'red', 'pending': 'orange', 'paid': 'green'}
        color = colors.get(obj.payment_status, "black")
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color,
            obj.get_payment_status_display()
        )

    def plag_badge(self, obj):
        if obj.plagiarism_score is None:
            return format_html('<span>{}</span>', _("Tekshirilmagan"))
        color = "red" if obj.plagiarism_score > 30 else "green"
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}%</span>',
            color,
            obj.plagiarism_score
        )

    def save_model(self, request, obj, form, change):
        if obj.status == 'approved' and not obj.doi_number:
            new_doi = generate_zenodo_doi(obj)
            if new_doi and not str(new_doi).startswith("ERROR"):
                obj.doi_number = new_doi
                messages.success(request, f"Maqolaga muvaffaqiyatli DOI raqam olindi: {new_doi}")
            
            try:
                if hasattr(obj.user, 'profile') and obj.user.profile.telegram_chat_id:
                    xabar = (
                        f"🎉 Tabriklaymiz!\n\nSizning <b>«{obj.title}»</b> maqolangiz tasdiqlandi!"
                    )
                    send_telegram_message(obj.user.profile.telegram_chat_id, xabar)
            except Exception as e:
                print("Telegram xabarida xatolik:", e)
                
        super().save_model(request, obj, form, change)

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'status')
    actions = [export_generic_csv]

@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        if self.model.objects.exists():
            return False
        return True

# ================= TRANZAKSIYALAR VA PROMOKODLAR STATISTIKASI =================
@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('article', 'amount', 'promo_code', 'system', 'status', 'create_time')
    list_filter = ('system', 'status', 'promo_code', 'create_time')
    search_fields = ('article__title', 'transaction_id')
    actions = [export_generic_csv]
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser: 
            return qs
        # Oddiy admin faqat o'zining konferensiyasiga tushgan pullarni ko'radi
        return qs.filter(article__conference__admins=request.user)