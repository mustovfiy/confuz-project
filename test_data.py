import os
import django
import random
from faker import Faker

# Django muhitini ulash (core.settings o'rniga o'z papkangiz nomini yozing, agar core bo'lmasa)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings') 
django.setup()

from django.contrib.auth.models import User
from conference.models import Conference, Article, Profile

fake = Faker('uz_UZ') # O'zbek ismlari va ma'lumotlari uchun

def create_fake_data():
    print("🚀 Fake ma'lumotlar bazaga yozilishni boshladi. Iltimos kuting...")

    # 1. Bitta yirik Konferensiya yaratamiz
    conf, created = Conference.objects.get_or_create(
        title="Global Innovatsiyalar va Ilm-fan - 2026",
        date=fake.future_datetime(),
        location="Toshkent, O'zbekiston (Online/Offline)",
        sections_list="IT va Dasturlash, Iqtisodiyot, Tibbiyot, Pedagogika",
        description="Bu sun'iy intellekt va kelajak texnologiyalariga bag'ishlangan yirik xalqaro konferensiya.",
        is_active=True
    )
    print(f"✅ Konferensiya yaratildi: {conf.title}")

    sections = conf.get_sections()
    languages = ['uz', 'ru', 'en']
    statuses = ['pending', 'approved', 'rejected', 'revision_requested']
    payment_statuses = ['unpaid', 'pending', 'paid']

    # 2. 50 ta foydalanuvchi va maqolalar yaratamiz
    total_articles = 0
    for i in range(50):
        # User yaratish
        first_name = fake.first_name()
        last_name = fake.last_name()
        username = f"user_{fake.unique.random_int(min=10000, max=99999)}"
        email = fake.email()

        user = User.objects.create_user(username=username, email=email, password='password123', first_name=first_name, last_name=last_name)

        # Profile yaratish
        Profile.objects.filter(user=user).update(
            phone=fake.phone_number(), 
            status=random.choice(['student', 'teacher', 'researcher'])
        )

        # Har bir foydalanuvchi 1 dan 3 tagacha tasodifiy maqola topshiradi
        for _ in range(random.randint(1, 3)):
            status = random.choice(statuses)
            # Agar tasdiqlanmagan bo'lsa, to'lov qila olmaydi
            payment_status = random.choice(payment_statuses) if status == 'approved' else 'unpaid'

            article = Article.objects.create(
                conference=conf,
                user=user,
                title=fake.sentence(nb_words=6).replace('.', ''),
                abstract=fake.paragraph(nb_sentences=3),
                section=random.choice(sections),
                language=random.choice(languages),
                status=status,
                payment_status=payment_status,
                co_authors_info=f"{fake.last_name()} {fake.first_name()}" if random.choice([True, False]) else "",
            )

            # Agar maqola tasdiqlangan bo'lsa, real ko'rinishi uchun ball va plagiat foizini qo'shamiz
            if status == 'approved':
                article.plagiarism_score = random.randint(0, 25)
                article.review_score = random.randint(70, 100)
                article.start_page = random.randint(1, 100)
                article.end_page = article.start_page + random.randint(2, 5)
                # Agar to'lov ham o'tgan bo'lsa, Fake DOI beramiz
                if payment_status == 'paid':
                    article.doi_number = f"10.5281/zenodo.{random.randint(1000000, 9999999)}"
                article.save()
            
            total_articles += 1

    print(f"🎉 Barcha ma'lumotlar muvaffaqiyatli yaratildi! (50 ta muallif va {total_articles} ta maqola)")

if __name__ == '__main__':
    create_fake_data()