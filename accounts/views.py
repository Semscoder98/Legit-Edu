from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Avg, Count, Max, Q, Sum
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from rest_framework import generics, permissions
from rest_framework.response import Response

from classroom.models import AttemptAnswer, ExamAttempt, QuestionBookmark

from .forms import StudentLoginForm, StudentProfileUpdateForm, StudentRegistrationForm


def _get_safe_next_url(request, default_url_name='student_dashboard'):
    raw_next = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if raw_next and url_has_allowed_host_and_scheme(
        url=raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw_next
    return reverse(default_url_name)


def student_login(request):
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if request.user.is_authenticated:
        return redirect(_get_safe_next_url(request, 'student_dashboard'))

    if request.method == 'POST':
        form = StudentLoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not form.cleaned_data.get('remember_me'):
                request.session.set_expiry(0)
            display = user.get_full_name() or user.username
            messages.success(request, f'Welcome back, {display}. Your CBT progress is synced to your account.')
            return redirect(_get_safe_next_url(request, 'student_dashboard'))
    else:
        form = StudentLoginForm(request=request)

    from_cbt = bool(next_url and '/classroom/' in next_url)
    return render(request, 'registration/login.html', {
        'form': form,
        'next': next_url,
        'from_cbt': from_cbt,
    })


def register(request):
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if request.user.is_authenticated:
        return redirect(_get_safe_next_url(request, 'student_dashboard'))

    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            display = user.get_full_name() or user.username
            messages.success(
                request,
                f'Welcome to LegitEdu, {display}! Your student account is ready and all CBT practice scores will be saved.',
            )
            return redirect(_get_safe_next_url(request, 'classroom_hub'))
    else:
        form = StudentRegistrationForm()

    from_cbt = bool(next_url and '/classroom/' in next_url)
    return render(request, 'accounts/register.html', {
        'form': form,
        'next': next_url,
        'from_cbt': from_cbt,
    })


@require_POST
def student_logout(request):
    logout(request)
    messages.info(request, 'You have been signed out cleanly.')
    return redirect('home')


@login_required
def student_dashboard(request):
    user = request.user

    if request.method == 'POST':
        profile_form = StudentProfileUpdateForm(user, request.POST)
        if profile_form.is_valid():
            profile_form.save()
            messages.success(request, 'Your student profile has been updated.')
            return redirect('student_dashboard')
    else:
        profile_form = StudentProfileUpdateForm(user)

    completed_attempts = (
        ExamAttempt.objects.filter(user=user, is_completed=True)
        .select_related('exam_type')
        .prefetch_related('subjects')
        .order_by('-completed_at', '-started_at')
    )
    in_progress_attempts = (
        ExamAttempt.objects.filter(user=user, is_completed=False)
        .select_related('exam_type')
        .prefetch_related('subjects')
        .order_by('-started_at')[:3]
    )

    stats_agg = completed_attempts.aggregate(
        avg_score=Avg('score_percentage'),
        best_score=Max('score_percentage'),
        total_qs=Sum('total_questions'),
    )
    completed_count = completed_attempts.count()

    attempt_ids = list(completed_attempts.values_list('id', flat=True))
    subject_stats = []
    if attempt_ids:
        raw_stats = (
            AttemptAnswer.objects.filter(attempt_id__in=attempt_ids)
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

    bookmarks = (
        QuestionBookmark.objects.filter(user=user)
        .select_related('question', 'question__subject', 'question__exam_type')
        .order_by('-created_at')[:12]
    )

    return render(request, 'accounts/dashboard.html', {
        'profile_form': profile_form,
        'completed_attempts': completed_attempts[:15],
        'in_progress_attempts': in_progress_attempts,
        'completed_count': completed_count,
        'avg_score': round(stats_agg['avg_score'] or 0.0, 1),
        'best_score': round(stats_agg['best_score'] or 0.0, 1),
        'total_questions_practiced': stats_agg['total_qs'] or 0,
        'subject_stats': subject_stats,
        'bookmarks': bookmarks,
    })


class RegisterView(generics.CreateAPIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        email = request.data.get('email', '')
        if not username or not password:
            return Response({'error': 'Username and password required'}, status=400)
        if User.objects.filter(username=username).exists():
            return Response({'error': 'Username already taken'}, status=400)
        User.objects.create_user(username=username, password=password, email=email)
        return Response({'message': 'Account created successfully'}, status=201)
