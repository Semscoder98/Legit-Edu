import json
import random
from collections import OrderedDict
from decouple import config
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Avg
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .importers import (
    build_image_map_from_uploads,
    commit_questions,
    extract_text_from_pdf_bytes,
    fetch_from_external_api,
    generate_csv_template_string,
    generate_json_template_string,
    generate_zip_template_bytes,
    parse_csv_file,
    parse_json_file,
    parse_past_question_text,
    parse_year,
    parse_zip_bundle,
)
from .models import (
    AttemptAnswer,
    ExamAttempt,
    ExamType,
    Question,
    QuestionBookmark,
    QuestionDiscussion,
    QuestionImportBatch,
    Subject,
    Topic,
)


def _get_model_by_id(model_cls, raw_id):
    raw_str = str(raw_id or '').strip()
    if not raw_str.isdigit():
        return None
    return model_cls.objects.filter(id=int(raw_str)).first()


def _ensure_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _can_access_attempt(request, attempt):
    if not request.user.is_authenticated:
        return False
    return attempt.user_id == request.user.id or request.user.is_staff


def _subject_counts_queryset(exam_type=None):
    q_filter = Q(questions__is_active=True)
    if exam_type:
        q_filter &= Q(questions__exam_type=exam_type)
    return (
        Subject.objects.filter(is_active=True)
        .annotate(
            exam_question_count=Count('questions', filter=q_filter),
            total_question_count=Count('questions', filter=Q(questions__is_active=True)),
        )
        .order_by('-is_compulsory_for_jamb', 'order', 'name')
    )


def classroom_hub(request):
    exam_types = (
        ExamType.objects.filter(is_active=True)
        .annotate(question_count=Count('questions', filter=Q(questions__is_active=True)))
        .order_by('order', 'name')
    )
    subjects = _subject_counts_queryset()
    total_questions = Question.objects.filter(is_active=True).count()
    total_attempts = ExamAttempt.objects.filter(is_completed=True).count()
    total_subjects_with_q = subjects.filter(total_question_count__gt=0).count()
    top_scores = (
        ExamAttempt.objects.filter(is_completed=True, total_questions__gte=4)
        .select_related('exam_type', 'user')
        .order_by('-score_percentage', 'time_spent_seconds')[:6]
    )

    return render(request, 'classroom/hub.html', {
        'exam_types': exam_types,
        'subjects': subjects,
        'total_questions': total_questions,
        'total_attempts': total_attempts,
        'total_subjects_with_q': total_subjects_with_q,
        'top_scores': top_scores,
        'classroom_tab': 'hub',
    })


@login_required
def jamb_exam_setup(request):
    jamb = ExamType.objects.filter(slug='jamb').first() or ExamType.objects.filter(is_active=True).first()
    subjects = list(_subject_counts_queryset(exam_type=jamb))
    english = next((s for s in subjects if s.is_compulsory_for_jamb or s.slug == 'english-language'), None)
    elective_subjects = [s for s in subjects if not english or s.id != english.id]

    years = (
        Question.objects.filter(is_active=True, year__isnull=False)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )

    presets = [
        {
            'label': 'Medicine & Health',
            'icon': 'fa-solid fa-stethoscope',
            'slugs': ['biology', 'chemistry', 'physics'],
        },
        {
            'label': 'Engineering & Tech',
            'icon': 'fa-solid fa-gears',
            'slugs': ['mathematics', 'physics', 'chemistry'],
        },
        {
            'label': 'Commercial / Finance',
            'icon': 'fa-solid fa-chart-line',
            'slugs': ['mathematics', 'economics', 'commerce'],
        },
        {
            'label': 'Arts & Law',
            'icon': 'fa-solid fa-scale-balanced',
            'slugs': ['literature-in-english', 'government', 'christian-religious-studies'],
        },
        {
            'label': 'Social Sciences',
            'icon': 'fa-solid fa-landmark',
            'slugs': ['mathematics', 'economics', 'government'],
        },
    ]

    return render(request, 'classroom/jamb_setup.html', {
        'jamb': jamb,
        'english': english,
        'elective_subjects': elective_subjects,
        'years': years,
        'presets': presets,
        'classroom_tab': 'jamb',
    })


