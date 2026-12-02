from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import ExerciseForm, GoalForm
from .models import ChildLink, Course, Exercise, Goal, Lesson, LessonProgress, Profile, WorldItem
from .services import check_answer, complete_lesson


@override_settings(DEMO_ENABLED=True)
class ContentValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        cls.teacher = Profile.objects.get(role='teacher')
        cls.child = Profile.objects.get(role='child')
        cls.course = Course.objects.first()

    def exercise_data(self, **changes):
        data = {'prompt': 'Два плюс два?', 'kind': 'choice', 'choices_text': '3\n4',
                'answer': '4', 'hint': '', 'visual_count': 0, 'position': 0}
        data.update(changes)
        return data

    def test_invalid_exercises_rejected_by_form(self):
        for changes in [
            {'choices_text': '4\n4'}, {'choices_text': 'Лід\nлід', 'answer': 'Лід'},
            {'answer': '5'}, {'choices_text': '4'},
            {'choices_text': '\n'.join(str(i) for i in range(13))},
            {'choices_text': 'x' * 101 + '\n4'}, {'visual_count': 13},
            {'kind': 'sequence', 'answer': '1,,2'},
            {'kind': 'sequence', 'answer': '1'},
            {'kind': 'text', 'answer': ''},
        ]:
            with self.subTest(changes=changes):
                self.assertFalse(ExerciseForm(data=self.exercise_data(**changes)).is_valid())

    def test_valid_text_and_sequence_forms(self):
        for kind, answer in [('text', 'Пух'), ('sequence', '1, 2, 3')]:
            form = ExerciseForm(data=self.exercise_data(kind=kind, choices_text='', answer=answer))
            self.assertTrue(form.is_valid(), form.errors)

    def test_admin_model_validation_cannot_bypass_answer_rules(self):
        for options in ['not a list', {'a': 1}, [1, 2], ['3', '3']]:
            exercise = Exercise(lesson=Lesson.objects.first(), prompt='Приклад', options=options, answer='3')
            with self.subTest(options=options), self.assertRaises(ValidationError):
                exercise.full_clean()

    def test_text_normalizes_case_and_whitespace(self):
        exercise = Exercise(kind='text', answer='  Кіт Пух  ')
        self.assertTrue(check_answer(exercise, 'кіт   ПУХ'))
        self.assertFalse(check_answer(exercise, 'кіт'))

    def test_goal_limits_in_form_and_database(self):
        for data in [
            {'title': 'Ціль', 'target': 0, 'achieved': 0},
            {'title': 'Ціль', 'target': 2, 'achieved': 3},
            {'title': 'Ціль', 'target': '', 'achieved': ''},
            {'title': 'Ціль', 'target': 101, 'achieved': 0},
        ]:
            with self.subTest(data=data):
                self.assertFalse(GoalForm(data=data).is_valid())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Goal.objects.create(child=self.child, title='Некоректна ціль', target=2, achieved=3)

    def test_child_links_validate_roles(self):
        with self.assertRaises(ValidationError):
            ChildLink(child=self.teacher, adult=self.child).full_clean()

    def test_empty_lesson_cannot_be_published_or_rewarded(self):
        lesson = Lesson.objects.create(course=self.course, title='Без завдань', introduction='Текст', author=self.teacher)
        self.assertFalse(complete_lesson(self.child, lesson))
        self.assertFalse(WorldItem.objects.filter(lesson=lesson).exists())
        self.assertFalse(LessonProgress.objects.filter(lesson=lesson, completed=True).exists())
        self.client.force_login(self.teacher.user)
        response = self.client.post(reverse('edit_lesson', args=[lesson.pk]), {
            'course': self.course.pk, 'title': lesson.title, 'introduction': 'Текст',
            'duration': 10, 'position': 0, 'published': 'on',
        })
        self.assertContains(response, 'додайте хоча б одне завдання')
        lesson.refresh_from_db()
        self.assertFalse(lesson.published)

    def test_draft_exercise_publication_and_student_completion(self):
        self.client.force_login(self.teacher.user)
        self.client.post(reverse('new_lesson'), {'course': self.course.pk, 'title': 'Повний цикл', 'introduction': '2 + 1 = 3', 'duration': 5, 'position': 9})
        lesson = Lesson.objects.get(title='Повний цикл')
        self.client.post(reverse('new_exercise', args=[lesson.pk]), self.exercise_data(kind='text', choices_text='', answer='3'))
        response = self.client.post(reverse('edit_lesson', args=[lesson.pk]), {
            'course': self.course.pk, 'title': lesson.title, 'introduction': '2 + 1 = 3',
            'duration': 5, 'position': 9, 'published': 'on',
        })
        self.assertEqual(response.status_code, 302)
        lesson.refresh_from_db()
        self.assertTrue(lesson.published)
        self.client.force_login(self.child.user)
        self.assertContains(self.client.get(reverse('lesson', args=[lesson.pk])), 'Два плюс два?')
        self.client.post(reverse('answer', args=[lesson.pk, lesson.exercises.get().pk]), {'response': '3'})
        self.assertTrue(LessonProgress.objects.get(child=self.child, lesson=lesson).completed)
