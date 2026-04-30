from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _ 

from .models import Article, Profile

# ================= PAROLNI TIKLASH =================
# ================= PAROLNI TIKLASH =================
class CustomPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({
            'class': 'w-full p-3 border border-slate-300 rounded-xl bg-slate-50 focus:ring-blue-500 focus:border-blue-500 transition',
            'placeholder': _('Elektron pochtangizni kiriting...')
        })

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if not User.objects.filter(email=email).exists():
            raise forms.ValidationError(_("Ushbu elektron pochta tizimda ro'yxatdan o'tmagan!"))
        return email

class CustomSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'w-full p-3 border border-blue-200 rounded-xl bg-blue-50 focus:ring-blue-500 focus:border-blue-500 transition'
            })

    def clean(self):
        cleaned_data = super().clean()
        new_password1 = cleaned_data.get('new_password1')

        if new_password1:
            if self.user.check_password(new_password1):
                self.add_error('new_password1', _("Yangi parol eski parolingiz bilan bir xil bo'lishi mumkin emas!"))
            try:
                validate_password(new_password1, self.user)
            except ValidationError as e:
                self.add_error('new_password1', e)
        return cleaned_data

# ================= RO'YXATDAN O'TISH =================
class RegistrationForm(forms.ModelForm):
    first_name = forms.CharField(label=_("Ismingiz"), widget=forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    last_name = forms.CharField(label=_("Familiyangiz"), widget=forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    email = forms.EmailField(label=_("Elektron pochta"), widget=forms.EmailInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    
    password = forms.CharField(label=_("Parol"), widget=forms.PasswordInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    password_confirm = forms.CharField(label=_("Parolni tasdiqlang"), widget=forms.PasswordInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    
    phone = forms.CharField(label=_("Telefon raqam"), widget=forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl', 'id': 'phone-mask', 'placeholder': '+998 (__) ___-__-__'}))
    status = forms.ChoiceField(label=_("Maqomingiz"), choices=Profile.STATUS_CHOICES, widget=forms.Select(attrs={'class': 'w-full p-3 border rounded-xl'}))
    image = forms.ImageField(label=_("Profil rasmi"), required=False, widget=forms.FileInput(attrs={'class': 'w-full p-3 border rounded-xl'}))
    
    # YANGI: Ofertaga rozilik bildirish (Xavfsizlik va rasmiyatchilik uchun)
    accept_terms = forms.BooleanField(
        required=True, 
        label=_("Ommaviy Oferta shartlariga roziman"),
        error_messages={'required': _("Siz ofertaga rozi bo'lishingiz kerak!")}
    )

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def clean_email(self):
        email = self.cleaned_data.get('email').lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_("Bu elektron pochta allaqachon band qilingan!"))
        buzuq_domenlar = ['@gail.com', '@enail.com', '@gmail.con', '@gmal.com', '@yandex.r']
        for domen in buzuq_domenlar:
            if domen in email:
                raise forms.ValidationError(_("Email manzil xato kiritildi. Ehtimol '{domen}' emasdir?").format(domen=domen))
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        password_confirm = cleaned_data.get("password_confirm")

        if password and password_confirm:
            if password != password_confirm:
                raise forms.ValidationError(_("Parollar bir-biriga mos kelmadi!"))
            try:
                validate_password(password)
            except ValidationError as e:
                self.add_error('password', e)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['email']
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
            Profile.objects.update_or_create(
                user=user,
                defaults={
                    'phone': self.cleaned_data.get('phone'),
                    'status': self.cleaned_data.get('status'),
                    'image': self.cleaned_data.get('image') or 'profiles/default.png'
                }
            )
        return user

# ================= MAQOLA VA PROFIL =================
class ArticleForm(forms.ModelForm):
    section = forms.ChoiceField(choices=[('', _('Konferensiyani tanlang'))], widget=forms.Select(attrs={'class': 'w-full p-3 border rounded-xl', 'id': 'section-select'}))

    class Meta:
        model = Article
        fields = ['conference', 'title', 'section', 'co_authors_info', 'abstract', 'file', 'language']
        widgets = {
            'conference': forms.Select(attrs={'class': 'w-full p-3 border rounded-xl', 'id': 'conf-select'}),
            'title': forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl'}),
            'co_authors_info': forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl', 'placeholder': _('Masalan: Ali (Ustoz)')}),
            'abstract': forms.Textarea(attrs={'class': 'w-full p-3 border rounded-xl', 'rows': 3}),
            'file': forms.FileInput(attrs={'class': 'w-full p-3 border rounded-xl bg-white', 'accept': '.doc,.docx'}), 
        }

class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl'}),
            'last_name': forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl'}),
        }

class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['phone', 'status', 'image']
        widgets = {
            'phone': forms.TextInput(attrs={'class': 'w-full p-3 border rounded-xl', 'id': 'profile-phone-mask'}),
            'status': forms.Select(attrs={'class': 'w-full p-3 border rounded-xl'}),
            'image': forms.FileInput(attrs={'class': 'w-full p-3 border rounded-xl'}),
        }