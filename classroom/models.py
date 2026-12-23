import hashlib
import os
import re
import uuid
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils.text import slugify


ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5MB


def validate_question_image(uploaded_file):
    if not uploaded_file:
        return
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('Question image must be JPG, PNG, WEBP, or GIF.')
    if getattr(uploaded_file, 'size', 0) and uploaded_file.size > MAX_IMAGE_SIZE:
        raise ValidationError('Question image must be 5MB or smaller.')


def compute_question_hash(exam_type_id, subject_id, question_text):
    normalized = re.sub(r'\s+', ' ', (question_text or '').strip().lower())
    raw = f'{exam_type_id}:{subject_id}:{normalized}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


class ExamType(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True, max_length=120)
    short_code = models.CharField(max_length=20, help_text='e.g. UTME, WASSCE, NECO, PUTME')
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=60, default='fa-solid fa-graduation-cap')
    accent_color = models.CharField(max_length=20, default='#FCAF01')
    default_duration_minutes = models.PositiveIntegerField(default=120)
    default_subjects_count = models.PositiveIntegerField(default=4)
    default_questions_per_subject = models.PositiveIntegerField(default=40)
    max_score = models.PositiveIntegerField(default=400)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Subject(models.Model):
    CATEGORY_CHOICES = [
        ('compulsory', 'Compulsory'),
        ('science', 'Science'),
        ('commercial', 'Commercial'),
        ('arts', 'Arts & Humanities'),
        ('general', 'General'),
    ]

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(unique=True, max_length=120)
    code = models.CharField(max_length=16, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='general')
    is_compulsory_for_jamb = models.BooleanField(default=False)
    icon = models.CharField(max_length=60, default='fa-solid fa-book-open')
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        if not self.code:
            self.code = self.name[:3].upper()
        super().save(*args, **kwargs)


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='topics')
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160)

    class Meta:
        unique_together = ('subject', 'slug')
        ordering = ['subject__name', 'name']

    def __str__(self):
        return f'{self.subject.name} — {self.name}'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:160] or 'topic'
        super().save(*args, **kwargs)


class QuestionImportBatch(models.Model):
    SOURCE_CHOICES = [
        ('pdf', 'PDF Document'),
        ('csv', 'CSV Template'),
        ('json', 'JSON Template'),
        ('api', 'External API / URL'),
        ('manual', 'Manual Entry'),
        ('seed', 'Verified Starter Pack'),
    ]

    source_type = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='csv')
    source_name = models.CharField(max_length=255)
    exam_type = models.ForeignKey(ExamType, on_delete=models.SET_NULL, null=True, blank=True)
    subject = models.ForeignKey(Subject, on_delete=models.SET_NULL, null=True, blank=True)
    year = models.PositiveIntegerField(null=True, blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    imported_count = models.PositiveIntegerField(default=0)
    skipped_duplicates = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Question import batches'

    def __str__(self):
        return f'{self.get_source_type_display()}: {self.source_name} ({self.imported_count} added)'


class Question(models.Model):
    OPTION_CHOICES = [
        ('A', 'Option A'),
        ('B', 'Option B'),
        ('C', 'Option C'),
        ('D', 'Option D'),
        ('E', 'Option E'),
    ]
    DIFFICULTY_CHOICES = [
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    ]

    exam_type = models.ForeignKey(ExamType, on_delete=models.CASCADE, related_name='questions')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='questions')
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name='questions')
    year = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    section = models.CharField(max_length=150, blank=True, help_text='Optional instruction or section e.g. Comprehension, Lexis & Structure')
    passage = models.TextField(blank=True, help_text='Optional shared passage or instruction context')
    question_text = models.TextField()
    question_image = models.ImageField(upload_to='classroom/questions/', blank=True, null=True)
    option_a = models.TextField(blank=True, default='')
    option_a_image = models.ImageField(upload_to='classroom/options/', blank=True, null=True)
    option_b = models.TextField(blank=True, default='')
    option_b_image = models.ImageField(upload_to='classroom/options/', blank=True, null=True)
    option_c = models.TextField(blank=True, default='')
    option_c_image = models.ImageField(upload_to='classroom/options/', blank=True, null=True)
    option_d = models.TextField(blank=True, default='')
    option_d_image = models.ImageField(upload_to='classroom/options/', blank=True, null=True)
    option_e = models.TextField(blank=True, default='')
    option_e_image = models.ImageField(upload_to='classroom/options/', blank=True, null=True)
    correct_option = models.CharField(max_length=1, choices=OPTION_CHOICES)
    explanation = models.TextField(blank=True, help_text='Step-by-step worked solution or explanation')
    explanation_image = models.ImageField(upload_to='classroom/explanations/', blank=True, null=True)
    difficulty = models.CharField(max_length=12, choices=DIFFICULTY_CHOICES, default='medium')
    source_reference = models.CharField(max_length=255, blank=True, help_text='e.g. JAMB UTME 2022, Uploaded PDF, ALOC API')
    content_hash = models.CharField(max_length=64, db_index=True, blank=True, editable=False)
    is_verified = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='authored_questions')
    import_batch = models.ForeignKey(QuestionImportBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name='questions')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-year', '-created_at']
        indexes = [
            models.Index(fields=['exam_type', 'subject', 'is_active']),
            models.Index(fields=['subject', 'year']),
        ]

    def __str__(self):
        yr = f' ({self.year})' if self.year else ''
        return f'[{self.exam_type.short_code} {self.subject.code}{yr}] {self.question_text[:70]}'

    def clean(self):
        for img_field in (
            self.question_image,
            self.option_a_image,
            self.option_b_image,
            self.option_c_image,
            self.option_d_image,
            self.option_e_image,
            self.explanation_image,
        ):
            validate_question_image(img_field)

        for letter, text, img in (
            ('A', self.option_a, self.option_a_image),
            ('B', self.option_b, self.option_b_image),
            ('C', self.option_c, self.option_c_image),
            ('D', self.option_d, self.option_d_image),
        ):
            if not ((text or '').strip() or img):
                raise ValidationError(f'Option {letter} must have text or a diagram image.')

        if self.correct_option == 'E' and not ((self.option_e or '').strip() or self.option_e_image):
            raise ValidationError('Correct option is E, so Option E must have text or a diagram image.')

    def save(self, *args, **kwargs):
        self.correct_option = (self.correct_option or 'A').strip().upper()[:1]
        if self.exam_type_id and self.subject_id and self.question_text:
            self.content_hash = compute_question_hash(self.exam_type_id, self.subject_id, self.question_text)
        super().save(*args, **kwargs)

    @property
    def has_diagram(self):
        return bool(
            self.question_image
            or self.option_a_image
            or self.option_b_image
            or self.option_c_image
            or self.option_d_image
            or self.option_e_image
            or self.explanation_image
        )

    def get_options_detailed(self):
        opts = [
            {'letter': 'A', 'text': self.option_a, 'image': self.option_a_image.url if self.option_a_image else ''},
            {'letter': 'B', 'text': self.option_b, 'image': self.option_b_image.url if self.option_b_image else ''},
            {'letter': 'C', 'text': self.option_c, 'image': self.option_c_image.url if self.option_c_image else ''},
            {'letter': 'D', 'text': self.option_d, 'image': self.option_d_image.url if self.option_d_image else ''},
        ]
        if (self.option_e and self.option_e.strip()) or self.option_e_image:
            opts.append({
                'letter': 'E',
                'text': self.option_e,
                'image': self.option_e_image.url if self.option_e_image else '',
            })
        return opts

    def get_options_list(self):
        return [(o['letter'], o['text']) for o in self.get_options_detailed()]

    def get_option_text(self, letter):
        mapping = {
            'A': self.option_a,
            'B': self.option_b,
            'C': self.option_c,
            'D': self.option_d,
            'E': self.option_e,
        }
        return mapping.get((letter or '').upper(), '')


