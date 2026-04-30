import random
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from conference.models import Article, Conference, Profile
from faker import Faker

class Command(BaseCommand):
    help = "Himoya uchun bazani feyk ma'lumotlar bilan to'ldirish"

    def handle(self, *args, **kwargs):
        fake = Faker('uz_UZ') 
        self.stdout.write(self.style.WARNING("Sehrli tayoqcha ishga tushdi... Ma'lumotlar yozilmoqda 🪄"))

        conf = Conference.objects.first()
        if not conf:
            self.stdout.write(self.style.ERROR("❌ Avval admin paneldan bitta konferensiya yarating!"))
            return

        users_created = []
        for _ in range(50):
            username = fake.user_name() + str(random.randint(10, 999))
            if User.objects.filter(username=username).exists():
                continue
                
            user = User.objects.create_user(
                username=username,
                first_name=fake.first_name(),
                last_name=fake.last_name(),
                email=fake.email(),
                password='password123'
            )
            
            Profile.objects.get_or_create(user=user, defaults={
                'language': random.choice(['uz', 'ru'])
            })
            users_created.append(user)
            
        self.stdout.write(self.style.SUCCESS(f"✅ 50 ta olim/tadqiqotchi yaratildi!"))

        statuses = ['pending', 'approved', 'rejected']
        payment_statuses = ['unpaid', 'paid']
        
        for _ in range(250):
            Article.objects.create(
                user=random.choice(users_created),
                conference=conf,
                title=fake.sentence(nb_words=6).replace('.', ''),
                status=random.choice(statuses),
                payment_status=random.choice(payment_statuses),
            )
            
        self.stdout.write(self.style.SUCCESS(f"✅ 250 ta ilmiy maqola tizimga joylandi!"))
        self.stdout.write(self.style.SUCCESS("🎉 Baza to'ldi! Bosh sahifa va Admin panelni tekshirib ko'ring!"))