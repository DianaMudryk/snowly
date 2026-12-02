from django.db import transaction
from .models import Attempt, LessonProgress, WorldItem
from .validation import normalize


def check_answer(exercise, response):
    if exercise.kind == 'sequence':
        return [normalize(x) for x in response.split(',')] == [normalize(x) for x in exercise.answer.split(',')]
    return normalize(response) == normalize(exercise.answer)


def next_exercise(child, lesson):
    correct = Attempt.objects.filter(child=child, exercise__lesson=lesson, correct=True).values_list('exercise_id', flat=True)
    return lesson.exercises.exclude(pk__in=correct).first()


def adaptation(child, exercise):
    failures = Attempt.objects.filter(child=child, exercise=exercise, correct=False).count()
    return {'offer_example': failures >= 2, 'offer_break': failures >= 3, 'failures': failures}


@transaction.atomic
def submit_attempt(child, exercise, response):
    # Serialize attempts for the same learner and lesson.
    progress, _ = LessonProgress.objects.get_or_create(child=child, lesson=exercise.lesson)
    progress = LessonProgress.objects.select_for_update().get(pk=progress.pk)
    if progress.completed or next_exercise(child, exercise.lesson) != exercise:
        return None
    correct = check_answer(exercise, response)
    Attempt.objects.create(child=child, exercise=exercise, response=response, correct=correct)
    if correct and not next_exercise(child, exercise.lesson):
        complete_lesson(child, exercise.lesson)
    return correct


@transaction.atomic
def complete_lesson(child, lesson):
    if not lesson.exercises.exists() or next_exercise(child, lesson):
        return False
    progress, _ = LessonProgress.objects.get_or_create(child=child, lesson=lesson)
    progress = LessonProgress.objects.select_for_update().get(pk=progress.pk)
    if not progress.completed:
        progress.completed = True
        progress.save(update_fields=['completed','updated_at'])
    WorldItem.objects.get_or_create(child=child, lesson=lesson, defaults={'title':'Завершений урок'})
    return True