class QuestionDiscussion(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='discussions')
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    guest_name = models.CharField(max_length=80, blank=True, default='')
    body = models.TextField()
    is_approved = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    @property
    def display_name(self):
        if self.author:
            return self.author.get_full_name() or self.author.username
        return self.guest_name or 'Student'

    def __str__(self):
        return f'Discussion by {self.display_name} on Q#{self.question_id}'


class QuestionBookmark(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='question_bookmarks')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='bookmarks')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'question')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} bookmarked Q#{self.question_id}'


class ExamAttempt(models.Model):
    MODE_CHOICES = [
        ('exam', 'Exam Mode (Timed)'),
        ('practice', 'Study / Practice Mode (Untimed)'),
    ]

    session_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='exam_attempts')
    candidate_name = models.CharField(max_length=120, blank=True, default='')
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    exam_type = models.ForeignKey(ExamType, on_delete=models.CASCADE, related_name='attempts')
    mode = models.CharField(max_length=15, choices=MODE_CHOICES, default='exam')
    subjects = models.ManyToManyField(Subject, related_name='attempts')
    duration_minutes = models.PositiveIntegerField(default=60, help_text='0 means untimed')
    total_questions = models.PositiveIntegerField(default=0)
    answered_count = models.PositiveIntegerField(default=0)
    correct_count = models.PositiveIntegerField(default=0)
    wrong_count = models.PositiveIntegerField(default=0)
    unanswered_count = models.PositiveIntegerField(default=0)
    score_percentage = models.FloatField(default=0.0)
    scaled_score = models.PositiveIntegerField(default=0, help_text='Scaled to exam max_score (e.g. 400 for JAMB)')
    time_spent_seconds = models.PositiveIntegerField(default=0)
    is_completed = models.BooleanField(default=False)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-started_at']

    @property
    def display_candidate(self):
        if self.candidate_name:
            return self.candidate_name
        if self.user:
            return self.user.get_full_name() or self.user.username
        return 'Guest Candidate'

    def __str__(self):
        return f'{self.display_candidate} — {self.exam_type.short_code} ({self.score_percentage:.1f}%)'


class AttemptAnswer(models.Model):
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='attempt_answers')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=0)
    selected_option = models.CharField(max_length=1, blank=True, default='')
    is_correct = models.BooleanField(default=False)
    is_flagged = models.BooleanField(default=False)

    class Meta:
        ordering = ['order']
        unique_together = ('attempt', 'question')

    def __str__(self):
        return f'Attempt {self.attempt_id} Q#{self.order}: {self.selected_option or "-"}'
