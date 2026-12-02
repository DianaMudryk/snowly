from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from .management.commands.seed_test_users import ACCOUNTS, DEFAULT_PASSWORD
from .models import (
    Attempt, ChildLink, Consent, Course, Enrollment, Exercise, Goal, Lesson,
    LessonProgress, Preferences, Profile, SupportRequest, WorldItem,
)


@override_settings(DEMO_ENABLED=True)
class DemoSeedTests(TestCase):
    def test_sample_progress_and_content_are_repeatable(self):
        call_command('seed_demo', sample_progress=True, verbosity=0)
        models = [get_user_model(), Profile, ChildLink, Preferences, Course, Lesson,
                  Exercise, Enrollment, Goal, Consent, Attempt, LessonProgress,
                  WorldItem, SupportRequest]
        counts = [model.objects.count() for model in models]
        call_command('seed_demo', sample_progress=True, verbosity=0)
        self.assertEqual(counts, [model.objects.count() for model in models])
        self.assertEqual(Lesson.objects.filter(published=True).count(), 10)
        self.assertEqual(Exercise.objects.count(), 24)
        self.assertSetEqual(set(Exercise.objects.values_list('kind', flat=True)), {'text', 'choice', 'sequence'})
        self.assertEqual(LessonProgress.objects.filter(completed=True).count(), 1)
        self.assertEqual(WorldItem.objects.count(), 1)
        for exercise in Exercise.objects.all():
            exercise.full_clean()

    @override_settings(DEMO_ENABLED=False)
    def test_disabled_seeds_do_not_write(self):
        for command in ['seed_demo', 'seed_test_users']:
            with self.assertRaises(CommandError):
                call_command(command, verbosity=0)
        self.assertFalse(get_user_model().objects.exists())
        self.assertFalse(Course.objects.exists())

    def test_conflicting_demo_user_rolls_back(self):
        get_user_model().objects.create_user('demo_parent', password='existing-account-123')
        with self.assertRaises(CommandError):
            call_command('seed_demo', verbosity=0)
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertFalse(Profile.objects.exists())


@override_settings(DEMO_ENABLED=True)
class PasswordAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_test_users', verbosity=0)

    def test_all_password_logins_and_admin(self):
        for username, role, _ in ACCOUNTS:
            with self.subTest(username=username):
                self.client.logout()
                response = self.client.post(reverse('login'), {'username': username, 'password': DEFAULT_PASSWORD}, follow=True)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.client.session['_auth_user_id'], str(get_user_model().objects.get(username=username).pk))
                expected = {'child': 'child_dashboard', 'parent': 'parent_dashboard', 'teacher': 'teacher_dashboard', None: 'admin:index'}[role]
                self.assertEqual(response.request['PATH_INFO'], reverse(expected))

    def test_scenarios_and_family_boundaries(self):
        marko = Profile.objects.get(user__username='test_marko')
        sofia = Profile.objects.get(user__username='test_sofia')
        lev = Profile.objects.get(user__username='test_lev')
        olena = Profile.objects.get(user__username='test_olena')
        anna = Profile.objects.get(user__username='test_anna')
        self.assertEqual(marko.progress_records.filter(completed=True).count(), 2)
        self.assertEqual(sofia.attempts.count(), 1)
        self.assertFalse(lev.attempts.exists())
        for adult in [olena, anna]:
            self.assertSetEqual(set(adult.child_links.values_list('child_id', flat=True)), {marko.pk, sofia.pk})
            self.client.force_login(adult.user)
            page = 'parent_dashboard' if adult.role == 'parent' else 'teacher_dashboard'
            self.assertEqual(self.client.get(reverse(page), {'child': lev.pk}).status_code, 404)

    def test_rerun_preserves_passwords_progress_and_counts(self):
        user = get_user_model().objects.get(username='test_marko')
        user.set_password('custom-password-8842')
        user.save()
        models = [get_user_model(), Profile, ChildLink, Preferences, Enrollment,
                  Goal, Consent, Lesson, Exercise, Attempt, LessonProgress, WorldItem, SupportRequest]
        counts = [model.objects.count() for model in models]
        call_command('seed_test_users', verbosity=0)
        self.assertEqual(counts, [model.objects.count() for model in models])
        user.refresh_from_db()
        self.assertTrue(user.check_password('custom-password-8842'))

    def test_explicit_reset_and_no_password_in_output(self):
        output = StringIO()
        password = 'Different-test-password-429!'
        call_command('seed_test_users', password=password, reset_passwords=True, stdout=output)
        for username, _, _ in ACCOUNTS:
            self.assertTrue(get_user_model().objects.get(username=username).check_password(password))
        self.assertNotIn(password, output.getvalue())
        self.assertFalse(get_user_model().objects.get(username='demo_child').has_usable_password())

    def test_weak_password_is_rejected_without_changes(self):
        count = Attempt.objects.count()
        with self.assertRaises(CommandError):
            call_command('seed_test_users', password='123', reset_passwords=True, verbosity=0)
        self.assertEqual(Attempt.objects.count(), count)
        self.assertTrue(get_user_model().objects.get(username='test_marko').check_password(DEFAULT_PASSWORD))

    def test_wrong_password_inactive_account_and_logout(self):
        url = reverse('login')
        self.assertEqual(self.client.post(url, {'username': 'test_marko', 'password': 'wrong'}).status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        user = get_user_model().objects.get(username='test_marko')
        user.is_active = False
        user.save()
        self.client.post(url, {'username': user.username, 'password': DEFAULT_PASSWORD})
        self.assertNotIn('_auth_user_id', self.client.session)
        self.client.force_login(get_user_model().objects.get(username='test_sofia'))
        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        self.assertRedirects(self.client.post(reverse('logout')), reverse('home'))
        self.assertNotIn('_auth_user_id', self.client.session)


@override_settings(DEMO_ENABLED=True)
class AccountCollisionTests(TestCase):
    def test_existing_real_account_is_preserved(self):
        user = get_user_model().objects.create_user('test_anna', password='real-password-993')
        with self.assertRaises(CommandError):
            call_command('seed_test_users', reset_passwords=True, verbosity=0)
        self.assertEqual(get_user_model().objects.count(), 1)
        user.refresh_from_db()
        self.assertTrue(user.check_password('real-password-993'))
        self.assertFalse(Course.objects.exists())
