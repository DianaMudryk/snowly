from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Attempt, ChildLink, Course, Enrollment, Exercise, Goal, Lesson, Profile, SupportRequest


@override_settings(DEMO_ENABLED=True)
class AccessBoundaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        cls.profiles = {profile.role: profile for profile in Profile.objects.all()}
        cls.child = cls.profiles['child']
        cls.teacher = cls.profiles['teacher']
        cls.lesson = Lesson.objects.get(title='Сніжинки та числа')
        cls.exercise = cls.lesson.exercises.first()
        user = get_user_model().objects.create_user('other_teacher', password='testing-88391')
        cls.other_teacher = Profile.objects.create(user=user, role='teacher', display_name='Інший викладач')

    def test_role_matrix_for_private_pages(self):
        pages = {
            'child': ['child_dashboard', 'catalog', 'preferences', 'support', 'calm', 'world'],
            'parent': ['parent_dashboard'],
            'teacher': ['teacher_dashboard', 'studio', 'new_lesson'],
        }
        for role, profile in self.profiles.items():
            self.client.force_login(profile.user)
            for allowed_role, names in pages.items():
                for name in names:
                    with self.subTest(role=role, page=name):
                        self.assertEqual(self.client.get(reverse(name)).status_code, 200 if role == allowed_role else 403)

    def test_anonymous_private_pages_redirect_to_login(self):
        for name in ['dashboard', 'child_dashboard', 'parent_dashboard', 'teacher_dashboard', 'studio', 'new_lesson']:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith(reverse('login')))

    def test_malformed_child_and_course_ids_do_not_crash(self):
        self.client.force_login(self.teacher.user)
        for value in ['', 'abc', '-1', '²', '١', '1' * 100]:
            with self.subTest(value=value):
                self.assertEqual(self.client.get(reverse('teacher_dashboard'), {'child': value}).status_code, 404)
                self.assertEqual(self.client.post(reverse('assign_course', args=[self.child.pk]), {'course': value}).status_code, 400)

    def test_unrelated_teacher_cannot_edit_or_assign(self):
        goal = self.child.goals.first()
        self.client.force_login(self.other_teacher.user)
        urls = [
            reverse('edit_lesson', args=[self.lesson.pk]),
            reverse('edit_exercise', args=[self.lesson.pk, self.exercise.pk]),
            reverse('new_exercise', args=[self.lesson.pk]),
            reverse('new_goal', args=[self.child.pk]),
            reverse('edit_goal', args=[self.child.pk, goal.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {}).status_code, 404)
        self.assertEqual(self.client.post(reverse('assign_course', args=[self.child.pk]), {'course': self.lesson.course_id}).status_code, 404)

    def test_goal_id_must_belong_to_selected_child(self):
        user = get_user_model().objects.create_user('second_child')
        child = Profile.objects.create(user=user, role='child', display_name='Інший учень')
        ChildLink.objects.create(child=child, adult=self.teacher)
        goal = Goal.objects.create(child=child, title='Інша ціль')
        self.client.force_login(self.teacher.user)
        self.assertEqual(self.client.post(reverse('edit_goal', args=[self.child.pk, goal.pk]), {'title': 'Підміна', 'target': 3, 'achieved': 1}).status_code, 404)
        goal.refresh_from_db()
        self.assertEqual(goal.title, 'Інша ціль')

    def test_unpublished_content_is_hidden_and_cannot_accept_answers(self):
        self.client.force_login(self.child.user)
        for model in [self.lesson, self.lesson.course]:
            model.published = False
            model.save(update_fields=['published'])
            self.assertEqual(self.client.get(reverse('lesson', args=[self.lesson.pk])).status_code, 404)
            self.assertEqual(self.client.post(reverse('answer', args=[self.lesson.pk, self.exercise.pk]), {'response': self.exercise.answer}).status_code, 404)
            self.assertNotContains(self.client.get(reverse('catalog')), self.lesson.title)
            model.published = True
            model.save(update_fields=['published'])
        self.assertFalse(Attempt.objects.exists())

    def test_answer_must_belong_to_lesson_and_be_valid(self):
        self.client.force_login(self.child.user)
        foreign = Exercise.objects.exclude(lesson=self.lesson).first()
        self.assertEqual(self.client.post(reverse('answer', args=[self.lesson.pk, foreign.pk]), {'response': foreign.answer}).status_code, 404)
        for response in ['', 'not-an-option', 'x' * 201]:
            self.client.post(reverse('answer', args=[self.lesson.pk, self.exercise.pk]), {'response': response})
        self.assertFalse(Attempt.objects.exists())

    def test_mutating_routes_require_post(self):
        self.client.force_login(self.child.user)
        for url in [reverse('answer', args=[self.lesson.pk, self.exercise.pk]), reverse('finish', args=[self.lesson.pk]), reverse('send_support')]:
            self.assertEqual(self.client.get(url).status_code, 405)
        item = SupportRequest.objects.create(child=self.child, need='help')
        self.client.force_login(self.teacher.user)
        for url in [reverse('resolve_support', args=[item.pk]), reverse('assign_course', args=[self.child.pk])]:
            self.assertEqual(self.client.get(url).status_code, 405)

    def test_csrf_protects_authoring_assignment_and_demo(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse('demo_login', args=['teacher'])).status_code, 403)
        client.force_login(self.teacher.user)
        for url in [reverse('new_lesson'), reverse('new_exercise', args=[self.lesson.pk]), reverse('new_goal', args=[self.child.pk]), reverse('assign_course', args=[self.child.pk])]:
            with self.subTest(url=url):
                self.assertEqual(client.post(url, {}).status_code, 403)

    def test_attempted_exercises_are_locked(self):
        self.client.force_login(self.child.user)
        self.client.post(reverse('answer', args=[self.lesson.pk, self.exercise.pk]), {'response': self.exercise.answer})
        self.client.force_login(self.teacher.user)
        count = self.lesson.exercises.count()
        response = self.client.post(reverse('new_exercise', args=[self.lesson.pk]), {'prompt': 'Підміна', 'kind': 'text', 'answer': '1', 'position': 99, 'visual_count': 0})
        self.assertRedirects(response, reverse('edit_lesson', args=[self.lesson.pk]))
        self.assertEqual(self.lesson.exercises.count(), count)
        response = self.client.post(reverse('edit_exercise', args=[self.lesson.pk, self.exercise.pk]), {'prompt': 'Підміна', 'kind': 'text', 'answer': '1', 'position': 0, 'visual_count': 0})
        self.exercise.refresh_from_db()
        self.assertNotEqual(self.exercise.prompt, 'Підміна')

    def test_empty_post_shows_errors_in_editors(self):
        self.client.force_login(self.teacher.user)
        for url in [reverse('new_lesson'), reverse('new_exercise', args=[self.lesson.pk]), reverse('new_goal', args=[self.child.pk])]:
            response = self.client.post(url, {})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context['form'].is_bound)
            self.assertTrue(response.context['form'].errors)

    def test_unknown_sections_and_missing_profiles_fail_cleanly(self):
        for role in ['parent', 'teacher']:
            self.client.force_login(self.profiles[role].user)
            self.assertEqual(self.client.get(reverse(f'{role}_section', args=['unknown'])).status_code, 404)
        user = get_user_model().objects.create_user('no_profile')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('child_dashboard')).status_code, 403)
        Profile.objects.create(user=user, role='invalid', display_name='Invalid')
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 403)

    def test_empty_workspaces_render(self):
        for role, pages in [
            ('child', ['child_dashboard', 'catalog', 'world', 'support', 'preferences']),
            ('parent', ['parent_dashboard']),
            ('teacher', ['teacher_dashboard', 'studio']),
        ]:
            user = get_user_model().objects.create_user(f'empty_{role}')
            Profile.objects.create(user=user, role=role, display_name='Новий профіль')
            self.client.force_login(user)
            for page in pages:
                with self.subTest(role=role, page=page):
                    self.assertEqual(self.client.get(reverse(page)).status_code, 200)

    def test_login_next_cannot_redirect_to_external_site(self):
        self.child.user.set_password('testing-password-839')
        self.child.user.save()
        response = self.client.post(reverse('login'), {'username': self.child.user.username, 'password': 'testing-password-839', 'next': 'https://example.invalid/steal'})
        self.assertEqual(response.url, reverse('dashboard'))

    def test_invalid_support_need_is_rejected(self):
        self.client.force_login(self.child.user)
        self.assertEqual(self.client.post(reverse('send_support'), {'need': 'unknown'}).status_code, 400)
        self.assertFalse(SupportRequest.objects.exists())

    def test_assigning_course_twice_is_idempotent(self):
        self.client.force_login(self.teacher.user)
        course = Course.objects.create(title='Новий курс', slug='extra', description='Тренування')
        for _ in range(2):
            self.client.post(reverse('assign_course', args=[self.child.pk]), {'course': course.pk})
        self.assertEqual(Enrollment.objects.filter(child=self.child, course=course).count(), 1)
