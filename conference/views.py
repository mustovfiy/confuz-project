import io
import json
import uuid
import base64
import hashlib
import qrcode
import difflib
import requests

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.conf import settings
from django.template.loader import get_template
from django.db.models import Case, When, Value, IntegerField, Count
from django.views.decorators.csrf import csrf_exempt
from django.utils.translation import gettext as _ 

from PyPDF2 import PdfReader, PdfWriter
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, ns
from docxcompose.composer import Composer
from xhtml2pdf import pisa

from django.contrib.auth import login
from django.shortcuts import redirect

# YAngi SaaS modellari qo'shildi
from .models import Conference, Article, Profile, SiteSettings, Transaction, Tenant, PromoCode, LegalDocument
from .forms import RegistrationForm, ArticleForm, UserUpdateForm, ProfileUpdateForm

import google.generativeai as genai
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.contrib.auth.decorators import login_required

# ================== YORDAMCHI VA API FUNKSIYALAR (O'ZGARISHSIZ) ==================
def generate_qr_base64(url):
    qr = qrcode.make(url)
    stream = io.BytesIO()
    qr.save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode('utf-8')

def render_to_pdf_bytes(template_src, context_dict={}):
    template = get_template(template_src)
    html = template.render(context_dict)
    result = io.BytesIO()
    pdf = pisa.pisaDocument(io.BytesIO(html.encode("UTF-8")), result)
    if not pdf.err:
        return result.getvalue()
    return None

def extract_text_from_file(file_field):
    text = ""
    try:
        if file_field.name.endswith('.docx') or file_field.name.endswith('.doc'):
            doc = Document(file_field.path)
            text = " ".join([p.text for p in doc.paragraphs])
        elif file_field.name.endswith('.pdf'):
            reader = PdfReader(file_field.path)
            text = " ".join([page.extract_text() for page in reader.pages if page.extract_text()])
    except Exception:
        pass
    return text

def calculate_similarity(text1, text2):
    if not text1 or not text2:
        return 0
    return difflib.SequenceMatcher(None, text1.lower(), text2.lower()).ratio() * 100

