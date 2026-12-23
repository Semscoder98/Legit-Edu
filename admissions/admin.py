from django import forms
from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .models import Course, Faculty, Institution, InstitutionCourse


class InstitutionAdminForm(forms.ModelForm):
    """User-friendly admin form exposing O'Level grade points as simple numeric inputs (no raw JSON needed)."""

    grade_a1 = forms.FloatField(label='A1 Points', required=False, initial=0.0, min_value=0.0)
    grade_b2 = forms.FloatField(label='B2 Points', required=False, initial=0.0, min_value=0.0)
    grade_b3 = forms.FloatField(label='B3 Points', required=False, initial=0.0, min_value=0.0)
    grade_c4 = forms.FloatField(label='C4 Points', required=False, initial=0.0, min_value=0.0)
    grade_c5 = forms.FloatField(label='C5 Points', required=False, initial=0.0, min_value=0.0)
    grade_c6 = forms.FloatField(label='C6 Points', required=False, initial=0.0, min_value=0.0)
    grade_d7 = forms.FloatField(label='D7 Points', required=False, initial=0.0, min_value=0.0)
    grade_e8 = forms.FloatField(label='E8 Points', required=False, initial=0.0, min_value=0.0)
    grade_f9 = forms.FloatField(label='F9 Points', required=False, initial=0.0, min_value=0.0)

    class Meta:
        model = Institution
        exclude = ('olevel_scale',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        scale = (self.instance.olevel_scale or {}) if self.instance and self.instance.pk else {}
        for grade in ('A1', 'B2', 'B3', 'C4', 'C5', 'C6', 'D7', 'E8', 'F9'):
            self.fields[f'grade_{grade.lower()}'].initial = scale.get(grade, 0.0)

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get('screening_mode')
        jw = float(cleaned.get('jamb_weight') or 0)
        pw = float(cleaned.get('putme_weight') or 0)
        ow = float(cleaned.get('olevel_weight') or 0)

        if mode == 'jamb_olevel' and pw > 0:
            self.add_error('putme_weight', 'Set Post-UTME Weight to 0 when Screening Mode is JAMB + O\'Level (No Written Exam).')
        if mode == 'jamb_putme' and ow > 0:
            self.add_error('olevel_weight', 'Set O\'Level Weight to 0 when Screening Mode is JAMB + Post-UTME Exam Only.')

        total = round(jw + pw + ow, 2)
        if abs(total - 100.0) > 0.05:
            raise forms.ValidationError(
                f'Component weights must total 100% (currently JAMB {jw}% + Post-UTME {pw}% + O\'Level {ow}% = {total}%).'
            )
        return cleaned

    def save(self, commit=True):
        inst = super().save(commit=False)
        if inst.screening_mode in ('jamb_olevel', 'jamb_putme_olevel') and (inst.olevel_weight or 0) > 0:
            inst.olevel_scale = {
                grade: float(self.cleaned_data.get(f'grade_{grade.lower()}') or 0.0)
                for grade in ('A1', 'B2', 'B3', 'C4', 'C5', 'C6', 'D7', 'E8', 'F9')
            }
        else:
            inst.olevel_scale = {}
        if commit:
            inst.save()
            self.save_m2m()
        return inst


class CourseAdminForm(forms.ModelForm):
    """Comma-separated subject & tag fields so admins never have to hand-edit JSON lists."""

    utme_compulsory_text = forms.CharField(
        label='UTME Compulsory Subjects',
        help_text='Comma-separated, e.g. English Language, Mathematics, Physics',
        widget=forms.TextInput(attrs={'style': 'width: 90%;'}),
    )
    utme_elective_text = forms.CharField(
        label='UTME Elective Subjects',
        required=False,
        help_text='Comma-separated acceptable electives to complete 4 subjects (leave blank if all 4 are fixed).',
        widget=forms.TextInput(attrs={'style': 'width: 90%;'}),
    )
    olevel_compulsory_text = forms.CharField(
        label="O'Level Compulsory Credits",
        help_text='Comma-separated mandatory WAEC/NECO credit subjects, e.g. English Language, Mathematics, Physics, Chemistry',
        widget=forms.TextInput(attrs={'style': 'width: 90%;'}),
    )
    olevel_elective_text = forms.CharField(
        label="O'Level Elective Credits",
        required=False,
        help_text='Comma-separated acceptable elective credit subjects to reach 5 credits.',
        widget=forms.TextInput(attrs={'style': 'width: 90%;'}),
    )
    interest_tags_text = forms.CharField(
        label='Advisor Interest Tags',
        required=False,
        help_text='Comma-separated slugs from: healthcare, technology, engineering, law, business, media, science, environment',
        widget=forms.TextInput(attrs={'style': 'width: 90%;'}),
    )

    class Meta:
        model = Course
        exclude = (
            'utme_compulsory_subjects',
            'utme_elective_subjects',
            'olevel_compulsory_subjects',
            'olevel_elective_subjects',
            'interest_tags',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['utme_compulsory_text'].initial = ', '.join(self.instance.utme_compulsory_subjects or [])
            self.fields['utme_elective_text'].initial = ', '.join(self.instance.utme_elective_subjects or [])
            self.fields['olevel_compulsory_text'].initial = ', '.join(self.instance.olevel_compulsory_subjects or [])
            self.fields['olevel_elective_text'].initial = ', '.join(self.instance.olevel_elective_subjects or [])
            self.fields['interest_tags_text'].initial = ', '.join(self.instance.interest_tags or [])

    @staticmethod
    def _split_csv(raw):
        return [item.strip() for item in (raw or '').split(',') if item.strip()]

    def save(self, commit=True):
        course = super().save(commit=False)
        course.utme_compulsory_subjects = self._split_csv(self.cleaned_data.get('utme_compulsory_text'))
        course.utme_elective_subjects = self._split_csv(self.cleaned_data.get('utme_elective_text'))
        course.olevel_compulsory_subjects = self._split_csv(self.cleaned_data.get('olevel_compulsory_text'))
        course.olevel_elective_subjects = self._split_csv(self.cleaned_data.get('olevel_elective_text'))
        course.interest_tags = [t.lower() for t in self._split_csv(self.cleaned_data.get('interest_tags_text'))]
        if commit:
            course.save()
            self.save_m2m()
        return course


class InstitutionCourseInline(admin.TabularInline):
    model = InstitutionCourse
    extra = 2
    autocomplete_fields = ('course',)
    fields = (
        'course',
        'merit_cutoff',
        'catchment_cutoff',
        'min_jamb_score',
        'max_sittings_override',
        'special_utme_note',
        'special_olevel_note',
        'is_offered',
    )


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    form = InstitutionAdminForm
    list_display = (
        'short_name',
        'name',
        'institution_type',
        'state',
        'jamb_cutoff_general',
        'weight_split_display',
        'offerings_count',
        'accepts_two_sittings',
        'is_featured',
        'is_active',
    )
    list_editable = ('jamb_cutoff_general', 'is_featured', 'is_active')
    list_filter = ('institution_type', 'screening_mode', 'accepts_two_sittings', 'grading_scale', 'is_featured', 'is_active')
    search_fields = ('name', 'short_name', 'state', 'city')
    prepopulated_fields = {'slug': ('short_name',)}
    inlines = [InstitutionCourseInline]
    fieldsets = (
        ('Institution Identity', {
            'fields': (
                ('name', 'short_name'),
                ('slug', 'institution_type'),
                ('state', 'city'),
                ('website_url', 'portal_url'),
                'grading_scale',
            )
        }),
        ('Aggregate / Screening Formula (Editable Anytime)', {
            'description': 'Update weights whenever an institution Senate revises its Post-UTME or screening formula. JAMB + Post-UTME + O\'Level weights must total 100%.',
            'fields': (
                ('jamb_cutoff_general', 'screening_mode'),
                ('jamb_weight', 'putme_weight', 'putme_max_raw', 'olevel_weight'),
                'olevel_subjects_counted',
                ('accepts_two_sittings', 'one_sitting_bonus', 'two_sitting_penalty'),
                'two_sitting_policy',
                'formula_summary',
                'formula_notes',
            )
        }),
        ("O'Level Grade Point Table (Used when O'Level Weight > 0)", {
            'description': 'Assign exact Senate points per grade (e.g., UNILAG: A1=4.0..C6=2.0; LASU: A1=10..C6=5; OAU: A1=2.0..C6=1.0). Leave as 0 for institutions that do not score O\'Level.',
            'fields': (
                ('grade_a1', 'grade_b2', 'grade_b3'),
                ('grade_c4', 'grade_c5', 'grade_c6'),
                ('grade_d7', 'grade_e8', 'grade_f9'),
            )
        }),
        ('Display Settings', {
            'fields': (('is_featured', 'is_active', 'order'),)
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_offerings_count=Count('offerings'))

    @admin.display(description='Weight Split (J:P:O)')
    def weight_split_display(self, obj):
        return format_html(
            '<strong>{}%</strong> : {}% : {}%',
            f'{obj.jamb_weight:.0f}',
            f'{obj.putme_weight:.0f}',
            f'{obj.olevel_weight:.0f}',
        )

    @admin.display(description='Courses', ordering='_offerings_count')
    def offerings_count(self, obj):
        return obj._offerings_count


@admin.register(Faculty)
class FacultyAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'order')
    list_editable = ('order',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    form = CourseAdminForm
    list_display = (
        'name',
        'faculty',
        'degree_awarded',
        'duration_years',
        'typical_jamb_cutoff',
        'competitiveness',
        'olevel_max_sittings',
        'is_active',
    )
    list_editable = ('typical_jamb_cutoff', 'competitiveness', 'is_active')
    list_filter = ('faculty', 'competitiveness', 'olevel_max_sittings', 'is_active')
    search_fields = ('name', 'utme_combination_note', 'career_paths')
    prepopulated_fields = {'slug': ('name',)}
    fieldsets = (
        ('Programme Details', {
            'fields': (
                ('name', 'slug'),
                ('faculty', 'degree_awarded', 'duration_years'),
                'overview',
                'career_paths',
                'interest_tags_text',
                ('typical_jamb_cutoff', 'competitiveness', 'is_active'),
            )
        }),
        ('JAMB UTME Subject Combination', {
            'fields': (
                'utme_compulsory_text',
                'utme_elective_text',
                'utme_combination_note',
            )
        }),
        ("O'Level & Direct Entry Requirements", {
            'fields': (
                'olevel_compulsory_text',
                'olevel_elective_text',
                ('olevel_min_credits', 'olevel_max_sittings'),
                'olevel_requirement_note',
                'direct_entry_requirements',
            )
        }),
    )


@admin.register(InstitutionCourse)
class InstitutionCourseAdmin(admin.ModelAdmin):
    list_display = (
        'institution',
        'course',
        'merit_cutoff',
        'catchment_cutoff',
        'min_jamb_score',
        'max_sittings_override',
        'is_offered',
    )
    list_editable = ('merit_cutoff', 'catchment_cutoff', 'min_jamb_score', 'max_sittings_override', 'is_offered')
    list_filter = ('institution', 'course__faculty', 'is_offered')
    search_fields = ('institution__name', 'institution__short_name', 'course__name')
    autocomplete_fields = ('institution', 'course')
    list_per_page = 50
