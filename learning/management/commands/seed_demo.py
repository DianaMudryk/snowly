from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from learning.models import Profile, Preferences, ChildLink, Course, Lesson, Exercise, Enrollment, Goal, Consent, Attempt, LessonProgress, WorldItem, SupportRequest

DATA = [
 ('math','Математика','Числа, закономірності та логічне мислення.','blue','math',[
 ('Сніжинки та числа','Порахуємо предмети та познайомимося з числами до десяти.','Кожна сніжинка — один предмет. Рахуй по черзі, не поспішаючи.','Уяви ряд сніжинок. Торкайся кожної подумки і називай наступне число.',[
 ('Скільки тут сніжинок?','choice',['4','5','6'],'5','Порахуй кожну сніжинку зліва направо.',5),('Яке число йде після 5?','choice',['4','6','7'],'6','Послідовність: 4, 5, …',0),('Запиши числа у порядку від меншого до більшого: 3, 1, 2.','sequence',[],'1,2,3','Почни з одиниці. Розділяй числа комами.',0)]),
 ('Додаємо разом','Познайомимося з додаванням.','Якщо до двох сніжинок додати одну, разом буде три.','2 + 1 = 3.',[('Скільки буде 2 + 2?','choice',['3','4','5'],'4','Порахуй дві групи по два.',4),('Скільки буде 3 + 1?','choice',['2','4','6'],'4','Назви наступне число після трьох.',0)])]),
 ('words','Читання та письмо','Читання, письмо та розуміння текстів.','violet','book',[
 ('Слова зимового дня','Читаємо прості слова про зиму.','Сніг, лід, мороз — слова, які описують зимову природу.','СНІГ — білі сніжинки. ЛІД — замерзла вода.',[('Що падає з неба взимку?','choice',['Сніг','Пісок','Листя'],'Сніг','Це білі холодні сніжинки.',0),('Яке слово починається на Л?','choice',['Мороз','Лід','Сніг'],'Лід','Вимов перший звук кожного слова.',0)]),
 ('Будуємо речення','Складемо коротке речення.','Речення передає завершену думку. Наприклад: Сніг падає.','Хто або що? Що робить?',[('Обери завершене речення.','choice',['Білий','Сніг падає','Зима і'],'Сніг падає','Є предмет і дія.',0)])]),
 ('science','Природознавство','Досліджуємо природу та світ навколо.','green','mountain',[
 ('Вода і лід','Дізнаємося, як вода змінюється на холоді.','Вода замерзає, коли достатньо охолоджується. Лід може розтанути і знову стати водою.','Вода → охолодження → лід.',[('На що перетворюється вода, коли замерзає?','choice',['Лід','Пісок','Дерево'],'Лід','Згадай замерзлу калюжу.',0),('Що допомагає льоду розтанути?','choice',['Тепло','Мороз','Темрява'],'Тепло','Згадай кубик льоду в теплій кімнаті.',0)])]),
 ('creative','Цифрові навички','Творчість, алгоритми та цифрові навички.','amber','spark',[
 ('Перший алгоритм','Навчимося складати послідовність дій.','Алгоритм — це впорядковані кроки для виконання завдання. Наприклад, одягнутися перед прогулянкою.','Спочатку → потім → нарешті.',[('Що є алгоритмом?','choice',['Послідовність дій','Колір','Одна літера'],'Послідовність дій','Алгоритм пояснює, що робити крок за кроком.',0),('Що варто зробити перед виходом на мороз?','choice',['Одягнути куртку','Зняти взуття','Відкрити морозиво'],'Одягнути куртку','Обери дію, яка допомагає зберегти тепло.',0)])])
]