@login_required
def cbt_exam_setup(request, exam_slug=None):
    exam_types = (
        ExamType.objects.filter(is_active=True)
        .annotate(question_count=Count('questions', filter=Q(questions__is_active=True)))
        .order_by('order', 'name')
    )
    selected_exam = None
    if exam_slug:
        selected_exam = get_object_or_404(ExamType, slug=exam_slug, is_active=True)
    elif request.GET.get('exam'):
        selected_exam = ExamType.objects.filter(slug=request.GET.get('exam'), is_active=True).first()

    subjects = _subject_counts_queryset(exam_type=selected_exam)
    years = (
        Question.objects.filter(is_active=True, year__isnull=False)
        .values_list('year', flat=True)
        .distinct()
        .order_by('-year')
    )
    topics = Topic.objects.select_related('subject').annotate(
        q_count=Count('questions', filter=Q(questions__is_active=True))
    ).filter(q_count__gt=0)

    preselected_subject = request.GET.get('subject', '')

    return render(request, 'classroom/cbt_setup.html', {
        'exam_types': exam_types,
        'selected_exam': selected_exam,
        'subjects': subjects,
        'years': years,
        'topics': topics,
        'preselected_subject': preselected_subject,
        'classroom_tab': 'cbt' if not exam_slug else exam_slug,
    })


@login_required
@require_POST
def start_cbt_session(request):
    exam_slug = request.POST.get('exam_type', 'jamb').strip()
    exam_type = ExamType.objects.filter(slug=exam_slug, is_active=True).first()
    if not exam_type:
        exam_type = ExamType.objects.filter(is_active=True).first()
    if not exam_type:
        messages.error(request, 'No exam types are configured yet.')
        return redirect('classroom_hub')

    mode = request.POST.get('mode', 'exam')
    if mode not in ('exam', 'practice'):
        mode = 'exam'

    subject_ids = request.POST.getlist('subjects')
    # Ensure English is included if forced by JAMB form
    compulsory_id = request.POST.get('compulsory_subject_id')
    if compulsory_id and compulsory_id not in subject_ids:
        subject_ids.insert(0, compulsory_id)

    selected_subjects = list(Subject.objects.filter(id__in=subject_ids, is_active=True))
    if not selected_subjects:
        messages.warning(request, 'Please select at least one subject to start your CBT session.')
        return redirect(request.META.get('HTTP_REFERER') or 'cbt_exam_setup')

    # Keep compulsory English first, then preserve order
    selected_subjects.sort(key=lambda s: (0 if s.is_compulsory_for_jamb else 1, s.order, s.name))

    try:
        questions_per_subject = int(request.POST.get('questions_per_subject', 20))
    except ValueError:
        questions_per_subject = 20
    questions_per_subject = max(1, min(questions_per_subject, 100))

    try:
        duration_minutes = int(request.POST.get('duration_minutes', exam_type.default_duration_minutes))
    except ValueError:
        duration_minutes = exam_type.default_duration_minutes
    if mode == 'practice':
        duration_minutes = 0
    else:
        duration_minutes = max(5, min(duration_minutes, 240))

    year_filter = parse_year(request.POST.get('year', ''))
    topic_id = request.POST.get('topic', '').strip()
    allow_cross_exam_fallback = request.POST.get('include_related_exams', 'on') == 'on'
    strict_exam_filter = request.POST.get('exam_scope', 'specific') != 'all'
    candidate_name = (request.POST.get('candidate_name') or '').strip()[:120]

    picked_questions = []
    subjects_with_questions = []

    for subj in selected_subjects:
        qs = Question.objects.filter(subject=subj, is_active=True)
        if strict_exam_filter:
            primary_qs = qs.filter(exam_type=exam_type)
        else:
            primary_qs = qs

        if year_filter:
            primary_qs = primary_qs.filter(year=year_filter)
        if topic_id.isdigit():
            primary_qs = primary_qs.filter(topic_id=int(topic_id))

        pool = list(primary_qs)

        # If not enough questions in exact exam/year filter and fallback is allowed, top up from same subject
        if len(pool) < questions_per_subject and allow_cross_exam_fallback:
            existing_ids = {q.id for q in pool}
            extra_qs = Question.objects.filter(subject=subj, is_active=True).exclude(id__in=existing_ids)
            if topic_id.isdigit():
                extra_qs = extra_qs.filter(topic_id=int(topic_id))
            extra_pool = list(extra_qs)
            random.shuffle(extra_pool)
            pool.extend(extra_pool[: max(0, questions_per_subject - len(pool))])

        if not pool:
            continue

        random.shuffle(pool)
        chosen = pool[:questions_per_subject]
        picked_questions.extend((subj, q) for q in chosen)
        subjects_with_questions.append(subj)

    if not picked_questions:
        messages.warning(
            request,
            'No questions matched your selected filters yet. Try choosing "All Years" or enabling related exams.',
        )
        return redirect(request.META.get('HTTP_REFERER') or 'cbt_exam_setup')

    sk = _ensure_session_key(request)
    attempt = ExamAttempt.objects.create(
        user=request.user,
        candidate_name=candidate_name or (request.user.get_full_name() or request.user.username),
        session_key=sk,
        exam_type=exam_type,
        mode=mode,
        duration_minutes=duration_minutes,
        total_questions=len(picked_questions),
        unanswered_count=len(picked_questions),
    )
    attempt.subjects.set(subjects_with_questions)

    answer_objs = [
        AttemptAnswer(
            attempt=attempt,
            question=q,
            subject=subj,
            order=idx,
        )
        for idx, (subj, q) in enumerate(picked_questions, start=1)
    ]
    AttemptAnswer.objects.bulk_create(answer_objs)

    owned = request.session.get('owned_attempts', [])
    owned.append(str(attempt.session_uuid))
    request.session['owned_attempts'] = owned[-30:]

    return redirect('cbt_session', session_uuid=attempt.session_uuid)


