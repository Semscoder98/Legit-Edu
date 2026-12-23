from django.db import models
from django.utils.text import slugify


class Institution(models.Model):
    INSTITUTION_TYPE_CHOICES = [
        ('federal_uni', 'Federal University'),
        ('state_uni', 'State University'),
        ('private_uni', 'Private University'),
        ('polytechnic', 'Polytechnic'),
        ('college_of_edu', 'College of Education'),
    ]

    SCREENING_MODE_CHOICES = [
        ('jamb_olevel', "JAMB + O'Level Screening (No Written Exam)"),
        ('jamb_putme_olevel', "JAMB + Post-UTME + O'Level Composite"),
        ('jamb_putme', 'JAMB + Post-UTME Exam Only'),
    ]

    GRADING_SCALE_CHOICES = [
        ('5.0', '5.0 CGPA University Scale'),
        ('4.0', '4.0 CGPA Polytechnic / 4-Point Scale'),
    ]

    name = models.CharField(max_length=180, unique=True)
    short_name = models.CharField(max_length=30, db_index=True)
    slug = models.SlugField(max_length=100, unique=True)
    institution_type = models.CharField(
        max_length=20, choices=INSTITUTION_TYPE_CHOICES, default='federal_uni'
    )
    state = models.CharField(max_length=60)
    city = models.CharField(max_length=80, blank=True)
    website_url = models.URLField(blank=True)
    portal_url = models.URLField(blank=True)

    # Admission & Screening Parameters
    jamb_cutoff_general = models.PositiveIntegerField(
        default=180, help_text='General institutional minimum JAMB UTME score'
    )
    screening_mode = models.CharField(
        max_length=25, choices=SCREENING_MODE_CHOICES, default='jamb_putme_olevel'
    )
    jamb_weight = models.FloatField(
        default=50.0, help_text='Percentage weight of JAMB UTME (out of 100)'
    )
    putme_weight = models.FloatField(
        default=30.0, help_text='Percentage weight of Post-UTME screening exam (0 if none)'
    )
    putme_max_raw = models.FloatField(
        default=100.0,
        help_text='Maximum raw score on Post-UTME exam (e.g. 30 for UNILAG, 40 for OAU, 100 for UI/UNIBEN)',
    )
    olevel_weight = models.FloatField(
        default=20.0, help_text="Percentage weight of O'Level results (0 if not scored in aggregate)"
    )
    olevel_subjects_counted = models.PositiveIntegerField(
        default=5, help_text="Number of relevant O'Level subjects scored"
    )
    olevel_scale = models.JSONField(
        default=dict,
        blank=True,
        help_text='Grade-to-point mapping e.g. {"A1": 4.0, "B2": 3.6, "B3": 3.2, "C4": 2.8, "C5": 2.4, "C6": 2.0}',
    )
    accepts_two_sittings = models.BooleanField(default=True)
    one_sitting_bonus = models.FloatField(
        default=0.0,
        help_text='Bonus points added to aggregate for single-sitting O-level (if applicable)',
    )
    two_sitting_penalty = models.FloatField(
        default=0.0,
        help_text='Points deducted from aggregate when combining two O-level sittings (if applicable)',
    )
    two_sitting_policy = models.CharField(
        max_length=255,
        blank=True,
        help_text='Concise policy note regarding single vs combined sittings',
    )
    formula_summary = models.CharField(
        max_length=255,
        help_text='Short formula line shown in calculator header',
    )
    formula_notes = models.TextField(
        blank=True,
        help_text='Detailed explanation of institutional Senate screening guidelines',
    )
    grading_scale = models.CharField(
        max_length=10, choices=GRADING_SCALE_CHOICES, default='5.0'
    )

    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return f'{self.short_name} — {self.name}'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.short_name or self.name)[:100]
        super().save(*args, **kwargs)

    @property
    def requires_putme(self):
        return self.screening_mode in ('jamb_putme_olevel', 'jamb_putme') and self.putme_weight > 0

    @property
    def scores_olevel(self):
        return self.screening_mode in ('jamb_olevel', 'jamb_putme_olevel') and self.olevel_weight > 0

    def to_calculator_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'short_name': self.short_name,
            'slug': self.slug,
            'institution_type': self.institution_type,
            'institution_type_label': self.get_institution_type_display(),
            'state': self.state,
            'city': self.city,
            'jamb_cutoff_general': self.jamb_cutoff_general,
            'screening_mode': self.screening_mode,
            'screening_mode_label': self.get_screening_mode_display(),
            'jamb_weight': self.jamb_weight,
            'putme_weight': self.putme_weight,
            'putme_max_raw': self.putme_max_raw,
            'olevel_weight': self.olevel_weight,
            'olevel_subjects_counted': self.olevel_subjects_counted,
            'olevel_scale': self.olevel_scale or {},
            'accepts_two_sittings': self.accepts_two_sittings,
            'one_sitting_bonus': self.one_sitting_bonus,
            'two_sitting_penalty': self.two_sitting_penalty,
            'two_sitting_policy': self.two_sitting_policy,
            'formula_summary': self.formula_summary,
            'formula_notes': self.formula_notes,
            'grading_scale': self.grading_scale,
            'requires_putme': self.requires_putme,
            'scores_olevel': self.scores_olevel,
            'portal_url': self.portal_url,
            'website_url': self.website_url,
        }


