"""Repeatable fictional users for local password login and role testing."""
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from learning.models import (
    Attempt, ChildLink, Consent, Course, Enrollment, Exercise, Goal, Lesson,
    Preferences, Profile, SupportRequest,
)
from learning.services import submit_attempt


DEFAULT_PASSWORD = 'Snowly-Test-2026!'
ACCOUNTS = [
    ('test_marko', 'child', 'Марко Тестовий'),
    ('test_sofia', 'child', 'Софія Тестова'),
    ('test_lev', 'child', 'Лев Тестовий'),
    ('test_olena', 'parent', 'Олена Тестова'),
    ('test_dmytro', 'parent', 'Дмитро Тестовий'),
    ('test_anna', 'teacher', 'Анна Тестова'),
    ('test_ihor', 'teacher', 'Ігор Тестовий'),
    ('test_admin', None, 'Адміністратор тестового середовища'),
]


class Command(BaseCommand):
    help = 'Create 8 fictional password accounts, links and learning scenarios. Local demo only.'

    def add_arguments(self, parser):
        parser.add_argument('--password', default=None, help='Shared initial password; defaults to SNOWLY_TEST_PASSWORD or the documented local password.')
        parser.add_argument('--reset-passwords', action='store_true', help='Explicitly reset passwords of previously created test accounts.')

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO_ENABLED:
            raise CommandError('Test users require local demo mode (DJANGO_DEBUG=1, SNOWLY_DEMO=1).')
        password = options.get('password') or os.getenv('SNOWLY_TEST_PASSWORD') or DEFAULT_PASSWORD
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError('; '.join(error.messages)) from error

        User = get_user_model()
        # Do not adopt or reset a pre-existing account just because its name matches.
        for username, role, _ in ACCOUNTS:
            user = User.objects.filter(username=username).first()
            if user:
                profile = Profile.objects.filter(user=user).first()
                admin = role is None
                if (user.email != f'{username}@example.invalid' or not user.is_active
                        or user.is_staff != admin or user.is_superuser != admin
                        or (role and (not profile or profile.role != role))
                        or (admin and profile)):
                    raise CommandError(f'Refusing to modify an unrelated account: {username}.')

        call_command('seed_demo', verbosity=0)
        profiles = {}
        fresh_children = set()
        created_count = 0
        for username, role, name in ACCOUNTS:
            admin = role is None
            user, created = User.objects.get_or_create(username=username, defaults={
                'email': f'{username}@example.invalid',
                'first_name': name.split()[0],
                'is_staff': admin, 'is_superuser': admin,
            })
            if created or options.get('reset_passwords'):
                user.set_password(password)
                user.save(update_fields=['password'])
            created_count += created
            if role:
                profile, _ = Profile.objects.get_or_create(user=user, defaults={'role': role, 'display_name': name})
                profiles[username] = profile
                if role == 'child':
                    Preferences.objects.get_or_create(child=profile)
                    if created:
                        fresh_children.add(username)

        for adult_name, child_names in {
            'test_olena': ['test_marko', 'test_sofia'],
            'test_dmytro': ['test_lev'],
            'test_anna': ['test_marko', 'test_sofia'],
            'test_ihor': ['test_lev'],
        }.items():
            adult = profiles[adult_name]
            for child_name in child_names:
                child = profiles[child_name]
                ChildLink.objects.get_or_create(child=child, adult=adult)
                if adult.role == 'parent':
                    Consent.objects.get_or_create(guardian=adult, child=child, purpose='fictional_test')

        for username, slugs in {
            'test_marko': ['math', 'words', 'science', 'creative'],
            'test_sofia': ['math', 'words'],
            'test_lev': ['math'],
        }.items():
            child = profiles[username]
            for course in Course.objects.filter(slug__in=slugs):
                Enrollment.objects.get_or_create(child=child, course=course)
            for title, target in [('Завершити навчальні уроки', 3), ('Спробувати коротку відповідь', 2)]:
                Goal.objects.get_or_create(child=child, title=title, defaults={'target': target})

        # Each teacher has a separate editable draft for ownership/publication checks.
        for username, slug, title in [
            ('test_anna', 'words', 'Тестова майстерня читання'),
            ('test_ihor', 'math', 'Тестова майстерня лічби'),
        ]:
            lesson, _ = Lesson.objects.get_or_create(author=profiles[username], title=title, defaults={
                'course': Course.objects.get(slug=slug), 'published': False,
                'summary': 'Чернетка для перевірки редактора.',
                'introduction': 'Два предмети та ще один — разом три.', 'position': 100,
            })
            Exercise.objects.get_or_create(lesson=lesson, position=0, defaults={
                'kind': 'text', 'prompt': 'Скільки буде 2 + 1? Напиши число.',
                'answer': '3', 'hint': 'Почни з двох і додай один.',
            })

        if 'test_marko' in fresh_children:
            child = profiles['test_marko']
            for title in ['Слова зимового дня', 'Вода і лід']:
                lesson = Lesson.objects.get(title=title, author__user__username='demo_teacher')
                for exercise in lesson.exercises.all():
                    submit_attempt(child, exercise, exercise.answer)
            exercise = Lesson.objects.get(title='Сніжинки та числа').exercises.first()
            submit_attempt(child, exercise, '4')
            submit_attempt(child, exercise, exercise.answer)
            SupportRequest.objects.create(child=child, need='help')
            SupportRequest.objects.create(child=child, need='repeat', resolved=True)
            child.goals.filter(title='Завершити навчальні уроки').update(achieved=2)
        if 'test_sofia' in fresh_children:
            child = profiles['test_sofia']
            exercise = Lesson.objects.get(title='Сніжинки та числа').exercises.first()
            submit_attempt(child, exercise, exercise.answer)
            SupportRequest.objects.create(child=child, need='time')

        if options.get('verbosity', 1):
            self.stdout.write(self.style.SUCCESS(f'Test users ready: {created_count} created, {len(ACCOUNTS) - created_count} preserved.'))
            for username, role, name in ACCOUNTS:
                self.stdout.write(f'{username:16} {role or "admin":8} {name}')
            self.stdout.write('Use /login/; test_admin can also use /admin/. Existing passwords are preserved unless --reset-passwords is set.')