@login_required
def cbt_session(request, session_uuid):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam_type'),
        session_uuid=session_uuid,
    )
    if not _can_access_attempt(request, attempt):
        messages.error(request, 'You do not have access to that CBT session.')
        return redirect('classroom_hub')

    if attempt.is_completed:
        return redirect('cbt_result', session_uuid=attempt.session_uuid)

    answers = list(
        attempt.answers.select_related('question', 'question__topic', 'question__exam_type', 'subject').order_by('order')
    )

    subjects_ordered = OrderedDict()
    questions_payload = []

    for idx, ans in enumerate(answers):
        q = ans.question
        subj = ans.subject
        if subj.id not in subjects_ordered:
            subjects_ordered[subj.id] = {
                'id': subj.id,
                'name': subj.name,
                'code': subj.code,
                'slug': subj.slug,
                'first_index': idx,
                'count': 0,
            }
        subjects_ordered[subj.id]['count'] += 1

        item = {
            'index': idx,
            'order': ans.order,
            'answer_id': ans.id,
            'question_id': q.id,
            'subject_id': subj.id,
            'subject_name': subj.name,
            'subject_code': subj.code,
            'exam_label': q.exam_type.short_code,
            'year': q.year,
            'topic': q.topic.name if q.topic else '',
            'section': q.section,
            'passage': q.passage,
            'question_text': q.question_text,
            'question_image': q.question_image.url if q.question_image else '',
            'options': q.get_options_detailed(),
            'selected_option': ans.selected_option,
            'is_flagged': ans.is_flagged,
            'source_reference': q.source_reference,
        }
        if attempt.mode == 'practice':
            item['correct_option'] = q.correct_option
            item['explanation'] = q.explanation
            item['explanation_image'] = q.explanation_image.url if q.explanation_image else ''
        questions_payload.append(item)

    # Calculate remaining seconds for timed exams
    remaining_seconds = 0
    if attempt.mode == 'exam' and attempt.duration_minutes > 0:
        elapsed = int((timezone.now() - attempt.started_at).total_seconds())
        remaining_seconds = max(0, attempt.duration_minutes * 60 - elapsed)

    return render(request, 'classroom/cbt_session.html', {
        'attempt': attempt,
        'subjects_list': list(subjects_ordered.values()),
        'questions_json': json.dumps(questions_payload),
        'subjects_json': json.dumps(list(subjects_ordered.values())),
        'remaining_seconds': remaining_seconds,
        'classroom_tab': 'cbt',
    })


@require_POST
def save_cbt_answer(request, session_uuid):
    if not request.user.is_authenticated:
        return JsonResponse({'ok': False, 'error': 'Please sign in to save your CBT progress.'}, status=401)
    attempt = get_object_or_404(ExamAttempt, session_uuid=session_uuid)
    if not _can_access_attempt(request, attempt):
        return JsonResponse({'ok': False, 'error': 'Unauthorized'}, status=403)
    if attempt.is_completed:
        return JsonResponse({'ok': False, 'error': 'Session already submitted'}, status=400)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        payload = request.POST

    answer_id = payload.get('answer_id')
    ans = get_object_or_404(AttemptAnswer.objects.select_related('question'), id=answer_id, attempt=attempt)

    if 'selected_option' in payload:
        opt = str(payload.get('selected_option') or '').strip().upper()[:1]
        if opt in ('', 'A', 'B', 'C', 'D', 'E'):
            ans.selected_option = opt
            ans.is_correct = bool(opt and opt == ans.question.correct_option)

    if 'is_flagged' in payload:
        ans.is_flagged = bool(payload.get('is_flagged'))

    ans.save()

    if 'time_spent_seconds' in payload:
        try:
            attempt.time_spent_seconds = max(attempt.time_spent_seconds, int(payload.get('time_spent_seconds', 0)))
            attempt.save(update_fields=['time_spent_seconds'])
        except (ValueError, TypeError):
            pass

    resp = {
        'ok': True,
        'answer_id': ans.id,
        'selected_option': ans.selected_option,
        'is_flagged': ans.is_flagged,
    }
    if attempt.mode == 'practice' and payload.get('reveal'):
        resp['correct_option'] = ans.question.correct_option
        resp['is_correct'] = ans.is_correct
        resp['explanation'] = ans.question.explanation
        resp['explanation_image'] = ans.question.explanation_image.url if ans.question.explanation_image else ''
    return JsonResponse(resp)