class Faculty(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=60, default='fa-solid fa-building-columns')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']
        verbose_name_plural = 'Faculties'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:120]
        super().save(*args, **kwargs)


class Course(models.Model):
    COMPETITIVENESS_CHOICES = [
        ('very_high', 'Very Competitive'),
        ('high', 'Competitive'),
        ('moderate', 'Moderate'),
    ]

    name = models.CharField(max_length=160, unique=True)
    slug = models.SlugField(max_length=160, unique=True)
    faculty = models.ForeignKey(Faculty, on_delete=models.CASCADE, related_name='courses')
    degree_awarded = models.CharField(max_length=40, default='B.Sc.')
    duration_years = models.PositiveIntegerField(default=4)
    overview = models.TextField(blank=True)
    career_paths = models.CharField(
        max_length=350, blank=True, help_text='Comma-separated career opportunities'
    )
    interest_tags = models.JSONField(
        default=list,
        blank=True,
        help_text='Interest cluster slugs e.g. ["technology", "healthcare", "law", "business"]',
    )

    # JAMB UTME Subject Combination (always includes Use of English + 3 subjects)
    utme_compulsory_subjects = models.JSONField(
        default=list,
        help_text='Compulsory UTME subjects e.g. ["English Language", "Mathematics", "Physics"]',
    )
    utme_elective_subjects = models.JSONField(
        default=list,
        blank=True,
        help_text='Acceptable elective UTME subjects to complete the 4-subject combination',
    )
    utme_combination_note = models.CharField(
        max_length=300, help_text='Clear summary of the 4 UTME subjects required'
    )

    # O'Level Requirements (WAEC / NECO / NABTEB)
    olevel_compulsory_subjects = models.JSONField(
        default=list,
        help_text='Compulsory O-Level credit subjects (C6 or better)',
    )
    olevel_elective_subjects = models.JSONField(
        default=list,
        blank=True,
        help_text='Acceptable elective O-Level credit subjects to reach 5 credits',
    )
    olevel_min_credits = models.PositiveIntegerField(default=5)
    olevel_max_sittings = models.PositiveIntegerField(
        default=2, help_text='Default max sittings (1 for strict courses like Medicine)'
    )
    olevel_requirement_note = models.TextField(
        help_text='Official WAEC/NECO/NABTEB O-Level credit summary'
    )

    # Direct Entry (200 Level)
    direct_entry_requirements = models.TextField(
        blank=True, help_text='A-Level, JUPEB, IJMB, ND, HND, or NCE Direct Entry requirements'
    )

    typical_jamb_cutoff = models.PositiveIntegerField(default=200)
    competitiveness = models.CharField(
        max_length=20, choices=COMPETITIVENESS_CHOICES, default='high'
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.degree_awarded})'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:160]
        super().save(*args, **kwargs)

    @property
    def career_list(self):
        return [c.strip() for c in (self.career_paths or '').split(',') if c.strip()]

    def recommended_five_olevel_subjects(self):
        """Return 5 best default O'Level subjects for calculator pre-fill."""
        subjects = list(self.olevel_compulsory_subjects or [])
        for elec in (self.olevel_elective_subjects or []):
            if len(subjects) >= 5:
                break
            if elec not in subjects:
                subjects.append(elec)
        defaults = ['English Language', 'Mathematics', 'Biology', 'Economics', 'Civic Education']
        for d in defaults:
            if len(subjects) >= 5:
                break
            if d not in subjects:
                subjects.append(d)
        return subjects[:5]


class InstitutionCourse(models.Model):
    institution = models.ForeignKey(
        Institution, on_delete=models.CASCADE, related_name='offerings'
    )
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name='institution_offerings'
    )
    merit_cutoff = models.FloatField(
        null=True, blank=True, help_text='Recent Merit Aggregate Cut-Off (%)'
    )
    catchment_cutoff = models.FloatField(
        null=True, blank=True, help_text='Recent Catchment / ELDS Aggregate Cut-Off (%)'
    )
    min_jamb_score = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Course-specific minimum UTME score (overrides general institutional cutoff if set)',
    )
    max_sittings_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Override max O-Level sittings (e.g. 1 for UNILAG/LASU Medicine)',
    )
    special_utme_note = models.TextField(
        blank=True, help_text='Institution-specific IBASS remark or UTME subject waiver'
    )
    special_olevel_note = models.TextField(
        blank=True, help_text='Institution-specific O-Level stipulation or waiver'
    )
    special_de_note = models.TextField(
        blank=True, help_text='Institution-specific Direct Entry remark'
    )
    is_offered = models.BooleanField(default=True)

    class Meta:
        unique_together = ('institution', 'course')
        ordering = ['institution__order', 'course__name']
        verbose_name = 'Institution Course Offering'
        verbose_name_plural = 'Institution Course Offerings'

    def __str__(self):
        return f'{self.institution.short_name} — {self.course.name}'

    @property
    def effective_min_jamb(self):
        return self.min_jamb_score or self.institution.jamb_cutoff_general

    @property
    def effective_max_sittings(self):
        if self.max_sittings_override is not None:
            return self.max_sittings_override
        if not self.institution.accepts_two_sittings:
            return 1
        return self.course.olevel_max_sittings