EXTRA_LESSONS = [
    ('math', 'Порівнюємо числа', 'Більше, менше та порівну.',
     'Порівняй дві кількості. П’ять більше за три, а дві однакові кількості рівні.',
     '3 < 5; 5 > 3; 4 = 4.', [
         ('Яке число більше: 3 чи 5?', 'choice', ['3', '5'], '5', 'Полічи від трьох до п’яти.', 0),
         ('Скільки буде 5 − 2? Запиши число.', 'text', [], '3', 'Від п’яти відлічи два кроки назад.', 0),
         ('Запиши числа від найменшого до найбільшого: 6, 2, 4.', 'sequence', [], '2,4,6', 'Спочатку два. Розділяй числа комами.', 0),
     ]),
    ('words', 'Читаємо уважно', 'Знаходимо відповідь у короткому тексті.',
     'Прочитай: «У Марка є кіт. Кота звати Пух. Пух спить на килимку». Відповіді є в цьому тексті.',
     'Марко → кіт Пух → спить на килимку.', [
         ('Як звати кота? Напиши одне слово.', 'text', [], 'Пух', 'Знайди речення «Кота звати…».', 0),
         ('Де спить Пух?', 'choice', ['На килимку', 'На дереві', 'У човні'], 'На килимку', 'Прочитай останнє речення.', 0),
         ('Хто є у Марка?', 'choice', ['Кіт', 'Пес', 'Птах'], 'Кіт', 'Прочитай перше речення.', 0),
     ]),
    ('science', 'Пори року', 'Спостерігаємо за змінами природи.',
     'Після зими приходить весна, потім літо, осінь і знову зима. Навесні багато дерев розпускають листя.',
     'Зима → весна → літо → осінь → зима.', [
         ('Яка пора року приходить після зими?', 'choice', ['Весна', 'Осінь', 'Літо'], 'Весна', 'Подивись на послідовність у поясненні.', 0),
         ('Доповни послідовність: весна, літо, … Напиши пору року.', 'text', [], 'осінь', 'Ця пора року йде перед зимою.', 0),
         ('Запиши по черзі: зима, весна, літо. Розділяй слова комами.', 'sequence', [], 'зима,весна,літо', 'Почни із зими.', 0),
     ]),
    ('creative', 'Безпечні цифрові звички', 'Вчимося берегти особисту інформацію.',
     'Пароль допомагає захистити обліковий запис. Не надсилай його в повідомленнях. Якщо незнайомець просить адресу чи пароль, звернися до дорослого, якому довіряєш.',
     'Незнайоме прохання → зупинись → поклич довіреного дорослого.', [
         ('Незнайомець просить твій пароль. Що зробити?', 'choice', ['Покликати довіреного дорослого', 'Надіслати пароль', 'Опублікувати пароль'], 'Покликати довіреного дорослого', 'Попросити підтримки — добра ідея.', 0),
         ('Що допомагає захистити обліковий запис?', 'choice', ['Пароль', 'Колір екрана', 'Гучність'], 'Пароль', 'Згадай перше речення пояснення.', 0),
         ('Чи варто публікувати свою домашню адресу? Напиши «так» або «ні».', 'text', [], 'ні', 'Адреса — особиста інформація.', 0),
     ]),
]
for course_slug, title, summary, introduction, visual, exercises in EXTRA_LESSONS:
    for course_data in DATA:
        if course_data[0] == course_slug:
            course_data[-1].append((title, summary, introduction, visual, exercises))
            break

class Command(BaseCommand):
    help='Create fictional demonstration accounts and content. Development only.'
    def add_arguments(self, parser):
        parser.add_argument('--sample-progress', action='store_true', help='Add illustrative progress for a new demo learner.')

    @transaction.atomic
    def handle(self,*args,**options):
        if not settings.DEMO_ENABLED: raise CommandError('Demo is disabled.')
        profiles={}
        new_child=False
        for role,name in [('child','Марко'),('parent','Олена'),('teacher','Анна')]:
            user,created=get_user_model().objects.get_or_create(username=f'demo_{role}',defaults={'is_staff':False,'is_superuser':False})
            if created: user.set_unusable_password(); user.save()
            if role=='child': new_child=created
            if user.is_staff or user.is_superuser or user.has_usable_password() or not user.is_active: raise CommandError('Refusing to use privileged demo account.')
            profile,_=Profile.objects.get_or_create(user=user,defaults={'role':role,'display_name':name})
            if profile.role!=role: raise CommandError('Demo role mismatch.')
            profiles[role]=profile
        child=profiles['child']
        Preferences.objects.get_or_create(child=child)
        for role in ['parent','teacher']: ChildLink.objects.get_or_create(child=child,adult=profiles[role])
        Consent.objects.get_or_create(guardian=profiles['parent'],child=child,purpose='fictional_demo')
        for slug,title,desc,color,icon,lessons in DATA:
            course,_=Course.objects.get_or_create(slug=slug,defaults=dict(title=title,description=desc,color=color,icon=icon))
            Enrollment.objects.get_or_create(child=child,course=course)
            for i,(title,summary,intro,visual,exercises) in enumerate(lessons):
                lesson,_=Lesson.objects.get_or_create(course=course,title=title,defaults=dict(summary=summary,introduction=intro,visual_description=visual,position=i,published=True,author=profiles['teacher']))
                for j,(prompt,kind,choices,answer,hint,count) in enumerate(exercises):
                    Exercise.objects.get_or_create(lesson=lesson,position=j,defaults=dict(prompt=prompt,kind=kind,options=choices,answer=answer,hint=hint,visual_count=count))
        for title,target in [('Рахувати предмети до десяти',4),('Читати короткі слова',3),('Складати послідовності дій',3)]:
            Goal.objects.get_or_create(child=child,title=title,defaults={'target':target})
        if options.get('sample_progress') and new_child:
            lesson=Lesson.objects.filter(course__slug='words',title='Слова зимового дня').first()
            if lesson:
                for exercise in lesson.exercises.all():
                    Attempt.objects.create(child=child,exercise=exercise,response=exercise.answer,correct=True)
                LessonProgress.objects.get_or_create(child=child,lesson=lesson,defaults={'completed':True})
                WorldItem.objects.get_or_create(child=child,lesson=lesson,defaults={'title':'Завершений урок'})
            SupportRequest.objects.create(child=child,need='repeat')
            child.goals.filter(title='Читати короткі слова').update(achieved=1)
        if options.get('verbosity', 1):
            self.stdout.write(self.style.SUCCESS('SNOWLY demo ready.'))
