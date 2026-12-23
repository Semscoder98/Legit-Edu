import json
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST

from .engine import (
    ALL_OLEVEL_GRADES,
    DEGREE_CLASSIFICATIONS_5,
    INTEREST_CLUSTERS,
    POLYTECHNIC_4_SCALE,
    POLYTECHNIC_CLASSIFICATIONS_4,
    STANDARD_SUBJECTS,
    UNIVERSITY_5_SCALE,
    UTME_SUBJECTS,
    WAEC_GRADING_SCALE,
    advise_courses,
    calculate_aggregate,
    check_course_eligibility,
)
from .models import Course, Faculty, Institution, InstitutionCourse


def admissions_hub(request):
    institutions = Institution.objects.filter(is_active=True).annotate(
        course_count=Count('offerings', filter=Q(offerings__is_offered=True))
    )
    featured_institutions = institutions.filter(is_featured=True)[:8]
    faculties = Faculty.objects.annotate(
        course_count=Count('courses', filter=Q(courses__is_active=True))
    )
    popular_courses = (
        Course.objects.filter(is_active=True)
        .select_related('faculty')
        .annotate(inst_count=Count('institution_offerings', filter=Q(institution_offerings__is_offered=True)))
        .order_by('-inst_count', 'name')[:8]
    )

    context = {
        'admissions_tab': 'hub',
        'institutions': institutions,
        'featured_institutions': featured_institutions,
        'faculties': faculties,
        'popular_courses': popular_courses,
        'stats': {
            'institutions': institutions.count(),
            'courses': Course.objects.filter(is_active=True).count(),
            'offerings': InstitutionCourse.objects.filter(is_offered=True).count(),
            'faculties': faculties.count(),
        },
    }
    return render(request, 'admissions/hub.html', context)


def aggregate_calculator(request, institution_slug=None):
    institutions = list(Institution.objects.filter(is_active=True).order_by('order', 'name'))
    if not institutions:
        return render(request, 'admissions/calculator.html', {
            'admissions_tab': 'calculator',
            'institutions': [],
            'selected_institution': None,
            'offerings': [],
            'olevel_grades': ALL_OLEVEL_GRADES,
            'standard_subjects': STANDARD_SUBJECTS,
        })

    selected_inst = None
    if institution_slug:
        selected_inst = get_object_or_404(Institution, slug=institution_slug, is_active=True)
    else:
        inst_q = request.GET.get('institution', '').strip()
        if inst_q:
            selected_inst = Institution.objects.filter(slug=inst_q, is_active=True).first()

    selected_course_slug = request.GET.get('course', '').strip()
    offerings = []
    if selected_inst:
        offerings = list(
            InstitutionCourse.objects.filter(institution=selected_inst, is_offered=True)
            .select_related('course', 'course__faculty')
            .order_by('course__faculty__order', 'course__name')
        )

    selected_offering = None
    if selected_course_slug:
        for off in offerings:
            if off.course.slug == selected_course_slug:
                selected_offering = off
                break

    # Pre-serialize institutional directory for fast client switching
    inst_catalog = [inst.to_calculator_dict() for inst in institutions]
    offerings_json = [
        {
            'id': off.id,
            'course_id': off.course.id,
            'course_slug': off.course.slug,
            'course_name': off.course.name,
            'degree': off.course.degree_awarded,
            'faculty': off.course.faculty.name,
            'merit_cutoff': off.merit_cutoff,
            'catchment_cutoff': off.catchment_cutoff,
            'min_jamb': off.effective_min_jamb,
            'max_sittings': off.effective_max_sittings,
            'recommended_subjects': off.course.recommended_five_olevel_subjects(),
            'special_olevel_note': off.special_olevel_note,
            'special_utme_note': off.special_utme_note,
        }
        for off in offerings
    ]

    context = {
        'admissions_tab': 'calculator',
        'institutions': institutions,
        'selected_institution': selected_inst,
        'selected_offering': selected_offering,
        'offerings': offerings,
        'olevel_grades': ALL_OLEVEL_GRADES,
        'standard_subjects': STANDARD_SUBJECTS,
        'inst_catalog_json': json.dumps(inst_catalog),
        'selected_inst_json': json.dumps(selected_inst.to_calculator_dict()) if selected_inst else 'null',
        'offerings_json': json.dumps(offerings_json),
        'initial_course_slug': selected_course_slug,
    }
    return render(request, 'admissions/calculator.html', context)


