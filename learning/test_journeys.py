"""Walk real HTML forms, session cookies and CSRF without bypassing authentication."""
from html.parser import HTMLParser
from urllib.parse import urlsplit

from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .management.commands.seed_test_users import DEFAULT_PASSWORD
from .models import Attempt, Lesson, Profile, SupportRequest, WorldItem


class Page(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.links = []
        self.assets = []
        self.csrf = None
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a' and attrs.get('href'):
            self.links.append(attrs['href'])
        if tag in ['img', 'script'] and attrs.get('src'):
            self.assets.append(attrs['src'])
        if tag == 'link' and attrs.get('href'):
            self.assets.append(attrs['href'])
        if tag == 'input' and attrs.get('name') == 'csrfmiddlewaretoken':
            self.csrf = attrs.get('value')


@override_settings(DEMO_ENABLED=True)
class HTMLJourneyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_test_users', verbosity=0)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def post_form(self, page_url, action_url, data):
        page = self.client.get(page_url)
        self.assertEqual(page.status_code, 200)
        token = Page(page).csrf
        self.assertTrue(token, f'Missing CSRF token on {page_url}')
        return self.client.post(action_url, dict(data, csrfmiddlewaretoken=token), follow=True)

    def login(self, username):
        response = self.post_form(reverse('login'), reverse('login'), {'username': username, 'password': DEFAULT_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertIn('_auth_user_id', self.client.session)

    def test_private_navigation_and_local_assets_resolve(self):
        cases = {
            'test_lev': ['child_dashboard', 'catalog', 'world', 'support', 'calm', 'preferences'],
            'test_olena': ['parent_dashboard'],
            'test_anna': ['teacher_dashboard', 'studio', 'new_lesson'],
        }
        for username, pages in cases.items():
            self.login(username)
            for name in pages:
                page = Page(self.client.get(reverse(name)))
                for href in page.links:
                    if href.startswith('/'):
                        with self.subTest(username=username, source=name, href=href):
                            self.assertEqual(self.client.get(href, follow=True).status_code, 200)
                for src in page.assets:
                    with self.subTest(asset=src):
                        self.assertTrue(src.startswith('/static/'))
                        self.assertTrue(finders.find(urlsplit(src).path.removeprefix('/static/')))

    def test_child_parent_support_journey(self):
        self.login('test_lev')
        response = self.post_form(reverse('support'), reverse('send_support'), {'need': 'help'})
        self.assertContains(response, 'Мені потрібна допомога')
        child = Profile.objects.get(user__username='test_lev')
        request = SupportRequest.objects.get(child=child)
        self.login('test_dmytro')
        response = self.post_form(reverse('parent_section', args=['messages']), reverse('resolve_support', args=[request.pk]), {})
        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        self.assertTrue(request.resolved)

    def test_learning_journey_keeps_progress_and_one_reward(self):
        self.login('test_lev')
        lesson = Lesson.objects.get(title='Сніжинки та числа')
        url = reverse('lesson', args=[lesson.pk])
        first = lesson.exercises.first()
        response = self.post_form(url, reverse('answer', args=[lesson.pk, first.pk]), {'response': '4'})
        self.assertContains(response, 'Можеш спробувати ще раз')
        for exercise in lesson.exercises.all():
            response = self.post_form(url, reverse('answer', args=[lesson.pk, exercise.pk]), {'response': exercise.answer})
        self.assertContains(response, 'Урок завершено!')
        child = Profile.objects.get(user__username='test_lev')
        self.assertEqual(child.attempts.count(), 4)
        self.assertEqual(WorldItem.objects.filter(child=child, lesson=lesson).count(), 1)
        self.client.get(reverse('calm'))
        self.assertContains(self.client.get(url), 'Урок завершено!')
        self.assertEqual(Attempt.objects.filter(child=child).count(), 4)

    def test_preferences_are_saved_through_csrf_form(self):
        self.login('test_sofia')
        url = reverse('preferences')
        response = self.post_form(url, url, {'theme': 'contrast', 'font_size': 24, 'duration': 15, 'format': 'text', 'hints': 'on'})
        self.assertContains(response, 'Твій простір налаштовано')
        self.assertContains(self.client.get(reverse('child_dashboard')), 'data-theme="contrast"')
        self.assertContains(response, '--reading-size:24px')
