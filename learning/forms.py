from django import forms
from .models import Preferences, Lesson, Exercise, Goal


class PreferencesForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['theme'].choices = [('winter','Стандартний'),('minimal','Мінімальний'),('contrast','Високий контраст')]

    class Meta:
        model = Preferences
        fields = ['theme','font_size','duration','format','hints','motion']
        labels = {'theme':'Оформлення','font_size':'Розмір тексту (16–28 px)','duration':'Тривалість навчального блоку','format':'Бажаний формат пояснення','hints':'Показувати підказки','motion':'Дозволити плавні переходи'}


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ['course','title','summary','introduction','visual_description','duration','position','published']
        labels = {'course':'Напрям','title':'Назва','summary':'Короткий опис','introduction':'Текст пояснення','visual_description':'Альтернативне візуальне пояснення (текст)','duration':'Орієнтовна тривалість, хв','position':'Порядок','published':'Опублікувати'}
        widgets = {x: forms.Textarea(attrs={'rows':3}) for x in ['summary','introduction','visual_description']}
        help_texts = {'published': 'Спочатку збережіть чернетку, додайте завдання, потім опублікуйте урок.'}


class ExerciseForm(forms.ModelForm):
    choices_text = forms.CharField(required=False, label='Варіанти (кожен з нового рядка)', widget=forms.Textarea(attrs={'rows':3}))
    class Meta:
        model = Exercise
        fields = ['prompt','kind','choices_text','answer','hint','visual_count','position']
        labels = {'prompt':'Завдання','kind':'Тип','answer':'Правильна відповідь (для послідовності — через кому)','hint':'Підказка','visual_count':'Кількість сніжинок (0–12)','position':'Порядок'}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        if self.instance.pk:
            self.fields['choices_text'].initial = '\n'.join(self.instance.options)
    def clean(self):
        data = super().clean()
        options = [s.strip() for s in data.get('choices_text','').splitlines() if s.strip()]
        self.instance.options = options
        return data
    def save(self,commit=True):
        self.instance.options = [s.strip() for s in self.cleaned_data['choices_text'].splitlines() if s.strip()]
        return super().save(commit=commit)


class GoalForm(forms.ModelForm):
    class Meta:
        model = Goal
        fields = ['title','target','achieved']
        labels = {'title':'Навчальна ціль','target':'Запланована кількість кроків','achieved':'Виконані кроки'}