def add_page_number(run):
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(ns.qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText')
    instrText.set(ns.qn('xml:space'), 'preserve')
    instrText.text = "PAGE"
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(ns.qn('w:fldCharType'), 'separate')
    fldChar3 = OxmlElement('w:fldChar')
    fldChar3.set(ns.qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)

def add_toc(paragraph):
    run = paragraph.add_run()
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(ns.qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText')
    instrText.set(ns.qn('xml:space'), 'preserve')
    instrText.text = 'TOC \\o "1-3" \\h \\z \\u'
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(ns.qn('w:fldCharType'), 'separate')
    fldChar3 = OxmlElement('w:fldChar')
    fldChar3.set(ns.qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)

def generate_zenodo_doi(article):
    ZENODO_TOKEN = getattr(settings, 'ZENODO_TOKEN', 'YOUR_ZENODO_TOKEN')
    headers = {"Content-Type": "application/json"}
    params = {'access_token': ZENODO_TOKEN}
    data = {
        'metadata': {
            'title': article.title,
            'upload_type': 'publication',
            'publication_type': 'article',
            'description': article.abstract or "Konferensiya maqolasi",
            'creators': [{'name': article.user.get_full_name()}]
        }
    }
    
    try:
        r = requests.post('https://sandbox.zenodo.org/api/deposit/depositions', params=params, json=data, headers=headers)
        if r.status_code == 201:
            deposition_id = r.json()['id']
            reserved_doi = r.json()['metadata']['prereserve_doi']['doi']
            
            if article.file:
                files = {'file': open(article.file.path, 'rb')}
                requests.post(f'https://sandbox.zenodo.org/api/deposit/depositions/{deposition_id}/files', params=params, files=files)
                
            return reserved_doi
        else:
            return f"ERROR: Zenodo API - {r.status_code} xatolik berdi."
    except Exception as e:
        return f"ERROR: {str(e)}"

# ================== YORDAMCHI (SAAS): SUBDOMENNI ANIQLASH ==================
def get_current_tenant(request):
    """
    Keltirilgan domen (yoki subdomen) orqali bazadan joriy Tashkilotni (Tenant) topadi.
    Agar "tdiu.conf.uz" bo'lsa, "tdiu" ni ajratib oladi va tekshiradi.
    """
    host = request.get_host().split(':')[0] # Portni (masalan :8080) qirqib tashlaymiz
    parts = host.split('.')
    if len(parts) >= 3:
        subdomain = parts[0]
        try:
            return Tenant.objects.get(subdomain=subdomain, is_active=True)
        except Tenant.DoesNotExist:
            return None
    return None

# ================== ASOSIY SAHIFALAR ==================

def home(request):
    current_tenant = get_current_tenant(request)
    
    if current_tenant:
        conferences = Conference.objects.filter(tenant=current_tenant, is_active=True).order_by('-date')
        past_conferences = Conference.objects.filter(tenant=current_tenant, is_active=False).order_by('-date')
        
        total_articles = Article.objects.count() 
        total_conferences_count = conferences.count() + past_conferences.count()
    else:
        conferences = Conference.objects.filter(is_active=True).order_by('-date')
        past_conferences = Conference.objects.filter(is_active=False).order_by('-date')
        
        total_articles = Article.objects.count()
        total_conferences_count = Conference.objects.count()
        
    settings_obj = SiteSettings.objects.first()
    
    total_users = User.objects.count()
    total_partners = 15
    
    return render(request, 'home.html', {
        'conferences': conferences, 
        'past_conferences': past_conferences, 
        'site_settings': settings_obj,
        'current_tenant': current_tenant, 
        
        'article_count': total_articles,
        'user_count': total_users,
        'conference_count': total_conferences_count,
        'partner_count': total_partners,
    })

def register(request):
    current_tenant = get_current_tenant(request)
    
    # Oferta va Maxfiylik siyosatini bazadan chaqirish
    if current_tenant:
        oferta = LegalDocument.objects.filter(tenant=current_tenant, document_type='oferta').first()
        privacy = LegalDocument.objects.filter(tenant=current_tenant, document_type='privacy').first()
    else:
        oferta = LegalDocument.objects.filter(tenant__isnull=True, document_type='oferta').first()
        privacy = LegalDocument.objects.filter(tenant__isnull=True, document_type='privacy').first()

    if request.method == 'POST':
        form = RegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')
    else:
        form = RegistrationForm()
        
    return render(request, 'register.html', {
        'form': form, 
        'oferta': oferta, 
        'privacy': privacy, # YANGI
        'current_tenant': current_tenant
    })

def login_view(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')
        
        try:
            user_obj = User.objects.get(email=email)
            user = authenticate(request, username=user_obj.username, password=password)
        except User.DoesNotExist:
            user = authenticate(request, username=email, password=password)
            
        if user is not None:
            login(request, user)
            return redirect('dashboard')
        else:
            messages.error(request, _("Email yoki parol xato!"))
            
    return render(request, 'login.html', {'current_tenant': get_current_tenant(request)})

def logout_view(request):
    logout(request)
    return redirect('home')

# ================== KABINET VA MAQOLALAR ==================
@login_required
def dashboard(request):
    current_tenant = get_current_tenant(request)
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if not profile.telegram_token:
        profile.telegram_token = str(uuid.uuid4().hex)[:15] 
        profile.save()
        
    # 1. TASHKILOT (SUBDOMEN) IZOLATSIYASI
    if current_tenant:
        conferences = Conference.objects.filter(tenant=current_tenant, is_active=True)
    else:
        conferences = Conference.objects.filter(is_active=True)
        
    conf_sections_dict = {conf.id: conf.get_sections() for conf in conferences}
    conf_sections_json = json.dumps(conf_sections_dict)
    
    ready_books = [c for c in conferences if getattr(c, 'full_book_pdf', False) or getattr(c, 'final_book', False)]

    if request.method == 'POST':
        form = ArticleForm(request.POST, request.FILES)
        
        # MO'JIZA SHU YERDA: Formaga faqat joriy subdomen konferensiyalarini beramiz!
        form.fields['conference'].queryset = conferences
        
        conf_id = request.POST.get('conference')
        
        if conf_id and conf_id.isdigit():
            form.fields['section'].choices = [(s, s) for s in conf_sections_dict.get(int(conf_id), [])]
            
        if form.is_valid():
            art = form.save(commit=False)
            art.user = request.user
            art.save()
            messages.success(request, _("Maqola topshirildi!"))
            return redirect('dashboard')
    else:
        form = ArticleForm()
        # MO'JIZA SHU YERDA: Formaga faqat joriy subdomen konferensiyalarini beramiz!
        form.fields['conference'].queryset = conferences
        
    my_articles = Article.objects.select_related('conference').filter(user=request.user).order_by('-submitted_at')
    
    for art in my_articles:
        if art.co_authors_info:
            art.co_author_list = [name.strip() for name in art.co_authors_info.split(',') if name.strip()]
        else:
            art.co_author_list = []

    return render(request, 'dashboard.html', {
        'form': form, 
        'my_articles': my_articles, 
        'conf_sections': conf_sections_json, 
        'ready_books': ready_books,
        'current_tenant': current_tenant
    })
@login_required
def profile_view(request):
    profile, created = Profile.objects.get_or_create(user=request.user)
    
    if request.method == 'POST':
        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=profile)
        
        if u_form.is_valid() and p_form.is_valid():
            u_form.save()
            p_form.save()
            messages.success(request, _("Profilingiz muvaffaqiyatli yangilandi!"))
            return redirect('profile')
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=profile)
        
    return render(request, 'profile.html', {'u_form': u_form, 'p_form': p_form, 'profile': profile})

@login_required
def edit_article(request, pk):
    article = get_object_or_404(Article, pk=pk, user=request.user)
    
    if article.status != 'rejected':
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = ArticleForm(request.POST, request.FILES, instance=article)
        form.fields['section'].choices = [(s, s) for s in article.conference.get_sections()]
        
        if form.is_valid():
            art = form.save(commit=False)
            art.status = 'pending'
            art.save()
            messages.success(request, _("Maqola qayta yuborildi!"))
            return redirect('dashboard')
    else:
        form = ArticleForm(instance=article)
        form.fields['section'].choices = [(s, s) for s in article.conference.get_sections()]
        
    return render(request, 'edit_article.html', {'form': form})

@login_required
def request_revision(request, pk):
    if request.method == 'POST':
        article = get_object_or_404(Article, pk=pk, user=request.user)
        message = request.POST.get('message')
        
        if message:
            article.status = 'revision_requested'
            article.user_message = message
            article.save()
            messages.success(request, _("Tahrir so'rovingiz adminga yuborildi."))
            
    return redirect('dashboard')

@login_required
def upload_receipt(request, pk):
    article = get_object_or_404(Article, pk=pk, user=request.user)
    
    if request.method == 'POST' and request.FILES.get('receipt'):
        article.payment_receipt = request.FILES['receipt']
        article.payment_status = 'pending'
        article.save()
        messages.success(request, _("To'lov kvitansiyasi muvaffaqiyatli yuklandi! Admin tekshiruvidan so'ng hujjatlar ochiladi."))
        
    return redirect('dashboard')

# ================== PDF YUKLASH VA QR SKANER (O'ZGARISHSIZ) ==================
@login_required
def download_certificate(request, pk):
    article = get_object_or_404(Article.objects.select_related('conference', 'user'), pk=pk, user=request.user, status='approved')
    
    if article.payment_status != 'paid':
        return HttpResponse(_("Hujjatlarni yuklab olish uchun to'lov qilinishi kerak."), status=403)
        
    target_name = request.GET.get('name')
    cert_name = target_name.strip() if target_name else article.user.get_full_name()
    verification_url = request.build_absolute_uri(f"/verify/{article.verification_code}/?type=cert&name={cert_name}")
    
    context = {
        'ism': cert_name,
        'mavzu': article.title,
        'konferensiya': article.conference.title,
        'qr_code': generate_qr_base64(verification_url),
        'bg_path': article.conference.cert_background.path if article.conference.cert_background else None,
        'doi': article.doi_number
    }
    
    pdf_bytes = render_to_pdf_bytes('certificate_pdf.html', context)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Sertifikat_{cert_name}.pdf"'
    
    return response

@login_required
def download_invitation(request, pk):
    article = get_object_or_404(Article.objects.select_related('conference', 'user'), pk=pk, user=request.user)
    
    if article.payment_status != 'paid':
        return HttpResponse(_("Hujjatlarni yuklab olish uchun to'lov qilinishi kerak."), status=403)
        
    verification_url = request.build_absolute_uri(f"/verify/{article.verification_code}/?type=inv")
    
    context = {
        'ism': article.user.get_full_name(),
        'mavzu': article.title,
        'konferensiya': article.conference.title,
        'qr_code': generate_qr_base64(verification_url),
        'bg_path': article.conference.invitation_background.path if article.conference.invitation_background else None
    }
    
    pdf_bytes = render_to_pdf_bytes('invitation_pdf.html', context)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Taklif_xati_{article.user.last_name}.pdf"'
    
    return response

# YANGI: SUPER KO'CHIRMA YUKLASH (Xavfsizlashtirilgan versiya)
@login_required
def download_extract(request, pk):
    article = get_object_or_404(Article, pk=pk, user=request.user, status='approved')
    if article.payment_status != 'paid':
        return HttpResponse(_("To'lov qilinmagan"), status=403)
    if not getattr(article.conference, 'full_book_pdf', None):
        return HttpResponse(_("Kitob hali tayyor emas"), status=404)

    try:
        # PDF ni o'qish jarayoni TRY ichiga olindi (buzuq fayl serverni qulatmasligi uchun)
        reader = PdfReader(article.conference.full_book_pdf.path)
        writer = PdfWriter()
        
        # 1. MUQOVA (Kitobning 1-sahifasi)
        if len(reader.pages) > 0:
            writer.add_page(reader.pages[0])

        # 2. MUNDARIJA (Muallif ismini izlab topamiz)
        author_name = article.user.get_full_name()
        for i in range(1, min(20, len(reader.pages))): 
            text = reader.pages[i].extract_text() or ""
            if author_name in text:
                writer.add_page(reader.pages[i])
                break

        # 3. MAQOLA (Boshlanish va tugash sahifalari)
        if article.start_page and article.end_page:
            for i in range(article.start_page - 1, article.end_page):
                writer.add_page(reader.pages[i])
        
        buffer = io.BytesIO()
        writer.write(buffer)
        buffer.seek(0)
        
        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="Full_Extract_{article.user.last_name}.pdf"'
        return response
        
    except Exception as e:
        # Fayl buzuq bo'lsa, qizil xato o'rniga shu yozuv chiqadi
        return HttpResponse(f"Faylni o'qishda muammo yuz berdi. Admin tizimga haqiqiy va to'g'ri ishlangan PDF fayl yuklaganiga ishonch hosil qiling! (Texnik ma'lumot: {str(e)})", status=500)
def verify_document(request, code):
    article = get_object_or_404(Article.objects.select_related('user', 'conference'), verification_code=code)
    doc_type = request.GET.get('type')
    if not doc_type:
        doc_type = 'cert' if article.status == 'approved' else 'inv'

    if doc_type == 'inv':
        verification_url = request.build_absolute_uri(f"/verify/{article.verification_code}/?type=inv")
        context = {
            'ism': article.user.get_full_name(),
            'mavzu': article.title,
            'konferensiya': article.conference.title,
            'qr_code': generate_qr_base64(verification_url),
            'bg_path': article.conference.invitation_background.path if article.conference.invitation_background else None
        }
        pdf_bytes = render_to_pdf_bytes('invitation_pdf.html', context)
        filename = f"Taklif_xati_{article.user.last_name}.pdf"
    else:
        if article.status != 'approved':
            return HttpResponse(_("Sertifikat hali tasdiqlanmagan."), status=403)
        target_name = request.GET.get('name')
        cert_name = target_name.strip() if target_name else article.user.get_full_name()
        verification_url = request.build_absolute_uri(f"/verify/{article.verification_code}/?type=cert&name={cert_name}")
        context = {
            'ism': cert_name,
            'mavzu': article.title,
            'konferensiya': article.conference.title,
            'qr_code': generate_qr_base64(verification_url),
            'bg_path': article.conference.cert_background.path if article.conference.cert_background else None,
            'doi': article.doi_number
        }
        pdf_bytes = render_to_pdf_bytes('certificate_pdf.html', context)
        filename = f"Sertifikat_{cert_name}.pdf"

    if pdf_bytes:
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response
    else:
        return HttpResponse(_("Hujjatni yuklashda xatolik yuz berdi."), status=500)

# ================== AVTOMATIK WORD KITOB YIG'ISH (O'ZGARISHSIZ) ==================
@staff_member_required
def generate_book(request, conf_id):
    conf = get_object_or_404(Conference, pk=conf_id)
    articles = Article.objects.select_related('user').filter(
        conference=conf, status='approved'
    ).annotate(
        lang_order=Case(
            When(language='uz', then=Value(1)),
            When(language='ru', then=Value(2)),
            When(language='en', then=Value(3)),
            default=Value(4),
            output_field=IntegerField()
        )
    ).order_by('lang_order', 'section')

    master_doc = Document()
    
    styles = master_doc.styles
    for style_name in ['Heading 1', 'Heading 2']:
        style = styles[style_name]
        style.font.name = 'Times New Roman'
        style.font.color.rgb = RGBColor(0, 0, 0)

    section = master_doc.sections[0]
    footer = section.footer
    footer_para = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number(footer_para.add_run())

    if conf.image:
        try:
            master_doc.add_picture(conf.image.path, width=Inches(6.0))
        except Exception:
            pass
    
    master_doc.add_heading(conf.title, 0).alignment = WD_ALIGN_PARAGRAPH.CENTER
    master_doc.add_heading("ILMIY MAQOLALAR TO'PLAMI", 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    site_link = master_doc.add_paragraph()
    site_link.alignment = WD_ALIGN_PARAGRAPH.CENTER
    site_run = site_link.add_run("\nRasmiy veb-sayt: www.konferensiya.uz")
    site_run.font.bold = True
    site_run.font.size = Pt(12)
    master_doc.add_page_break()

    if getattr(conf, 'description', None):
        master_doc.add_heading("KIRISH SO'ZI", level=1).alignment = WD_ALIGN_PARAGRAPH.CENTER
        intro_para = master_doc.add_paragraph(conf.description)
        intro_para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        master_doc.add_page_break()

    master_doc.add_heading("MUNDARIJA", 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    toc_para = master_doc.add_paragraph()
    add_toc(toc_para) 
    master_doc.add_paragraph("(Diqqat: Mundarija va sahifalar raqami to'liq chiqishi uchun Word'da shu yozuv ustiga o'ng tugmani bosib 'Update Field / Обновить поле' qiling)")
    master_doc.add_page_break()
    
    groups = {}
    lang_names = {'uz': "O'ZBEK TILI", 'ru': "РУССКИЙ ЯЗЫК", 'en': "ENGLISH"}
    
    for art in articles:
        lang_title = lang_names.get(getattr(art, 'language', 'uz'), "BOSHQA")
        group_key = f"{lang_title} - {art.section}"
        
        if group_key not in groups:
            groups[group_key] = []
        groups[group_key].append(art)

    composer = Composer(master_doc)
    article_counter = 1
    
    for g_key, arts in groups.items():
        if not arts: 
            continue
            
        sec_doc = Document()
        sec_para = sec_doc.add_paragraph(style='Heading 1')
        sec_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sec_run = sec_para.add_run(f"\n{g_key.upper()} SHO'BASI\n")
        sec_run.font.name = 'Times New Roman'
        sec_run.font.size = Pt(18)
        sec_run.bold = True
        sec_run.font.color.rgb = RGBColor(25, 25, 112)
        composer.append(sec_doc)
        
        for art in arts:
            if art.file:
                try:
                    sub_doc = Document(art.file.path)
                    title_doc = Document()
                    title_para = title_doc.add_paragraph(style='Heading 2')
                    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    
                    author_run = title_para.add_run(f"{article_counter}. {art.user.get_full_name()}")
                    author_run.bold = True
                    author_run.font.color.rgb = RGBColor(0, 0, 0)
                    author_run.font.size = Pt(14)
                    
                    if getattr(art, 'doi_number', None):
                        doi_run = title_para.add_run(f"\nDOI: {art.doi_number}")
                        doi_run.italic = True
                        doi_run.bold = False
                        doi_run.font.color.rgb = RGBColor(0, 0, 0)
                        doi_run.font.size = Pt(12)
                        
                    title_run = title_para.add_run(f"\n{art.title}")
                    title_run.bold = True
                    title_run.font.color.rgb = RGBColor(0, 0, 0)
                    title_run.font.size = Pt(14)
                    
                    composer.append(title_doc)
                    composer.append(sub_doc)
                    
                    space = Document()
                    space.add_paragraph("\n" + "="*50 + "\n")
                    composer.append(space)
                    
                    article_counter += 1
                except Exception:
                    pass
                
    doc_io = io.BytesIO()
    composer.save(doc_io)
    doc_io.seek(0)
    
    response = HttpResponse(doc_io.read(), content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = f'attachment; filename="{conf.title}_Kitob.docx"'
    return response

@staff_member_required
def admin_book_view(request, conf_id):
    conf = get_object_or_404(Conference, pk=conf_id)
    articles = Article.objects.filter(conference=conf, status='approved').annotate(
        lang_order=Case(
            When(language='uz', then=Value(1)),
            When(language='ru', then=Value(2)),
            When(language='en', then=Value(3)),
            default=Value(4),
            output_field=IntegerField()
        )
    ).order_by('lang_order', 'section')
    
    return render(request, 'admin_book.html', {'conf': conf, 'articles': articles})

# ================== TAQRIZCHI, PLAGIAT VA DOI ==================
@login_required
def check_plagiarism(request, pk):
    article = get_object_or_404(Article, pk=pk)
    other_articles = Article.objects.filter(conference=article.conference).exclude(pk=article.pk)
    
    my_text = extract_text_from_file(article.file)
    if not my_text.strip():
        my_text = article.abstract 
        
    max_sim = 0
    for other in other_articles:
        other_text = extract_text_from_file(other.file)
        if not other_text.strip():
            other_text = other.abstract
            
        sim = calculate_similarity(my_text, other_text)
        if sim > max_sim:
            max_sim = sim
            
    article.plagiarism_score = int(max_sim)
    article.save()
    messages.info(request, _("Antiplagiat: '{title}' uchun {score}% o'xshashlik aniqlandi.").format(title=article.title, score=int(max_sim)))
        
    previous_page = request.META.get('HTTP_REFERER')
    if previous_page:
        return redirect(previous_page)
    return redirect('reviewer_dashboard')

@login_required
def reviewer_dashboard(request):
    try:
        assigned_articles = Article.objects.filter(reviewer=request.user).order_by('-submitted_at')
    except Exception:
        assigned_articles = []
        messages.error(request, _("Taqrizchilar tizimi xatosi."))
    
    if request.method == 'POST':
        article_id = request.POST.get('article_id')
        score = request.POST.get('score')
        comment = request.POST.get('comment')
        action = request.POST.get('action') 
        
        try:
            article = Article.objects.get(id=article_id, reviewer=request.user)
            
            if score:
                article.review_score = int(score)
            if comment:
                article.reviewer_comment = comment
            
            if action == 'approve': 
                article.status = 'approved'
                article.admin_comment = comment
                
                if not article.doi_number:
                    new_doi = generate_zenodo_doi(article)
                    if new_doi and not new_doi.startswith("ERROR"):
                        article.doi_number = new_doi
                        messages.success(request, _("Maqolaga muvaffaqiyatli DOI raqam olindi: {doi}").format(doi=new_doi))
                    else:
                        error_msg = new_doi if new_doi else "Noma'lum xato"
                        messages.error(request, _("Zenodo DOI olishda xatolik: {error}").format(error=error_msg))
                        
            elif action == 'reject':
                article.status = 'rejected'
                article.admin_comment = comment
            
            article.save()
            messages.success(request, _("'{title}' maqolasi muvaffaqiyatli baholandi!").format(title=article.title))
            
        except Exception as e:
            messages.error(request, _("Dastur xatosi yuz berdi: {error}").format(error=str(e)))
            
        return redirect('reviewer_dashboard')
        
    return render(request, 'reviewer_dashboard.html', {'articles': assigned_articles})

# ================== ADMIN STATISTIKA DASHBOARD ==================
@staff_member_required
def admin_statistics(request):
    current_tenant = get_current_tenant(request)
    
    # Tashkilotga moslab filtrlash
    if current_tenant:
        total_articles = Article.objects.filter(conference__tenant=current_tenant).count()
        approved_articles = Article.objects.filter(conference__tenant=current_tenant, status='approved').count()
        pending_articles = Article.objects.filter(conference__tenant=current_tenant, status='pending').count()
        total_paid_count = Article.objects.filter(conference__tenant=current_tenant, payment_status='paid').count()
        conf_stats = Conference.objects.filter(tenant=current_tenant).annotate(art_count=Count('article'))
        section_stats = Article.objects.filter(conference__tenant=current_tenant).values('section').annotate(count=Count('id')).order_by('-count')
    else:
        total_articles = Article.objects.count()
        approved_articles = Article.objects.filter(status='approved').count()
        pending_articles = Article.objects.filter(status='pending').count()
        total_paid_count = Article.objects.filter(payment_status='paid').count()
        conf_stats = Conference.objects.annotate(art_count=Count('article'))
        section_stats = Article.objects.values('section').annotate(count=Count('id')).order_by('-count')
    
    total_revenue = total_paid_count * 50000 

    context = {
        'total_articles': total_articles,
        'approved_articles': approved_articles,
        'pending_articles': pending_articles,
        'total_paid_count': total_paid_count,
        'total_revenue': total_revenue,
        'conf_stats': conf_stats,
        'section_stats': section_stats,
    }
    return render(request, 'admin/statistics.html', context)

# ================== TELEGRAM BOT WEBHOOK (O'ZGARISHSIZ) ==================
def send_telegram_message(chat_id, text, reply_markup=None):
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

import json
import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

# PDF faylni to'g'ridan-to'g'ri Telegramga yuklash uchun yordamchi funksiya
def send_telegram_file(chat_id, file_path, caption=""):
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendDocument"
    try:
        with open(file_path, 'rb') as f:
            requests.post(url, data={'chat_id': chat_id, 'caption': caption}, files={'document': f})
    except Exception as e:
        print("Fayl yuborishda xatolik:", e)

import json
import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.contrib.auth import authenticate

def send_telegram_message(chat_id, text, reply_markup=None):
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}
    if reply_markup:
        payload['reply_markup'] = reply_markup
    requests.post(url, json=payload)

@csrf_exempt
def telegram_webhook(request):
    if request.method == 'POST':
        try:
            update = json.loads(request.body.decode('utf-8'))
            
            # TILLAR UCHUN CALLBACK
            if 'callback_query' in update:
                call = update['callback_query']
                chat_id = str(call['message']['chat']['id'])
                lang = call['data'].split('_')[1]
                msg = "✅ Til muvaffaqiyatli o'zgartirildi!" if lang == 'uz' else "✅ Язык успешно изменен!"
                send_telegram_message(chat_id, msg)
                return JsonResponse({"status": "ok"})

            if 'message' in update:
                chat_id = str(update['message']['chat']['id'])
                text = update['message'].get('text', '')

                profile = Profile.objects.filter(telegram_chat_id=chat_id).first()

                # ASOSIY MENYU
                main_menu = {
                    "keyboard": [
                        [{"text": "📄 Mening maqolalarim"}, {"text": "📥 Hujjatlarni yuklab olish"}],
                        [{"text": "⏳ Navbatimni ko'rish"}, {"text": "🌐 Saytga kirish"}],
                        [{"text": "⚙️ Tilni o'zgartirish"}, {"text": "📞 Bog'lanish"}]
                    ], "resize_keyboard": True
                }

                # 1. BOTGA LOGIN/PAROL BILAN KIRISH
                if text.startswith('/login'):
                    parts = text.split()
                    if len(parts) == 3:
                        username = parts[1]
                        password = parts[2]
                        user = authenticate(username=username, password=password)
                        if user:
                            p, _ = Profile.objects.get_or_create(user=user)
                            p.telegram_chat_id = chat_id
                            p.save()
                            send_telegram_message(chat_id, f"✅ Tizimga muvaffaqiyatli kirdingiz, <b>{user.first_name}</b>!", main_menu)
                        else:
                            send_telegram_message(chat_id, "❌ Login yoki parol xato.")
                    else:
                        send_telegram_message(chat_id, "📝 Iltimos, /login email parolingiz shaklida yozing.")

                # 2. START VA TOKEN
                elif text.startswith('/start'):
                    parts = text.split()
                    if len(parts) > 1:
                        token = parts[1]
                        p = Profile.objects.filter(telegram_token=token).first()
                        if p:
                            p.telegram_chat_id = chat_id
                            p.save()
                            send_telegram_message(chat_id, f"✅ Salom <b>{p.user.first_name}</b>! Akkauntingiz ulandi.", main_menu)
                    else:
                        msg = "Salom! Botga ulanish uchun saytdagi havoladan kiring yoki:\n👉 <b>/login username parol</b> deb yozing."
                        send_telegram_message(chat_id, msg, main_menu)

                # 3. MAQOLALAR
                elif profile and text == "📄 Mening maqolalarim":
                    arts = Article.objects.filter(user=profile.user)
                    if arts.exists():
                        msg = "📝 <b>Maqolalaringiz:</b>\n\n"
                        for a in arts:
                            msg += f"▪️ {a.title}\n💡 Holati: {a.get_status_display()}\n\n"
                        send_telegram_message(chat_id, msg, main_menu)
                    else:
                        send_telegram_message(chat_id, "Sizda hali maqolalar yo'q.", main_menu)

                # 4. NAVBATNI KO'RISH
                elif profile and text == "⏳ Navbatimni ko'rish":
                    pending_arts = Article.objects.filter(status='pending').order_by('submitted_at')
                    my_arts = pending_arts.filter(user=profile.user)
                    
                    if my_arts.exists():
                        msg = "⏳ <b>Sizning navbatingiz:</b>\n\n"
                        all_pending_list = list(pending_arts)
                        for a in my_arts:
                            position = all_pending_list.index(a) + 1
                            msg += f"📄 {a.title}\nNavbatda: <b>{position} - o'rinda</b> turibdi.\n\n"
                        send_telegram_message(chat_id, msg, main_menu)
                    else:
                        send_telegram_message(chat_id, "Sizda tekshiruv kutayotgan maqola yo'q.", main_menu)

                # 5. HUJJATLAR (SERTIFIKAT, TAKLIF XATI)
                elif profile and text == "📥 Hujjatlarni yuklab olish":
                    arts = Article.objects.filter(user=profile.user, status='approved', payment_status='paid')
                    if arts.exists():
                        domain = f"https://{request.get_host()}"
                        for a in arts:
                            inline_keys = {
                                "inline_keyboard": [
                                    [{"text": "✉️ Taklif xati", "url": f"{domain}/invitation/{a.id}/"}],
                                    [{"text": "🎓 Sertifikat", "url": f"{domain}/certificate/{a.id}/"}],
                                    [{"text": "📑 Super Ko'chirma", "url": f"{domain}/extract/{a.id}/"}]
                                ]
                            }
                            send_telegram_message(chat_id, f"📄 <b>{a.title}</b> hujjatlari:", inline_keys)
                    else:
                        send_telegram_message(chat_id, "Tasdiqlangan va to'langan maqolalar yo'q.", main_menu)

                # 6. SEHRLI LOGIN
                elif profile and text == "🌐 Saytga kirish":
                    magic_url = f"https://{request.get_host()}/bot-login/{profile.telegram_token}/"
                    inline_btn = {"inline_keyboard": [[{"text": "🚀 Kabinetga kirish", "url": magic_url}]]}
                    send_telegram_message(chat_id, "👇 Parolsiz kabinetga kirish tugmasi:", inline_btn)

                # 7. TIL VA ALOQA
                elif text == "⚙️ Tilni o'zgartirish":
                    inline_btn = {
                        "inline_keyboard": [
                            [{"text": "🇺🇿 O'zbekcha", "callback_data": "lang_uz"}, {"text": "🇷🇺 Русский", "callback_data": "lang_ru"}]
                        ]
                    }
                    send_telegram_message(chat_id, "Tilni tanlang:", inline_btn)

                elif text == "📞 Bog'lanish":
                    send_telegram_message(chat_id, "👤 Admin: @mustovfiy\n📞 Tel: +998 99 999 46 86", main_menu)

        except Exception as e:
            print("Webhook xatosi:", e)
            
    return JsonResponse({"status": "ok"})

# ================= 1. KASSA APPARATI (PROMOKOD VA TO'LOVGA YO'NALTIRISH) =================
@login_required
def make_payment(request, article_id, system):
    article = get_object_or_404(Article, id=article_id, user=request.user)
    
    if article.status != 'approved' or article.payment_status == 'paid':
        messages.error(request, _("Bu maqola uchun to'lov qilib bo'lmaydi."))
        return redirect('dashboard')

    amount = article.conference.price
    applied_promo = None
    
    # 1. Promokodni tekshiramiz
    user_promo_code = request.GET.get('promo_code', '').strip()
    if user_promo_code:
        try:
            promo = PromoCode.objects.get(code=user_promo_code, code_type='b2c')
            if promo.is_valid():
                # Subdomen (Tenant) tekshiruvi: 
                # Agar promokod ma'lum bir tashkilotga tegishli bo'lsa va bu maqola boshqa konferensiyada bo'lsa ishlamaydi
                if promo.tenant and article.conference.tenant != promo.tenant:
                    messages.warning(request, _("Bu promokod boshqa tashkilotga tegishli."))
                else:
                    # Chegirmani hisoblaymiz
                    discount_amount = (amount * promo.discount_percent) // 100
                    amount = max(0, amount - discount_amount)
                    applied_promo = promo
            else:
                messages.warning(request, _("Promokod muddati tugagan yoki noto'g'ri."))
        except PromoCode.DoesNotExist:
            messages.warning(request, _("Bunday promokod mavjud emas."))

    # 2. Tranzaksiyani yaratamiz
    transaction = Transaction.objects.create(
        article=article,
        amount=amount,
        promo_code=applied_promo,
        system=system,
        status='pending'
    )
    
    # Agar 100% chegirma bo'lsa (summa 0 bo'lsa) darhol to'langan qilib yuboramiz
    if amount == 0:
        transaction.status = 'paid'
        transaction.save()
        article.payment_status = 'paid'
        article.save()
        if applied_promo:
            applied_promo.used_count += 1
            applied_promo.save()
        messages.success(request, _("Promokod orqali maqola 100% bepul to'landi!"))
        return redirect('dashboard')
    
    if system == 'click':
        MERCHANT_ID = getattr(settings, 'CLICK_MERCHANT_ID', '12345')
        SERVICE_ID = getattr(settings, 'CLICK_SERVICE_ID', '67890')
        url = f"https://my.click.uz/services/pay?service_id={SERVICE_ID}&merchant_id={MERCHANT_ID}&amount={amount}&transaction_param={transaction.id}"
        return redirect(url)
        
    elif system == 'payme':
        payme_amount = amount * 100
        MERCHANT_ID = getattr(settings, 'PAYME_MERCHANT_ID', 'sizning_payme_merchant_idingiz')
        string_to_encode = f"m={MERCHANT_ID};ac.order_id={transaction.id};a={payme_amount}"
        encoded_string = base64.b64encode(string_to_encode.encode('utf-8')).decode('utf-8')
        url = f"https://checkout.paycom.uz/{encoded_string}"
        return redirect(url)

    return redirect('dashboard')

# ================= 2. KASSIR (CLICK WEBHOOK - QISMAN YANGILANDI) =================
@csrf_exempt
def click_webhook(request):
    if request.method == 'POST':
        click_trans_id = request.POST.get('click_trans_id')
        service_id = request.POST.get('service_id')
        merchant_trans_id = request.POST.get('merchant_trans_id')
        amount = request.POST.get('amount')
        action = request.POST.get('action')
        error = request.POST.get('error')
        sign_time = request.POST.get('sign_time')
        sign_string = request.POST.get('sign_string')

        SECRET_KEY = getattr(settings, 'CLICK_SECRET_KEY', 'Sizning_Click_Secret_Keyingiz')

        text_to_sign = f"{click_trans_id}{service_id}{SECRET_KEY}{merchant_trans_id}{amount}{action}{sign_time}"
        my_sign = hashlib.md5(text_to_sign.encode('utf-8')).hexdigest()

        if my_sign != sign_string:
            return JsonResponse({'error': -1, 'error_note': 'Xato: Raqamli imzo mos tushmadi'})

        if error == '0':
            try:
                transaction = Transaction.objects.get(id=merchant_trans_id)
                
                if float(amount) != float(transaction.amount):
                    return JsonResponse({'error': -2, 'error_note': 'Xato: To\'lov summasi noto\'g\'ri'})

                if action == '0':
                    return JsonResponse({
                        'click_trans_id': click_trans_id, 
                        'merchant_trans_id': merchant_trans_id, 
                        'merchant_prepare_id': merchant_trans_id, 
                        'error': 0, 
                        'error_note': 'Success'
                    })
                
                elif action == '1' and transaction.status != 'paid':
                    transaction.status = 'paid'
                    transaction.save()

                    article = transaction.article
                    article.payment_status = 'paid'
                    article.save()

                    # Agar Promokod ishlatilgan bo'lsa uning statistikasini oshiramiz
                    if transaction.promo_code:
                        transaction.promo_code.used_count += 1
                        transaction.promo_code.save()

                    if hasattr(article.user, 'profile') and article.user.profile.telegram_chat_id:
                        msg = (f"✅ <b>TO'LOV QABUL QILINDI!</b>\n\n"
                               f"Hurmatli {article.user.first_name},\n"
                               f"<b>«{article.title}»</b> maqolasi uchun to'lov muvaffaqiyatli o'tdi.")
                        try:
                            send_telegram_message(article.user.profile.telegram_chat_id, msg)
                        except:
                            pass

                    return JsonResponse({
                        'click_trans_id': click_trans_id, 
                        'merchant_trans_id': merchant_trans_id, 
                        'merchant_confirm_id': merchant_trans_id, 
                        'error': 0, 
                        'error_note': 'Success'
                    })

            except Transaction.DoesNotExist:
                return JsonResponse({'error': -5, 'error_note': 'Tranzaksiya topilmadi'})

    return JsonResponse({'error': -3, 'error_note': 'Faqat POST ruxsat etilgan'})

def bot_login(request, token):
    profile = Profile.objects.filter(telegram_token=token).first()
    if profile and profile.user:
        login(request, profile.user, backend='django.contrib.auth.backends.ModelBackend')
        return redirect('dashboard')
    return redirect('login')

    #AI miyyasi

@login_required
@login_required
def ai_assistant(request):
    if request.method == 'POST':
        topic = request.POST.get('topic')
        if not topic:
            return JsonResponse({'success': False, 'error': "Mavzuni kiritmadingiz!"})
        
        try:
            # 1. API ni sozlaymiz
            genai.configure(api_key=settings.GEMINI_API_KEY)
            
            # 2. ENG ZO'R YECHIM: Ishlaydigan modelni API'ning o'zidan qidirib topamiz
            ishlaydigan_model = None
            for m in genai.list_models():
                if 'generateContent' in m.supported_generation_methods:
                    ishlaydigan_model = m.name # Masalan: 'models/gemini-1.5-flash'
                    break
            
            if not ishlaydigan_model:
                return JsonResponse({'success': False, 'error': "API kalitingizda ochiq model topilmadi."})

            # 3. Topilgan modelga ulanamiz
            model = genai.GenerativeModel(ishlaydigan_model)
            
            # 4. Prompt (Buyruq)
            prompt = f"""
            Men ilmiy konferensiya uchun maqola yozmoqchiman. 
            Mavzu: "{topic}". 
            Iltimos, menga quyidagilarni O'zbek tilida, ilmiy uslubda chiroyli qilib yozib ber:
            1. Maqolaning qisqacha annotatsiyasi (Abstract) - 3-4 gap.
            2. Maqola rejasi (Mundarija).
            3. 5-6 ta Kalit so'zlar (Keywords).
            
            Muhim: Natijani faqat HTML formatda (<b>, <br>, <ul>, <li> teglaridan foydalanib) qaytar. Markdown yoki yulduzchalardan foydalanma.
            """
            
            # 5. Javobni olamiz
            response = model.generate_content(prompt)
            return JsonResponse({'success': True, 'result': response.text})
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
            
    # GET so'rov uchun sahifani ko'rsatish
    return render(request, 'ai_assistant.html')