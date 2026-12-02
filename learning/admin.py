from django.contrib import admin
from .models import Profile, ChildLink, Preferences, Course, Lesson, Exercise, Enrollment, LessonProgress, Attempt, Goal, SupportRequest, WorldItem, Consent

class ExerciseInline(admin.TabularInline):
    model=Exercise
    extra=0

@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display=('title','course','published','author','position')
    list_filter=('course','published')
    inlines=[ExerciseInline]

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display=('display_name','role','user')
    list_filter=('role',)

@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display=('child','exercise','correct','created_at')
    readonly_fields=('child','exercise','response','correct','created_at')
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False

admin.site.register([ChildLink,Preferences,Course,Exercise,Enrollment,LessonProgress,Goal,SupportRequest,WorldItem,Consent])
admin.site.site_header='SNOWLY · Управління платформою'
