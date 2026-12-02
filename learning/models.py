from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError
from .validation import validate_exercise


class Profile(models.Model):
    class Role(models.TextChoices):
        CHILD = 'child', 'Учень'
        PARENT = 'parent', 'Батьки'
        TEACHER = 'teacher', 'Викладач'
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=12, choices=Role.choices)
    display_name = models.CharField(max_length=80)
    def __str__(self): return self.display_name


class ChildLink(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='adult_links', limit_choices_to={'role': 'child'})
    adult = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='child_links', limit_choices_to={'role__in': ['parent', 'teacher']})
    class Meta:
        constraints = [models.UniqueConstraint(fields=['child', 'adult'], name='unique_child_adult')]

    def clean(self):
        super().clean()
        if self.child_id and self.child.role != Profile.Role.CHILD:
            raise ValidationError({'child': 'Оберіть профіль учня.'})
        if self.adult_id and self.adult.role not in [Profile.Role.PARENT, Profile.Role.TEACHER]:
            raise ValidationError({'adult': 'Оберіть батьків або викладача.'})


class Preferences(models.Model):
    child = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name='preferences', limit_choices_to={'role': 'child'})
    theme = models.CharField(max_length=12, choices=[('winter','Зимовий світ'),('minimal','Мінімальний'),('contrast','Високий контраст')], default='winter')
    font_size = models.PositiveSmallIntegerField(default=18, validators=[MinValueValidator(16), MaxValueValidator(28)])
    duration = models.PositiveSmallIntegerField(choices=[(5,'5 хв'),(10,'10 хв'),(15,'15 хв'),(20,'20 хв')], default=10)
    format = models.CharField(max_length=12, choices=[('visual','Візуальний'),('text','Текст'),('audio','Аудіо'),('combined','Комбінований')], default='combined')
    hints = models.BooleanField(default=True)
    motion = models.BooleanField(default=False)
    def __str__(self): return f'Налаштування: {self.child}'


class Course(models.Model):
    title = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    color = models.CharField(max_length=12, choices=[('blue','Блакитний'),('green','Зелений'),('amber','Бурштиновий'),('violet','Фіолетовий')], default='blue')
    icon = models.CharField(max_length=24, default='book')
    published = models.BooleanField(default=True)
    def __str__(self): return self.title


class Lesson(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='lessons')
    title = models.CharField(max_length=120)
    summary = models.TextField(blank=True)
    introduction = models.TextField()
    visual_description = models.TextField(blank=True)
    duration = models.PositiveSmallIntegerField(default=10, validators=[MinValueValidator(1), MaxValueValidator(60)])
    position = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=False)
    author = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name='authored_lessons', limit_choices_to={'role': 'teacher'})
    class Meta:
        ordering = ['position', 'pk']
    def __str__(self): return self.title

    def clean(self):
        super().clean()
        if self.published and (not self.pk or not self.exercises.exists()):
            raise ValidationError({'published': 'Збережіть чернетку та додайте хоча б одне завдання перед публікацією.'})


class Exercise(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='exercises')
    prompt = models.CharField(max_length=300)
    kind = models.CharField(max_length=16, choices=[('choice','Вибір відповіді'),('sequence','Послідовність'),('text','Коротка відповідь')], default='choice')
    options = models.JSONField(default=list, blank=True)
    answer = models.CharField(max_length=200)
    hint = models.CharField(max_length=300, blank=True)
    visual_count = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(12)])
    position = models.PositiveIntegerField(default=0)
    class Meta:
        ordering = ['position', 'pk']
    def __str__(self): return self.prompt

    def clean(self):
        super().clean()
        validate_exercise(self.kind, self.options, self.answer)


class Enrollment(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='enrollments', limit_choices_to={'role': 'child'})
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['child','course'], name='unique_enrollment')]


class LessonProgress(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='progress_records')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE)
    completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['child','lesson'], name='unique_lesson_progress')]


class Attempt(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='attempts')
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE)
    response = models.CharField(max_length=200)
    correct = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Goal(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='goals')
    title = models.CharField(max_length=150)
    target = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(100)])
    achieved = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(achieved__lte=models.F('target')), name='goal_achieved_lte_target')]

    def clean(self):
        super().clean()
        if self.achieved is not None and self.target is not None and self.achieved > self.target:
            raise ValidationError({'achieved': 'Не більше запланованої кількості.'})
    @property
    def percent(self): return min(100, round(100*self.achieved/max(self.target,1)))


class SupportRequest(models.Model):
    class Need(models.TextChoices):
        HELP='help','Мені потрібна допомога'
        BREAK='break','Хочу зробити перерву'
        REPEAT='repeat','Поясни ще раз'
        QUIET='quiet','Мені надто голосно'
        TIME='time','Мені потрібно більше часу'
        READY='ready','Я готовий продовжити'
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='support_requests')
    need = models.CharField(max_length=12, choices=Need.choices)
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['-created_at']


class WorldItem(models.Model):
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='world_items')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE)
    title = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['child','lesson'], name='unique_world_reward')]


class Consent(models.Model):
    guardian = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='consents')
    child = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='consents_received')
    purpose = models.CharField(max_length=80, default='educational_account')
    granted_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