def eligibility_checker(request):
    institutions = Institution.objects.filter(is_active=True).order_by('order', 'name')
    faculties = Faculty.objects.prefetch_related('courses').order_by('order', 'name')
    courses = Course.objects.filter(is_active=True).select_related('faculty').order_by('name')

    initial_course_slug = request.GET.get('course', '').strip()
    initial_inst_slug = request.GET.get('institution', '').strip()
    initial_mode = request.GET.get('mode', 'checker').strip()
    if initial_mode not in ('brochure', 'checker'):
        initial_mode = 'checker'

    selected_course = courses.filter(slug=initial_course_slug).first() if initial_course_slug else None
    selected_inst = institutions.filter(slug=initial_inst_slug).first() if initial_inst_slug else None

    context = {
        'admissions_tab': 'eligibility',
        'institutions': institutions,
        'faculties': faculties,
        'courses': courses,
        'selected_course': selected_course,
        'selected_inst': selected_inst,
        'initial_mode': initial_mode,
        'utme_subjects': UTME_SUBJECTS,
        'standard_subjects': STANDARD_SUBJECTS,
        'olevel_grades': ALL_OLEVEL_GRADES,
    }
    return render(request, 'admissions/eligibility.html', context)


def course_detail(request, course_slug):
    course = get_object_or_404(
        Course.objects.select_related('faculty'),
        slug=course_slug,
        is_active=True,
    )
    offerings = (
        InstitutionCourse.objects.filter(course=course, is_offered=True, institution__is_active=True)
        .select_related('institution')
        .order_by('institution__order', 'institution__name')
    )
    related_courses = (
        Course.objects.filter(faculty=course.faculty, is_active=True)
        .exclude(id=course.id)
        .order_by('name')[:6]
    )

    context = {
        'admissions_tab': 'eligibility',
        'course': course,
        'offerings': offerings,
        'related_courses': related_courses,
    }
    return render(request, 'admissions/course_detail.html', context)


def course_advisor(request):
    context = {
        'admissions_tab': 'advisor',
        'utme_subjects': UTME_SUBJECTS,
        'standard_subjects': STANDARD_SUBJECTS,
        'interest_clusters': INTEREST_CLUSTERS,
        'institution_types': Institution.INSTITUTION_TYPE_CHOICES,
    }
    return render(request, 'admissions/advisor.html', context)


def grading_systems(request):
    institutions = Institution.objects.filter(is_active=True).order_by('order', 'name')
    context = {
        'admissions_tab': 'grading',
        'institutions': institutions,
        'university_5_scale': UNIVERSITY_5_SCALE,
        'degree_classifications_5': DEGREE_CLASSIFICATIONS_5,
        'polytechnic_4_scale': POLYTECHNIC_4_SCALE,
        'polytechnic_classifications_4': POLYTECHNIC_CLASSIFICATIONS_4,
        'waec_scale': WAEC_GRADING_SCALE,
    }
    return render(request, 'admissions/grading.html', context)


# ─────────────────────────────────────────────────────────────
# JSON API ENDPOINTS
# ─────────────────────────────────────────────────────────────

@require_GET
def api_institution_offerings(request, slug):
    inst = get_object_or_404(Institution, slug=slug, is_active=True)
    offerings = (
        InstitutionCourse.objects.filter(institution=inst, is_offered=True, course__is_active=True)
        .select_related('course', 'course__faculty')
        .order_by('course__name')
    )
    data = [
        {
            'id': off.id,
            'course_id': off.course.id,
            'course_slug': off.course.slug,
            'course_name': off.course.name,
            'degree': off.course.degree_awarded,
            'faculty': off.course.faculty.name,
            'merit_cutoff': off.merit_cutoff,
            'catchment_cutoff': off.catchment_cutoff,
            'min_jamb': off.effective_min_jamb,
            'max_sittings': off.effective_max_sittings,
            'recommended_subjects': off.course.recommended_five_olevel_subjects(),
            'special_olevel_note': off.special_olevel_note,
            'special_utme_note': off.special_utme_note,
        }
        for off in offerings
    ]
    return JsonResponse({
        'institution': inst.to_calculator_dict(),
        'offerings': data,
    })


@require_POST
def api_calculate_aggregate(request):
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    inst_slug = (payload.get('institution_slug') or '').strip()
    inst = Institution.objects.filter(slug=inst_slug, is_active=True).first()
    if not inst:
        return JsonResponse({'error': 'Selected institution was not found.'}, status=404)

    course_slug = (payload.get('course_slug') or '').strip()
    offering = None
    if course_slug:
        offering = (
            InstitutionCourse.objects.filter(
                institution=inst, course__slug=course_slug, is_offered=True
            )
            .select_related('course')
            .first()
        )

    result = calculate_aggregate(
        institution=inst,
        jamb_score=payload.get('jamb_score', 0),
        putme_score=payload.get('putme_score', 0),
        olevel_grades=payload.get('olevel_grades', []),
        sittings=payload.get('sittings', 1),
        offering=offering,
    )
    return JsonResponse(result)


