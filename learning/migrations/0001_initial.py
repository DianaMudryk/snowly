from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.core.validators import MinValueValidator, MaxValueValidator

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name='Profile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('user', models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.CASCADE, related_name='profile')),
                ('role', models.CharField(max_length=12, choices=[('child', 'Учень'), ('parent', 'Батьки'), ('teacher', 'Викладач')])),
                ('display_name', models.CharField(max_length=80)),
            ],
        ),
        migrations.CreateModel(
            name='ChildLink',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='adult_links')),
                ('adult', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='child_links')),
            ],
        ),
        migrations.AddConstraint(model_name='childlink', constraint=models.UniqueConstraint(fields=['child', 'adult'], name='unique_child_adult')),
        migrations.CreateModel(
            name='Preferences',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.OneToOneField('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='preferences')),
                ('theme', models.CharField(max_length=12, choices=[('winter', 'Зимовий світ'), ('minimal', 'Мінімальний'), ('contrast', 'Високий контраст')], default='winter')),
                ('font_size', models.PositiveSmallIntegerField(default=18, validators=[MinValueValidator(16), MaxValueValidator(28)])),
                ('duration', models.PositiveSmallIntegerField(choices=[(5, '5 хв'), (10, '10 хв'), (15, '15 хв'), (20, '20 хв')], default=10)),
                ('format', models.CharField(max_length=12, choices=[('visual', 'Візуальний'), ('text', 'Текст'), ('audio', 'Аудіо'), ('combined', 'Комбінований')], default='combined')),
                ('hints', models.BooleanField(default=True)),
                ('motion', models.BooleanField(default=False)),
            ],
        ),
        migrations.CreateModel(
            name='Course',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=100)),
                ('slug', models.SlugField(unique=True)),
                ('description', models.TextField()),
                ('color', models.CharField(max_length=12, choices=[('blue', 'Блакитний'), ('green', 'Зелений'), ('amber', 'Бурштиновий'), ('violet', 'Фіолетовий')], default='blue')),
                ('icon', models.CharField(max_length=24, default='book')),
                ('published', models.BooleanField(default=True)),
            ],
        ),
        migrations.CreateModel(
            name='Lesson',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('course', models.ForeignKey('learning.course', on_delete=django.db.models.deletion.CASCADE, related_name='lessons')),
                ('title', models.CharField(max_length=120)),
                ('summary', models.TextField(blank=True)),
                ('introduction', models.TextField()),
                ('visual_description', models.TextField(blank=True)),
                ('duration', models.PositiveSmallIntegerField(default=10, validators=[MinValueValidator(1), MaxValueValidator(60)])),
                ('position', models.PositiveIntegerField(default=0)),
                ('published', models.BooleanField(default=False)),
                ('author', models.ForeignKey('learning.profile', null=True, blank=True, on_delete=django.db.models.deletion.SET_NULL, related_name='authored_lessons')),
            ],
            options={'ordering': ['position', 'pk']},
        ),
        migrations.CreateModel(
            name='Exercise',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('lesson', models.ForeignKey('learning.lesson', on_delete=django.db.models.deletion.CASCADE, related_name='exercises')),
                ('prompt', models.CharField(max_length=300)),
                ('kind', models.CharField(max_length=16, choices=[('choice', 'Вибір відповіді'), ('sequence', 'Послідовність'), ('text', 'Коротка відповідь')], default='choice')),
                ('options', models.JSONField(default=list, blank=True)),
                ('answer', models.CharField(max_length=200)),
                ('hint', models.CharField(max_length=300, blank=True)),
                ('visual_count', models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(12)])),
                ('position', models.PositiveIntegerField(default=0)),
            ],
            options={'ordering': ['position', 'pk']},
        ),
        migrations.CreateModel(
            name='Enrollment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='enrollments')),
                ('course', models.ForeignKey('learning.course', on_delete=django.db.models.deletion.CASCADE)),
            ],
        ),
        migrations.AddConstraint(model_name='enrollment', constraint=models.UniqueConstraint(fields=['child', 'course'], name='unique_enrollment')),
        migrations.CreateModel(
            name='LessonProgress',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='progress_records')),
                ('lesson', models.ForeignKey('learning.lesson', on_delete=django.db.models.deletion.CASCADE)),
                ('completed', models.BooleanField(default=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.AddConstraint(model_name='lessonprogress', constraint=models.UniqueConstraint(fields=['child', 'lesson'], name='unique_lesson_progress')),
        migrations.CreateModel(
            name='Attempt',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='attempts')),
                ('exercise', models.ForeignKey('learning.exercise', on_delete=django.db.models.deletion.CASCADE)),
                ('response', models.CharField(max_length=200)),
                ('correct', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='Goal',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='goals')),
                ('title', models.CharField(max_length=150)),
                ('target', models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(100)])),
                ('achieved', models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])),
            ],
        ),
        migrations.CreateModel(
            name='SupportRequest',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='support_requests')),
                ('need', models.CharField(max_length=12, choices=[('help', 'Мені потрібна допомога'), ('break', 'Хочу зробити перерву'), ('repeat', 'Поясни ще раз'), ('quiet', 'Мені надто голосно'), ('time', 'Мені потрібно більше часу'), ('ready', 'Я готовий продовжити')])),
                ('resolved', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='WorldItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='world_items')),
                ('lesson', models.ForeignKey('learning.lesson', on_delete=django.db.models.deletion.CASCADE)),
                ('title', models.CharField(max_length=80)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.AddConstraint(model_name='worlditem', constraint=models.UniqueConstraint(fields=['child', 'lesson'], name='unique_world_reward')),
        migrations.CreateModel(
            name='Consent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('guardian', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='consents')),
                ('child', models.ForeignKey('learning.profile', on_delete=django.db.models.deletion.CASCADE, related_name='consents_received')),
                ('purpose', models.CharField(max_length=80, default='educational_account')),
                ('granted_at', models.DateTimeField(auto_now_add=True)),
                ('revoked_at', models.DateTimeField(null=True, blank=True)),
            ],
        ),
    ]