@login_required
@require_POST
def submit_cbt_session(request, session_uuid):
    attempt = get_object_or_404(ExamAttempt.objects.select_related('exam_type'), session_uuid=session_uuid)
    if not _can_access_attempt(request, attempt):
        messages.error(request, 'Unauthorized session access.')
        return redirect('classroom_hub')

    if not attempt.is_completed:
        # Optional final answers payload sent on submit
        raw_answers = request.POST.get('answers_json')
        if raw_answers:
            try:
                final_map = json.loads(raw_answers)
                for ans in attempt.answers.select_related('question'):
                    key = str(ans.id)
                    if key in final_map:
                        opt = str(final_map[key] or '').strip().upper()[:1]
                        if opt in ('', 'A', 'B', 'C', 'D', 'E'):
                            ans.selected_option = opt
                            ans.is_correct = bool(opt and opt == ans.question.correct_option)
                            ans.save(update_fields=['selected_option', 'is_correct'])
            except Exception:
                pass

        answers = list(attempt.answers.select_related('question'))
        total = len(answers)
        answered = sum(1 for a in answers if a.selected_option)
        correct = sum(1 for a in answers if a.selected_option and a.selected_option == a.question.correct_option)
        # Ensure is_correct is accurate on every row
        for a in answers:
            expected_correct = bool(a.selected_option and a.selected_option == a.question.correct_option)
            if a.is_correct != expected_correct:
                a.is_correct = expected_correct
                a.save(update_fields=['is_correct'])

        wrong = answered - correct
        unanswered = total - answered
        pct = round((correct / total) * 100.0, 2) if total else 0.0
        scaled = int(round((correct / total) * attempt.exam_type.max_score)) if total else 0

        try:
            reported_secs = int(request.POST.get('time_spent_seconds', 0))
        except (ValueError, TypeError):
            reported_secs = 0
        elapsed_wall = int((timezone.now() - attempt.started_at).total_seconds())
        time_spent = max(reported_secs, attempt.time_spent_seconds, min(elapsed_wall, 14400))

        attempt.total_questions = total
        attempt.answered_count = answered
        attempt.correct_count = correct
        attempt.wrong_count = wrong
        attempt.unanswered_count = unanswered
        attempt.score_percentage = pct
        attempt.scaled_score = scaled
        attempt.time_spent_seconds = time_spent
        attempt.is_completed = True
        attempt.completed_at = timezone.now()
        attempt.save()

    return redirect('cbt_result', session_uuid=attempt.session_uuid)


@login_required
def cbt_result(request, session_uuid):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam_type', 'user'),
        session_uuid=session_uuid,
    )
    if not _can_access_attempt(request, attempt):
        messages.error(request, 'You do not have access to that CBT result slip.')
        return redirect('classroom_analytics')
    if not attempt.is_completed:
        return redirect('cbt_session', session_uuid=attempt.session_uuid)

    answers = list(
        attempt.answers.select_related('question', 'question__topic', 'question__exam_type', 'subject').order_by('order')
    )

    subject_breakdown = OrderedDict()
    for ans in answers:
        sid = ans.subject_id
        if sid not in subject_breakdown:
            subject_breakdown[sid] = {
                'subject': ans.subject,
                'total': 0,
                'correct': 0,
                'wrong': 0,
                'unanswered': 0,
                'percentage': 0.0,
                'scaled_100': 0,
            }
        entry = subject_breakdown[sid]
        entry['total'] += 1
        if not ans.selected_option:
            entry['unanswered'] += 1
        elif ans.is_correct:
            entry['correct'] += 1
        else:
            entry['wrong'] += 1

    for entry in subject_breakdown.values():
        if entry['total']:
            entry['percentage'] = round((entry['correct'] / entry['total']) * 100.0, 1)
            entry['scaled_100'] = int(round((entry['correct'] / entry['total']) * 100))

    # Performance remark
    pct = attempt.score_percentage
    if pct >= 80:
        remark = ('Outstanding Performance!', 'You are well above top university cut-off marks. Keep sharpening your speed!', 'success')
    elif pct >= 65:
        remark = ('Strong Result!', 'Great foundation. Review your missed questions below to push into the 80%+ tier.', 'primary')
    elif pct >= 50:
        remark = ('Fair Attempt', 'You passed the midpoint, but focused revision on weaker topics will boost your score significantly.', 'warning')
    else:
        remark = ('Needs More Practice', 'Switch to Study / Practice Mode to review explanations step-by-step and retake missed questions.', 'danger')

    mins, secs = divmod(attempt.time_spent_seconds or 0, 60)
    time_formatted = f'{mins}m {secs:02d}s'
    avg_secs_per_q = round((attempt.time_spent_seconds or 0) / attempt.total_questions, 1) if attempt.total_questions else 0
    missed_count = attempt.wrong_count + attempt.unanswered_count

    return render(request, 'classroom/cbt_result.html', {
        'attempt': attempt,
        'answers': answers,
        'subject_breakdown': list(subject_breakdown.values()),
        'remark_title': remark[0],
        'remark_text': remark[1],
        'remark_class': remark[2],
        'time_formatted': time_formatted,
        'avg_secs_per_q': avg_secs_per_q,
        'missed_count': missed_count,
        'classroom_tab': 'analytics',
    })


