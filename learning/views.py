from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseBadRequest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from .models import Profile, Preferences, Course, Lesson, Exercise, Enrollment, LessonProgress, Attempt, Goal, SupportRequest, WorldItem
from .forms import PreferencesForm, LessonForm, ExerciseForm, GoalForm
from .services import next_exercise, adaptation, submit_attempt, complete_lesson


def role_required(*roles):
    def decorate(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            profile = Profile.objects.filter(user=request.user).first()
            if not profile or profile.role not in roles:
                raise PermissionDenied
            return view(request, profile, *args, **kwargs)
        return wrapped
    return decorate


def home(request):
    return render(request,'learning/home.html',{'courses':Course.objects.filter(published=True)[:4], 'public_page':True})


def privacy(request):
    return render(request,'learning/privacy.html',{'public_page':True})


@require_POST
def demo_login(request, role):
    if not settings.DEMO_ENABLED or role not in ['child','parent','teacher']:
        raise Http404
    users = get_user_model().objects
    # Demo is a local development feature; never log in as an existing real account.
    if not users.filter(username=f'demo_{role}', profile__role=role).exists():
        try:
            call_command('seed_demo', sample_progress=True, verbosity=0)
        except CommandError:
            messages.error(request, 'Демонстраційні профілі не вдалося створити. Перевірте налаштування бази.')
            return redirect('home')
    user = users.filter(username=f'demo_{role}', is_active=True, is_staff=False, is_superuser=False, profile__role=role).first()
    if not user or user.has_usable_password():
        messages.error(request, 'Демопрофіль недоступний. Використайте окрему локальну базу для демонстрації.')
        return redirect('home')
    login(request,user,backend='django.contrib.auth.backends.ModelBackend')
    return redirect('dashboard')


@login_required
def dashboard(request):
    profile = Profile.objects.filter(user=request.user).first()
    if not profile:
        if request.user.is_staff: return redirect('admin:index')
        raise PermissionDenied
    destination = {'child':'child_dashboard','parent':'parent_dashboard','teacher':'teacher_dashboard'}.get(profile.role)
    if not destination:
        raise PermissionDenied
    return redirect(destination)


def enrolled_lessons(child):
    return Lesson.objects.filter(course_id__in=Enrollment.objects.filter(child=child).values('course_id'), published=True, course__published=True).select_related('course').order_by('course_id','position','pk')


def child_stats(child):
    lessons = enrolled_lessons(child)
    done = LessonProgress.objects.filter(child=child, completed=True, lesson__in=lessons)
    total = lessons.count()
    completed = done.count()
    return {'total':total,'completed':completed,'percent':round(100*completed/max(1,total)),'attempts':Attempt.objects.filter(child=child,exercise__lesson__in=lessons).count(),'goals':child.goals.all(),'rewards':child.world_items.count()}


@role_required('child')
def child_dashboard(request, profile):
    lessons = enrolled_lessons(profile)
    done = set(LessonProgress.objects.filter(child=profile,completed=True).values_list('lesson_id',flat=True))
    plan = [{'lesson':x,'done':x.pk in done} for x in lessons[:8]]
    upcoming = lessons.exclude(pk__in=done).first()
    courses=Course.objects.filter(pk__in=Enrollment.objects.filter(child=profile).values('course_id'),published=True)
    return render(request,'learning/child.html',{'plan':plan,'upcoming':upcoming,'stats':child_stats(profile),'courses':courses})


@role_required('child')
def catalog(request, profile):
    courses = Course.objects.filter(pk__in=Enrollment.objects.filter(child=profile).values('course_id'),published=True)
    done=set(LessonProgress.objects.filter(child=profile,completed=True).values_list('lesson_id',flat=True))
    groups=[{'course':c,'lessons':[{'lesson':l,'done':l.pk in done} for l in c.lessons.filter(published=True)]} for c in courses]
    return render(request,'learning/catalog.html',{'groups':groups})


@role_required('child')
def lesson_detail(request, profile, pk):
    lesson=get_object_or_404(enrolled_lessons(profile),pk=pk)
    progress,_=LessonProgress.objects.get_or_create(child=profile,lesson=lesson)
    exercise=next_exercise(profile,lesson)
    total=lesson.exercises.count()
    correct_count=lesson.exercises.filter(attempt__child=profile,attempt__correct=True).distinct().count()
    prefs,_=Preferences.objects.get_or_create(child=profile)
    recommendation=adaptation(profile,exercise) if exercise else {}
    return render(request,'learning/lesson.html',{'lesson':lesson,'exercise':exercise,'progress':progress,'total':total,'correct_count':correct_count,'step':min(correct_count+1,total),'percent':round(100*correct_count/max(1,total)),'recommendation':recommendation,'show_hint':prefs.hints,'visuals':range(exercise.visual_count) if exercise else [],'prefs':prefs,'result':request.session.pop(f'lesson_result_{pk}',None)})


@role_required('child')
@require_POST
def answer(request, profile, pk, exercise_pk):
    lesson=get_object_or_404(enrolled_lessons(profile),pk=pk)
    exercise=get_object_or_404(Exercise,pk=exercise_pk,lesson=lesson)
    response=request.POST.get('response','').strip()
    if not response or len(response)>200 or (exercise.kind=='choice' and response not in exercise.options):
        messages.error(request,'Обери або введи відповідь.')
        return redirect('lesson',pk=pk)
    result=submit_attempt(profile,exercise,response)
    if result is not None:
        request.session[f'lesson_result_{pk}']='correct' if result else 'retry'
    return redirect('lesson',pk=pk)


@role_required('child')
@require_POST
def finish(request,profile,pk):
    lesson=get_object_or_404(enrolled_lessons(profile),pk=pk)
    if not complete_lesson(profile,lesson):
        messages.info(request,'Спочатку виконай навчальні завдання.')
    return redirect('lesson',pk=pk)


@role_required('child')
def settings_view(request,profile):
    prefs,_=Preferences.objects.get_or_create(child=profile)
    form=PreferencesForm(request.POST if request.method == 'POST' else None,instance=prefs)
    if request.method=='POST' and form.is_valid():
        form.save(); messages.success(request,'Твій простір налаштовано.'); return redirect('preferences')
    return render(request,'learning/preferences.html',{'form':form})


@role_required('child')
def calm(request,profile):
    return render(request,'learning/calm.html')


@role_required('child')
def support(request,profile):
    return render(request,'learning/support.html',{'needs':SupportRequest.Need.choices,'recent':profile.support_requests.all()[:5]})


@role_required('child')
@require_POST
def send_support(request,profile):
    need=request.POST.get('need')
    if need not in SupportRequest.Need.values: return HttpResponseBadRequest('Invalid need')
    SupportRequest.objects.create(child=profile,need=need)
    messages.success(request,'Повідомлення збережено. Його побачать прив’язані дорослі. Це не екстрений зв’язок.')
    return redirect('support')


@role_required('child')
def world(request,profile):
    return render(request,'learning/world.html',{'items':profile.world_items.select_related('lesson').order_by('-created_at')})


def linked_children(profile):
    return Profile.objects.filter(role='child',adult_links__adult=profile).distinct()


def adult_context(request, profile):
    children = linked_children(profile).order_by('display_name')
    selected = request.GET.get('child')
    if selected is not None:
        # Bound IDs before passing them to SQLite/PostgreSQL, including forged URLs.
        if not selected.isascii() or not selected.isdecimal() or len(selected) > 18:
            raise Http404
        child = get_object_or_404(children, pk=int(selected))
    else:
        child = children.first()
    stats = child_stats(child) if child else None
    records = LessonProgress.objects.filter(child=child, completed=True).select_related('lesson__course').order_by('-updated_at') if child else LessonProgress.objects.none()
    requests = SupportRequest.objects.filter(child=child).order_by('resolved','-created_at') if child else SupportRequest.objects.none()
    course_rows = []
    if child:
        for course in Course.objects.filter(enrollment__child=child, published=True):
            total = enrolled_lessons(child).filter(course=course).count()
            completed = records.filter(lesson__in=enrolled_lessons(child).filter(course=course)).count()
            course_rows.append({'course':course,'total':total,'completed':completed,'percent':round(100*completed/max(total,1))})
    today = timezone.localdate()
    activity = []
    for i in range(6,-1,-1):
        day = today-timedelta(days=i)
        count = Attempt.objects.filter(child=child,created_at__date=day).count() if child else 0
        activity.append({'day':day.strftime('%d.%m'),'count':count})
    peak = max([x['count'] for x in activity]+[1])
    for item in activity:
        item['height'] = round(100*item['count']/peak)
    return {'children':children,'child':child,'stats':stats,'records':records[:20],'requests':requests[:30], 'pending':requests.filter(resolved=False).count(),'course_rows':course_rows,'activity':activity}


@role_required('parent','teacher')
def adult_dashboard(request,profile):
    # Keep the original URL as an alias for existing bookmarks.
    return redirect(reverse('parent_dashboard' if profile.role=='parent' else 'teacher_dashboard') + (f'?child={request.GET["child"]}' if request.GET.get('child','').isdigit() else ''))


@role_required('parent')
def parent_dashboard(request,profile,section='overview'):
    if section not in ('overview','progress','goals','messages'):
        raise Http404
    context=adult_context(request,profile)
    return render(request,'learning/parent.html',dict(context,section=section))


@role_required('teacher')
def teacher_dashboard(request,profile,section='overview'):
    if section not in ('overview','students','goals','messages'):
        raise Http404
    context=adult_context(request,profile)
    children=context['children']
    students=[{'child':c,'stats':child_stats(c),'pending':c.support_requests.filter(resolved=False).count()} for c in children]
    authored=Lesson.objects.filter(author=profile).select_related('course')
    inbox=SupportRequest.objects.filter(child__in=children).select_related('child').order_by('resolved','-created_at')
    available_courses=Course.objects.filter(published=True).exclude(pk__in=Enrollment.objects.filter(child=context['child']).values('course_id')) if context['child'] else Course.objects.none()
    context.update(section=section,available_courses=available_courses,students=students,authored=authored[:5],lesson_count=authored.count(),draft_count=authored.filter(published=False).count(),inbox=inbox[:40],all_pending=inbox.filter(resolved=False).count())
    return render(request,'learning/teacher.html',context)


@role_required('parent','teacher')
@require_POST
def resolve_support(request,profile,pk):
    item=get_object_or_404(SupportRequest,pk=pk,child__in=linked_children(profile))
    item.resolved=True; item.save(update_fields=['resolved'])
    return redirect(reverse('parent_section' if profile.role=='parent' else 'teacher_section', args=['messages'])+f'?child={item.child_id}')


@role_required('teacher')
def studio(request,profile):
    return render(request,'learning/studio.html',{'lessons':Lesson.objects.filter(author=profile).select_related('course')})


@role_required('teacher')
def edit_lesson(request,profile,pk=None):
    lesson=get_object_or_404(Lesson,pk=pk,author=profile) if pk else Lesson(author=profile)
    form=LessonForm(request.POST if request.method == 'POST' else None,instance=lesson)
    if request.method=='POST' and form.is_valid():
        saved=form.save(); messages.success(request,'Урок збережено.'); return redirect('edit_lesson',pk=saved.pk)
    return render(request,'learning/editor.html',{'form':form,'lesson':lesson,'exercises':lesson.exercises.all() if lesson.pk else []})


@role_required('teacher')
def edit_exercise(request,profile,pk,exercise_pk=None):
    lesson=get_object_or_404(Lesson,pk=pk,author=profile)
    exercise=get_object_or_404(Exercise,pk=exercise_pk,lesson=lesson) if exercise_pk else Exercise(lesson=lesson)
    if Attempt.objects.filter(exercise__lesson=lesson).exists() or LessonProgress.objects.filter(lesson=lesson,completed=True).exists():
        messages.info(request,'Урок уже має відповіді учнів. Створіть новий урок для змін завдань.')
        return redirect('edit_lesson',pk=pk)
    form=ExerciseForm(request.POST if request.method == 'POST' else None,instance=exercise)
    if request.method=='POST' and form.is_valid():
        form.save(); messages.success(request,'Завдання збережено.'); return redirect('edit_lesson',pk=pk)
    return render(request,'learning/form.html',{'form':form,'title':'Редактор завдання','back_url':f'/studio/{pk}/'})


@role_required('teacher')
def edit_goal(request,profile,child_pk,goal_pk=None):
    child=get_object_or_404(linked_children(profile),pk=child_pk)
    goal=get_object_or_404(Goal,pk=goal_pk,child=child) if goal_pk else Goal(child=child)
    form=GoalForm(request.POST if request.method == 'POST' else None,instance=goal)
    if request.method=='POST' and form.is_valid():
        form.save(); messages.success(request,'Навчальну ціль збережено.'); return redirect(reverse('teacher_section',args=['goals'])+f'?child={child.pk}')
    return render(request,'learning/form.html',{'form':form,'title':'Навчальна ціль','back_url':f'/adult/?child={child.pk}'})


@role_required('teacher')
@require_POST
def assign_course(request,profile,child_pk):
    child=get_object_or_404(linked_children(profile),pk=child_pk)
    course_id=request.POST.get('course','')
    if not course_id.isascii() or not course_id.isdecimal() or len(course_id) > 18:
        return HttpResponseBadRequest('Invalid course')
    course=get_object_or_404(Course,published=True,pk=course_id)
    Enrollment.objects.get_or_create(child=child,course=course)
    messages.success(request,'Курс призначено учню.')
    return redirect(reverse('teacher_section',args=['students'])+f'?child={child.pk}')