@require_GET
def api_course_requirements(request, slug):
    course = get_object_or_404(Course.objects.select_related('faculty'), slug=slug, is_active=True)
    inst_slug = request.GET.get('institution', '').strip()
    offering = None
    if inst_slug:
        offering = (
            InstitutionCourse.objects.filter(
                course=course, institution__slug=inst_slug, is_offered=True
            )
            .select_related('institution')
            .first()
        )

    offerings = (
        InstitutionCourse.objects.filter(course=course, is_offered=True, institution__is_active=True)
        .select_related('institution')
        .order_by('institution__order', 'institution__name')
    )

    return JsonResponse({
        'course': {
            'id': course.id,
            'name': course.name,
            'slug': course.slug,
            'faculty': course.faculty.name,
            'degree': course.degree_awarded,
            'duration_years': course.duration_years,
            'overview': course.overview,
            'career_paths': course.career_list,
            'utme_compulsory_subjects': course.utme_compulsory_subjects,
            'utme_elective_subjects': course.utme_elective_subjects,
            'utme_combination_note': course.utme_combination_note,
            'olevel_compulsory_subjects': course.olevel_compulsory_subjects,
            'olevel_elective_subjects': course.olevel_elective_subjects,
            'olevel_min_credits': course.olevel_min_credits,
            'olevel_max_sittings': course.olevel_max_sittings,
            'olevel_requirement_note': course.olevel_requirement_note,
            'direct_entry_requirements': course.direct_entry_requirements,
            'typical_jamb_cutoff': course.typical_jamb_cutoff,
            'competitiveness': course.get_competitiveness_display(),
            'competitiveness_code': course.competitiveness,
            'recommended_subjects': course.recommended_five_olevel_subjects(),
        },
        'selected_offering': {
            'institution_short': offering.institution.short_name,
            'institution_name': offering.institution.name,
            'institution_slug': offering.institution.slug,
            'merit_cutoff': offering.merit_cutoff,
            'catchment_cutoff': offering.catchment_cutoff,
            'min_jamb': offering.effective_min_jamb,
            'max_sittings': offering.effective_max_sittings,
            'special_utme_note': offering.special_utme_note,
            'special_olevel_note': offering.special_olevel_note,
            'special_de_note': offering.special_de_note,
            'two_sitting_policy': offering.institution.two_sitting_policy,
        } if offering else None,
        'offerings': [
            {
                'institution_short': off.institution.short_name,
                'institution_name': off.institution.name,
                'institution_slug': off.institution.slug,
                'institution_type': off.institution.get_institution_type_display(),
                'state': off.institution.state,
                'merit_cutoff': off.merit_cutoff,
                'catchment_cutoff': off.catchment_cutoff,
                'min_jamb': off.effective_min_jamb,
                'max_sittings': off.effective_max_sittings,
                'special_utme_note': off.special_utme_note,
                'special_olevel_note': off.special_olevel_note,
            }
            for off in offerings
        ],
    })


@require_POST
def api_check_eligibility(request):
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    course_slug = (payload.get('course_slug') or '').strip()
    course = Course.objects.filter(slug=course_slug, is_active=True).select_related('faculty').first()
    if not course:
        return JsonResponse({'error': 'Please select a valid programme.'}, status=404)

    inst_slug = (payload.get('institution_slug') or '').strip()
    inst = Institution.objects.filter(slug=inst_slug, is_active=True).first() if inst_slug else None
    offering = None
    if inst:
        offering = InstitutionCourse.objects.filter(
            institution=inst, course=course, is_offered=True
        ).first()

    result = check_course_eligibility(
        course=course,
        utme_subjects=payload.get('utme_subjects', []),
        olevel_results=payload.get('olevel_results', []),
        sittings=payload.get('sittings', 1),
        jamb_score=payload.get('jamb_score'),
        institution=inst,
        offering=offering,
        entry_mode=(payload.get('entry_mode') or 'utme').strip().lower(),
    )
    if inst and not offering:
        result['institution_not_offered_warning'] = (
            f'{inst.short_name} does not currently have {course.name} listed in our verified institutional brochure. '
            'Audit below uses the official JAMB national standard.'
        )
    return JsonResponse(result)


@require_POST
def api_advise_courses(request):
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    courses_qs = (
        Course.objects.filter(is_active=True)
        .select_related('faculty')
        .prefetch_related('institution_offerings__institution')
    )
    result = advise_courses(
        courses_qs=courses_qs,
        jamb_score=payload.get('jamb_score', 200),
        utme_subjects=payload.get('utme_subjects', []),
        olevel_credit_subjects=payload.get('olevel_subjects', []),
        sittings=payload.get('sittings', 1),
        interests=payload.get('interests', []),
        institution_type=(payload.get('institution_type') or 'all').strip(),
    )
    return JsonResponse(result)