@login_required
@require_POST
def retake_missed_questions(request, session_uuid):
    prev_attempt = get_object_or_404(ExamAttempt.objects.select_related('exam_type'), session_uuid=session_uuid)
    if not _can_access_attempt(request, prev_attempt):
        messages.error(request, 'You do not have access to that CBT session.')
        return redirect('classroom_analytics')
    missed_answers = list(
        prev_attempt.answers.filter(is_correct=False).select_related('question', 'subject').order_by('order')
    )
    if not missed_answers:
        messages.info(request, 'You got every single question right! Start a fresh CBT session for new challenges.')
        return redirect('cbt_exam_setup')

    sk = _ensure_session_key(request)
    new_attempt = ExamAttempt.objects.create(
        user=request.user,
        candidate_name=prev_attempt.candidate_name or (request.user.get_full_name() or request.user.username),
        session_key=sk,
        exam_type=prev_attempt.exam_type,
        mode='practice',
        duration_minutes=0,
        total_questions=len(missed_answers),
        unanswered_count=len(missed_answers),
    )
    new_attempt.subjects.set({a.subject for a in missed_answers})
    AttemptAnswer.objects.bulk_create([
        AttemptAnswer(attempt=new_attempt, question=a.question, subject=a.subject, order=idx)
        for idx, a in enumerate(missed_answers, start=1)
    ])

    owned = request.session.get('owned_attempts', [])
    owned.append(str(new_attempt.session_uuid))
    request.session['owned_attempts'] = owned[-30:]

    messages.success(request, f'Loaded {len(missed_answers)} missed questions in Study Mode for focused revision.')
    return redirect('cbt_session', session_uuid=new_attempt.session_uuid)


def question_bank(request):
    qs = Question.objects.filter(is_active=True).select_related('exam_type', 'subject', 'topic').prefetch_related('discussions')

    exam_slug = request.GET.get('exam', '').strip()
    subject_slug = request.GET.get('subject', '').strip()
    year_str = request.GET.get('year', '').strip()
    topic_id = request.GET.get('topic', '').strip()
    query = request.GET.get('q', '').strip()
    bookmarked_only = request.GET.get('bookmarked') == '1'

    if exam_slug:
        qs = qs.filter(exam_type__slug=exam_slug)
    if subject_slug:
        qs = qs.filter(subject__slug=subject_slug)
    if year_str.isdigit():
        qs = qs.filter(year=int(year_str))
    if topic_id.isdigit():
        qs = qs.filter(topic_id=int(topic_id))
    if query:
        qs = qs.filter(
            Q(question_text__icontains=query)
            | Q(explanation__icontains=query)
            | Q(topic__name__icontains=query)
            | Q(section__icontains=query)
        )
    if bookmarked_only and request.user.is_authenticated:
        qs = qs.filter(bookmarks__user=request.user)

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    bookmarked_ids = set()
    if request.user.is_authenticated:
        bookmarked_ids = set(
            QuestionBookmark.objects.filter(user=request.user, question_id__in=[q.id for q in page_obj]).values_list('question_id', flat=True)
        )

    exam_types = ExamType.objects.filter(is_active=True)
    subjects = _subject_counts_queryset()
    years = Question.objects.filter(is_active=True, year__isnull=False).values_list('year', flat=True).distinct().order_by('-year')
    topics = Topic.objects.select_related('subject').order_by('subject__name', 'name')
    if subject_slug:
        topics = topics.filter(subject__slug=subject_slug)

    return render(request, 'classroom/question_bank.html', {
        'page_obj': page_obj,
        'exam_types': exam_types,
        'subjects': subjects,
        'years': years,
        'topics': topics,
        'bookmarked_ids': bookmarked_ids,
        'filters': {
            'exam': exam_slug,
            'subject': subject_slug,
            'year': year_str,
            'topic': topic_id,
            'q': query,
            'bookmarked': bookmarked_only,
        },
        'total_matched': paginator.count,
        'classroom_tab': 'questions',
    })


