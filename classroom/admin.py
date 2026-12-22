from django.contrib import admin
from django.utils.html import format_html
from .models import (
    ExamType,
    Subject,
    Topic,
    Question,
    QuestionDiscussion,
    QuestionBookmark,
    ExamAttempt,
    AttemptAnswer,
    QuestionImportBatch,
)


@admin.register(ExamType)
class ExamTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'short_code', 'slug', 'default_duration_minutes', 'default_subjects_count', 'max_score', 'question_count', 'is_active', 'order']
    list_editable = ['is_active', 'order']
    prepopulated_fields = {'slug': ('name',)}

    def question_count(self, obj):
        return obj.questions.filter(is_active=True).count()
    question_count.short_description = 'Questions'


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'category', 'is_compulsory_for_jamb', 'question_count', 'is_active', 'order']
    list_filter = ['category', 'is_compulsory_for_jamb', 'is_active']
    list_editable = ['category', 'is_compulsory_for_jamb', 'is_active', 'order']
    search_fields = ['name', 'code']
    prepopulated_fields = {'slug': ('name',)}

    def question_count(self, obj):
        return obj.questions.filter(is_active=True).count()
    question_count.short_description = 'Questions'


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ['name', 'subject', 'slug']
    list_filter = ['subject']
    search_fields = ['name', 'subject__name']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ['short_question', 'exam_type', 'subject', 'year', 'topic', 'correct_option', 'is_verified', 'is_active', 'source_reference']
    list_filter = ['exam_type', 'subject', 'year', 'difficulty', 'is_verified', 'is_active', 'import_batch']
    search_fields = ['question_text', 'option_a', 'option_b', 'option_c', 'option_d', 'explanation', 'source_reference']
    list_editable = ['is_verified', 'is_active']
    readonly_fields = ['content_hash', 'created_at', 'updated_at']
    raw_id_fields = ['topic', 'import_batch', 'created_by']
    fieldsets = (
        ('Classification', {'fields': ('exam_type', 'subject', 'topic', 'year', 'section', 'difficulty')}),
        ('Question Content', {'fields': ('passage', 'question_text', 'question_image')}),
        ('Options & Answer', {'fields': ('option_a', 'option_b', 'option_c', 'option_d', 'option_e', 'correct_option', 'explanation')}),
        ('Verification & Provenance', {'fields': ('source_reference', 'is_verified', 'is_active', 'import_batch', 'created_by', 'content_hash', 'created_at', 'updated_at')}),
    )

    def short_question(self, obj):
        return (obj.question_text[:85] + '...') if len(obj.question_text) > 85 else obj.question_text
    short_question.short_description = 'Question'

    actions = ['mark_verified', 'mark_inactive']

    @admin.action(description='Mark selected questions as verified & active')
    def mark_verified(self, request, queryset):
        queryset.update(is_verified=True, is_active=True)

    @admin.action(description='Deactivate selected questions')
    def mark_inactive(self, request, queryset):
        queryset.update(is_active=False)


@admin.register(QuestionDiscussion)
class QuestionDiscussionAdmin(admin.ModelAdmin):
    list_display = ['display_name', 'question', 'is_approved', 'created_at']
    list_editable = ['is_approved']
    list_filter = ['is_approved', 'created_at']
    search_fields = ['body', 'guest_name', 'author__username']


@admin.register(QuestionBookmark)
class QuestionBookmarkAdmin(admin.ModelAdmin):
    list_display = ['user', 'question', 'created_at']
    list_filter = ['created_at']
    raw_id_fields = ['user', 'question']


class AttemptAnswerInline(admin.TabularInline):
    model = AttemptAnswer
    extra = 0
    readonly_fields = ['order', 'subject', 'question', 'selected_option', 'is_correct', 'is_flagged']
    can_delete = False


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ['display_candidate', 'exam_type', 'mode', 'score_summary', 'scaled_score', 'is_completed', 'started_at']
    list_filter = ['exam_type', 'mode', 'is_completed', 'started_at']
    search_fields = ['candidate_name', 'user__username']
    readonly_fields = ['session_uuid', 'started_at', 'completed_at']
    inlines = [AttemptAnswerInline]

    def score_summary(self, obj):
        return format_html('<strong>{}/{}</strong> ({:.1f}%)', obj.correct_count, obj.total_questions, obj.score_percentage)
    score_summary.short_description = 'Score'


@admin.register(QuestionImportBatch)
class QuestionImportBatchAdmin(admin.ModelAdmin):
    list_display = ['source_name', 'source_type', 'exam_type', 'subject', 'year', 'imported_count', 'skipped_duplicates', 'error_count', 'uploaded_by', 'created_at']
    list_filter = ['source_type', 'exam_type', 'subject', 'created_at']
    search_fields = ['source_name', 'notes']
    readonly_fields = ['created_at']
