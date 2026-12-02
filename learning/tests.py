from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings, Client
from django.urls import reverse
from .models import Profile, Course, Lesson, Exercise, Enrollment, Attempt, LessonProgress, Preferences, ChildLink, SupportRequest, Goal, WorldItem
from .services import check_answer, adaptation


@override_settings(DEMO_ENABLED=True)
class PlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo',verbosity=0)
        cls.child=Profile.objects.get(role='child')
        cls.parent=Profile.objects.get(role='parent')
        cls.teacher=Profile.objects.get(role='teacher')
        cls.lesson=Lesson.objects.get(title='Сніжинки та числа')
        cls.exercise=cls.lesson.exercises.first()
        user=get_user_model().objects.create_user('unlinked',password='test-only-9873')
        cls.stranger=Profile.objects.create(user=user,role='parent',display_name='Unlinked')
    def sign_in(self,profile): self.client.force_login(profile.user)
    def submit(self,exercise,response):
        return self.client.post(reverse('answer',args=[self.lesson.pk,exercise.pk]),{'response':response})
    def test_public_pages(self):
        self.assertContains(self.client.get(reverse('home')),'Великі відкриття')
        self.assertEqual(self.client.get(reverse('privacy')).status_code,200)
    def test_anonymous_redirect(self): self.assertEqual(self.client.get(reverse('child_dashboard')).status_code,302)
    def test_demo_requires_post(self): self.assertEqual(self.client.get(reverse('demo_login',args=['child'])).status_code,405)
    @override_settings(DEMO_ENABLED=False)
    def test_demo_disabled(self): self.assertEqual(self.client.post(reverse('demo_login',args=['child'])).status_code,404)
    def test_all_demo_roles(self):
        for role in ['child','parent','teacher']:
            response=self.client.post(reverse('demo_login',args=[role]),follow=True)
            self.assertEqual(response.status_code,200)
    def test_child_pages(self):
        self.sign_in(self.child)
        for page in ['child_dashboard','catalog','calm','support','world','preferences']:
            self.assertEqual(self.client.get(reverse(page)).status_code,200,page)
        self.assertContains(self.client.get(reverse('lesson',args=[self.lesson.pk])),'Скільки тут сніжинок')
    def test_wrong_answer_adaptation(self):
        self.sign_in(self.child)
        for i in range(3): self.submit(self.exercise,'4')
        self.assertEqual(Attempt.objects.filter(child=self.child,correct=False).count(),3)
        self.assertTrue(adaptation(self.child,self.exercise)['offer_break'])
        self.assertFalse(LessonProgress.objects.get(child=self.child,lesson=self.lesson).completed)
    def test_complete_and_idempotent_reward(self):
        self.sign_in(self.child)
        for exercise in self.lesson.exercises.all(): self.submit(exercise,exercise.answer)
        self.assertTrue(LessonProgress.objects.get(child=self.child,lesson=self.lesson).completed)
        self.client.post(reverse('finish',args=[self.lesson.pk]))
        self.submit(self.exercise,'5')
        self.assertEqual(WorldItem.objects.filter(child=self.child,lesson=self.lesson).count(),1)
        self.assertEqual(Attempt.objects.filter(child=self.child,correct=True).count(),3)
    def test_cannot_skip_exercise_or_finish(self):
        self.sign_in(self.child)
        other=self.lesson.exercises.last(); self.submit(other,other.answer)
        self.client.post(reverse('finish',args=[self.lesson.pk]))
        self.assertFalse(Attempt.objects.exists())
        self.assertFalse(LessonProgress.objects.filter(child=self.child,lesson=self.lesson,completed=True).exists())
    def test_sequence_normalization(self): self.assertTrue(check_answer(self.lesson.exercises.last(),' 1, 2, 3 '))
    def test_unenrolled_course_denied(self):
        self.sign_in(self.child); Enrollment.objects.filter(child=self.child,course=self.lesson.course).delete()
        self.assertEqual(self.client.get(reverse('lesson',args=[self.lesson.pk])).status_code,404)
    def test_child_cannot_open_adult_or_studio(self):
        self.sign_in(self.child)
        for page in ['adult_dashboard','studio']: self.assertEqual(self.client.get(reverse(page)).status_code,403)
    def test_unlinked_parent_cannot_access_child(self):
        self.sign_in(self.stranger)
        self.assertEqual(self.client.get(reverse('parent_dashboard'),{'child':self.child.pk}).status_code,404)
    def test_support_flow(self):
        self.sign_in(self.child); self.client.post(reverse('send_support'),{'need':'break'})
        item=SupportRequest.objects.get(child=self.child)
        self.sign_in(self.stranger); self.assertEqual(self.client.post(reverse('resolve_support',args=[item.pk])).status_code,404)
        self.sign_in(self.parent); self.assertContains(self.client.get(reverse('parent_section',args=['messages'])),'Хочу зробити перерву')
        self.client.post(reverse('resolve_support',args=[item.pk])); item.refresh_from_db(); self.assertTrue(item.resolved)
    def test_preferences(self):
        self.sign_in(self.child); data={'theme':'contrast','font_size':24,'duration':10,'format':'visual'}
        self.client.post(reverse('preferences'),data)
        p=Preferences.objects.get(child=self.child); self.assertEqual(p.theme,'contrast'); self.assertEqual(p.font_size,24)
        data['font_size']=999; self.client.post(reverse('preferences'),data); p.refresh_from_db(); self.assertEqual(p.font_size,24)
    def test_teacher_authoring(self):
        self.sign_in(self.teacher)
        response=self.client.post(reverse('new_lesson'),{'course':self.lesson.course_id,'title':'Новий урок','summary':'','introduction':'Приклад','visual_description':'','duration':10,'position':9})
        self.assertEqual(response.status_code,302)
        lesson=Lesson.objects.get(title='Новий урок'); self.assertEqual(lesson.author,self.teacher)
        response=self.client.post(reverse('new_exercise',args=[lesson.pk]),{'prompt':'Два плюс два','kind':'choice','choices_text':'3\n4','answer':'4','hint':'','visual_count':0,'position':0})
        self.assertEqual(response.status_code,302); self.assertEqual(lesson.exercises.first().options,['3','4'])
    def test_teacher_goals(self):
        self.sign_in(self.teacher)
        self.client.post(reverse('new_goal',args=[self.child.pk]),{'title':'Нова ціль','target':5,'achieved':2})
        self.assertEqual(Goal.objects.get(child=self.child,title='Нова ціль').percent,40)
    def test_csrf(self):
        client=Client(enforce_csrf_checks=True); client.force_login(self.child.user)
        self.assertEqual(client.post(reverse('send_support'),{'need':'help'}).status_code,403)

    def test_demo_bootstraps_missing_accounts(self):
        get_user_model().objects.filter(username__startswith='demo_').delete()
        response=self.client.post(reverse('demo_login',args=['child']),follow=True)
        self.assertEqual(response.status_code,200)
        self.assertTrue(Profile.objects.filter(user__username='demo_child').exists())
    def test_demo_refuses_password_account(self):
        user=self.child.user
        user.set_password('real-password'); user.save()
        self.client.post(reverse('demo_login',args=['child']))
        self.assertNotIn('_auth_user_id',self.client.session)
    def test_distinct_adult_workspaces(self):
        self.sign_in(self.parent)
        for section in ['overview','progress','goals','messages']:
            self.assertEqual(self.client.get(reverse('parent_section',args=[section])).status_code,200)
        self.assertEqual(self.client.get(reverse('teacher_dashboard')).status_code,403)
        self.sign_in(self.teacher)
        for section in ['overview','students','goals','messages']:
            self.assertEqual(self.client.get(reverse('teacher_section',args=[section])).status_code,200)
        self.assertEqual(self.client.get(reverse('parent_dashboard')).status_code,403)

    def test_teacher_can_assign_linked_child(self):
        self.sign_in(self.teacher)
        course=Course.objects.create(title='New',slug='new',description='Demo')
        self.client.post(reverse('assign_course',args=[self.child.pk]),{'course':course.pk})
        self.assertTrue(Enrollment.objects.filter(child=self.child,course=course).exists())
        self.sign_in(self.parent)
        self.assertEqual(self.client.post(reverse('assign_course',args=[self.child.pk]),{'course':course.pk}).status_code,403)