@login_required
@require_POST
def add_question_discussion(request, pk):
    question = get_object_or_404(Question, pk=pk, is_active=True)
    body = (request.POST.get('body') or '').strip()
    guest_name = (request.POST.get('guest_name') or '').strip()[:80]
    if not body:
        messages.warning(request, 'Please write a comment before posting.')
    else:
        QuestionDiscussion.objects.create(
            question=question,
            author=request.user if request.user.is_authenticated else None,
            guest_name=guest_name if not request.user.is_authenticated else '',
            body=body,
        )
        messages.success(request, 'Your discussion note has been posted.')
    return redirect((request.META.get('HTTP_REFERER') or '/classroom/questions/') + f'#question-{question.id}')


@require_POST
def toggle_question_bookmark(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({'ok': False, 'error': 'Please login to bookmark questions.'}, status=401)
    question = get_object_or_404(Question, pk=pk, is_active=True)
    bm, created = QuestionBookmark.objects.get_or_create(user=request.user, question=question)
    if not created:
        bm.delete()
        return JsonResponse({'ok': True, 'bookmarked': False})
    return JsonResponse({'ok': True, 'bookmarked': True})


@login_required
def classroom_analytics(request):
    my_attempts = (
        ExamAttempt.objects.filter(user=request.user, is_completed=True)
        .select_related('exam_type')
        .prefetch_related('subjects')
        .order_by('-completed_at', '-started_at')[:25]
    )
    bookmarks = (
        QuestionBookmark.objects.filter(user=request.user)
        .select_related('question', 'question__subject', 'question__exam_type')
        .order_by('-created_at')[:20]
    )

    my_attempt_ids = [a.id for a in my_attempts]
    subject_stats = []
    if my_attempt_ids:
        raw_stats = (
            AttemptAnswer.objects.filter(attempt_id__in=my_attempt_ids)
            .values('subject__name', 'subject__code', 'subject__slug')
            .annotate(
                total=Count('id'),
                correct=Count('id', filter=Q(is_correct=True)),
            )
            .order_by('-total')
        )
        for row in raw_stats:
            pct = round((row['correct'] / row['total']) * 100.0, 1) if row['total'] else 0.0
            subject_stats.append({
                'name': row['subject__name'],
                'code': row['subject__code'],
                'slug': row['subject__slug'],
                'total': row['total'],
                'correct': row['correct'],
                'percentage': pct,
            })

    avg_score = my_attempts.aggregate(avg=Avg('score_percentage'))['avg'] or 0.0

    leaderboard = (
        ExamAttempt.objects.filter(is_completed=True, total_questions__gte=4)
        .select_related('exam_type', 'user')
        .prefetch_related('subjects')
        .order_by('-score_percentage', '-total_questions', 'time_spent_seconds')[:15]
    )

    return render(request, 'classroom/analytics.html', {
        'my_attempts': my_attempts,
        'subject_stats': subject_stats,
        'avg_score': round(avg_score, 1),
        'bookmarks': bookmarks,
        'leaderboard': leaderboard,
        'classroom_tab': 'analytics',
    })


@staff_member_required(login_url='admin:login')
def question_upload_portal(request):
    exam_types = ExamType.objects.filter(is_active=True).order_by('order', 'name')
    subjects = Subject.objects.filter(is_active=True).order_by('order', 'name')
    recent_batches = QuestionImportBatch.objects.select_related('exam_type', 'subject', 'uploaded_by')[:12]
    total_questions = Question.objects.filter(is_active=True).count()
    has_env_aloc_key = bool(config('ALOC_API_KEY', default=''))
    is_editor = True

    if request.method == 'POST':
        action = request.POST.get('action', '')

        # 1. CSV or JSON Template Upload (also supports .zip bundles with images/ and multi-image uploads)
        if action in ('upload_csv', 'upload_json'):
            uploaded_file = request.FILES.get('data_file')
            extra_diagram_files = request.FILES.getlist('diagram_images')
            default_exam = _get_model_by_id(ExamType, request.POST.get('default_exam'))
            default_subject = _get_model_by_id(Subject, request.POST.get('default_subject'))
            default_year = parse_year(request.POST.get('default_year'))

            if not uploaded_file:
                messages.error(request, 'Please select a file to upload.')
                return redirect('question_upload_portal')

            try:
                image_map = {}
                is_zip = uploaded_file.name.lower().endswith('.zip')
                if is_zip:
                    expected_fmt = 'csv' if action == 'upload_csv' else 'json'
                    records, src_type, image_map = parse_zip_bundle(uploaded_file, expected_format=expected_fmt)
                elif action == 'upload_csv':
                    records = parse_csv_file(uploaded_file)
                    src_type = 'csv'
                else:
                    records = parse_json_file(uploaded_file)
                    src_type = 'json'

                if extra_diagram_files:
                    image_map.update(build_image_map_from_uploads(extra_diagram_files))

                _, summary = commit_questions(
                    records,
                    source_type=src_type,
                    source_name=uploaded_file.name,
                    default_exam=default_exam,
                    default_subject=default_subject,
                    default_year=default_year,
                    uploaded_by=request.user,
                    image_files=image_map,
                )
                msg = f"Imported {summary['imported']} question(s) from {uploaded_file.name}."
                if summary.get('attached_images'):
                    msg += f" Attached {summary['attached_images']} diagram image(s)."
                if summary['skipped_duplicates']:
                    msg += f" Skipped {summary['skipped_duplicates']} duplicate(s)."
                if summary['error_count']:
                    msg += f" {summary['error_count']} row(s) had validation issues."
                messages.success(request, msg)
                for err in summary['errors'][:5]:
                    messages.warning(request, err)
                for warn in summary.get('warnings', [])[:5]:
                    messages.warning(request, warn)
            except Exception as e:
                messages.error(request, f'Upload failed: {e}')
            return redirect('question_upload_portal')

        # 2. Single Question Quick Entry
        elif action == 'single_question':
            exam = _get_model_by_id(ExamType, request.POST.get('exam_type'))
            subject = _get_model_by_id(Subject, request.POST.get('subject'))
            q_text = (request.POST.get('question_text') or '').strip()
            opt_a = (request.POST.get('option_a') or '').strip()
            opt_b = (request.POST.get('option_b') or '').strip()
            opt_c = (request.POST.get('option_c') or '').strip()
            opt_d = (request.POST.get('option_d') or '').strip()
            opt_e = (request.POST.get('option_e') or '').strip()
            opt_a_img = request.FILES.get('option_a_image')
            opt_b_img = request.FILES.get('option_b_image')
            opt_c_img = request.FILES.get('option_c_image')
            opt_d_img = request.FILES.get('option_d_image')
            opt_e_img = request.FILES.get('option_e_image')
            correct = (request.POST.get('correct_option') or 'A').strip().upper()[:1]
            year_val = parse_year(request.POST.get('year'))
            topic_name = (request.POST.get('topic_name') or '').strip()
            section = (request.POST.get('section') or '').strip()
            passage = (request.POST.get('passage') or '').strip()
            explanation = (request.POST.get('explanation') or '').strip()
            explanation_img = request.FILES.get('explanation_image')
            source_ref = (request.POST.get('source_reference') or 'Manual Admin Entry').strip()
            difficulty = request.POST.get('difficulty') or 'medium'
            q_image = request.FILES.get('question_image')

            options_ready = all((
                opt_a or opt_a_img,
                opt_b or opt_b_img,
                opt_c or opt_c_img,
                opt_d or opt_d_img,
            ))
            if not (exam and subject and q_text and options_ready):
                messages.error(request, 'Exam type, subject, question text, and options A–D (text or diagram image) are required.')
                return redirect('question_upload_portal')

            topic_obj = None
            if topic_name:
                topic_obj, _ = Topic.objects.get_or_create(
                    subject=subject,
                    name=topic_name[:160],
                )

            q = Question(
                exam_type=exam,
                subject=subject,
                topic=topic_obj,
                year=year_val,
                section=section,
                passage=passage,
                question_text=q_text,
                question_image=q_image,
                option_a=opt_a,
                option_a_image=opt_a_img,
                option_b=opt_b,
                option_b_image=opt_b_img,
                option_c=opt_c,
                option_c_image=opt_c_img,
                option_d=opt_d,
                option_d_image=opt_d_img,
                option_e=opt_e,
                option_e_image=opt_e_img,
                correct_option=correct,
                explanation=explanation,
                explanation_image=explanation_img,
                difficulty=difficulty,
                source_reference=source_ref,
                created_by=request.user,
            )
            try:
                q.full_clean()
                q.save()
                messages.success(request, f'Question added to {exam.short_code} {subject.name}!')
            except Exception as e:
                messages.error(request, f'Could not save question: {e}')
            return redirect('question_upload_portal')

        # 3. External API Import (ALOC Station / Public JSON URL)
        elif action == 'import_api':
            provider = request.POST.get('provider', 'aloc')
            api_key = (request.POST.get('api_key') or '').strip() or config('ALOC_API_KEY', default='')
            custom_url = (request.POST.get('custom_url') or '').strip()
            exam = _get_model_by_id(ExamType, request.POST.get('api_exam_type'))
            subject = _get_model_by_id(Subject, request.POST.get('api_subject'))
            year_val = parse_year(request.POST.get('api_year'))
            try:
                limit = int(request.POST.get('api_limit', 25))
            except ValueError:
                limit = 25

            try:
                items, source_label = fetch_from_external_api(
                    provider=provider,
                    api_key=api_key,
                    custom_url=custom_url,
                    exam_type=exam.slug if exam else 'jamb',
                    subject=subject.slug if subject else 'mathematics',
                    year=year_val or '',
                    limit=limit,
                )
                if not items:
                    messages.warning(request, 'API connected, but returned 0 questions for those filters.')
                else:
                    _, summary = commit_questions(
                        items,
                        source_type='api',
                        source_name=source_label,
                        default_exam=exam,
                        default_subject=subject,
                        default_year=year_val,
                        uploaded_by=request.user,
                    )
                    messages.success(
                        request,
                        f"API sync complete! Imported {summary['imported']} new question(s), skipped {summary['skipped_duplicates']} duplicate(s).",
                    )
            except Exception as e:
                messages.error(request, f'External API import failed: {e}')
            return redirect('question_upload_portal')

    return render(request, 'classroom/upload_portal.html', {
        'exam_types': exam_types,
        'subjects': subjects,
        'recent_batches': recent_batches,
        'total_questions': total_questions,
        'has_env_aloc_key': has_env_aloc_key,
        'is_editor': is_editor,
        'classroom_tab': 'upload',
    })


@staff_member_required(login_url='admin:login')
def download_csv_template(request):
    content = generate_csv_template_string()
    response = HttpResponse(content, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="legitedu_cbt_questions_template.csv"'
    return response


@staff_member_required(login_url='admin:login')
def download_json_template(request):
    content = generate_json_template_string()
    response = HttpResponse(content, content_type='application/json; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="legitedu_cbt_questions_template.json"'
    return response


@staff_member_required(login_url='admin:login')
def download_zip_template(request):
    content = generate_zip_template_bytes()
    response = HttpResponse(content, content_type='application/zip')
    response['Content-Disposition'] = 'attachment; filename="legitedu_cbt_questions_with_diagrams_template.zip"'
    return response


@require_POST
def parse_pdf_upload(request):
    """
    Accepts either raw extracted text (from browser PDF.js) or an uploaded .pdf/.txt file,
    parses questions + options + answer keys, and returns editable JSON preview rows.
    """
    if not (request.user.is_authenticated and request.user.is_active and request.user.is_staff):
        return JsonResponse({'ok': False, 'error': 'Staff/Admin login required to parse and import documents.'}, status=403)

    raw_text = (request.POST.get('raw_text') or '').strip()
    source_name = (request.POST.get('source_name') or 'Uploaded Document').strip()

    if not raw_text and request.FILES.get('pdf_file'):
        uploaded = request.FILES['pdf_file']
        source_name = uploaded.name
        file_bytes = uploaded.read()
        if uploaded.name.lower().endswith('.txt'):
            raw_text = file_bytes.decode('utf-8-sig', errors='replace')
        else:
            raw_text = extract_text_from_pdf_bytes(file_bytes)

    if not raw_text:
        return JsonResponse({
            'ok': False,
            'error': 'No readable text could be extracted from that PDF. If it is a scanned image PDF, run OCR or paste the text directly in the text box below.',
        }, status=400)

    questions = parse_past_question_text(raw_text)
    return JsonResponse({
        'ok': True,
        'source_name': source_name,
        'extracted_chars': len(raw_text),
        'parsed_count': len(questions),
        'questions': questions,
    })


@require_POST
def commit_parsed_questions(request):
    """Bulk commit reviewed & edited questions from the PDF/Text Preview Table."""
    if not (request.user.is_authenticated and request.user.is_active and request.user.is_staff):
        return JsonResponse({'ok': False, 'error': 'Staff/Admin login required.'}, status=403)

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'ok': False, 'error': 'Invalid JSON payload.'}, status=400)

    records = payload.get('questions') or []
    if not records:
        return JsonResponse({'ok': False, 'error': 'No questions to import.'}, status=400)

    default_exam = _get_model_by_id(ExamType, payload.get('exam_type_id'))
    default_subject = _get_model_by_id(Subject, payload.get('subject_id'))
    default_year = parse_year(payload.get('year'))
    source_name = (payload.get('source_name') or 'PDF Practice Import').strip()
    source_type = payload.get('source_type') or 'pdf'

    _, summary = commit_questions(
        records,
        source_type=source_type,
        source_name=source_name,
        default_exam=default_exam,
        default_subject=default_subject,
        default_year=default_year,
        uploaded_by=request.user,
    )
    return JsonResponse({'ok': True, **summary})
