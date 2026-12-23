"""
Core calculation, IBASS-style eligibility auditing, course advising,
and grading system reference engine for LegitEdu Admissions Hub.
"""

CREDIT_GRADES = {'A1', 'B2', 'B3', 'C4', 'C5', 'C6'}
ALL_OLEVEL_GRADES = ['A1', 'B2', 'B3', 'C4', 'C5', 'C6', 'D7', 'E8', 'F9']

WAEC_GRADING_SCALE = [
    {'grade': 'A1', 'range': '75% – 100%', 'remark': 'Excellent', 'credit': True, 'status': 'Distinction Credit'},
    {'grade': 'B2', 'range': '70% – 74%', 'remark': 'Very Good', 'credit': True, 'status': 'Credit Pass'},
    {'grade': 'B3', 'range': '65% – 69%', 'remark': 'Good', 'credit': True, 'status': 'Credit Pass'},
    {'grade': 'C4', 'range': '60% – 64%', 'remark': 'Credit', 'credit': True, 'status': 'Credit Pass'},
    {'grade': 'C5', 'range': '55% – 59%', 'remark': 'Credit', 'credit': True, 'status': 'Credit Pass'},
    {'grade': 'C6', 'range': '50% – 54%', 'remark': 'Credit', 'credit': True, 'status': 'Minimum Credit'},
    {'grade': 'D7', 'range': '45% – 49%', 'remark': 'Pass', 'credit': False, 'status': 'Non-Credit Pass'},
    {'grade': 'E8', 'range': '40% – 44%', 'remark': 'Pass', 'credit': False, 'status': 'Non-Credit Pass'},
    {'grade': 'F9', 'range': '0% – 39%', 'remark': 'Fail', 'credit': False, 'status': 'Fail'},
]

UNIVERSITY_5_SCALE = [
    {'grade': 'A', 'score_range': '70 – 100%', 'points': 5.0, 'remark': 'Excellent'},
    {'grade': 'B', 'score_range': '60 – 69%', 'points': 4.0, 'remark': 'Very Good'},
    {'grade': 'C', 'score_range': '50 – 59%', 'points': 3.0, 'remark': 'Good'},
    {'grade': 'D', 'score_range': '45 – 49%', 'points': 2.0, 'remark': 'Fair'},
    {'grade': 'E', 'score_range': '40 – 44%', 'points': 1.0, 'remark': 'Pass'},
    {'grade': 'F', 'score_range': '0 – 39%', 'points': 0.0, 'remark': 'Fail'},
]

DEGREE_CLASSIFICATIONS_5 = [
    {'label': 'First Class Honours', 'min_cgpa': 4.50, 'max_cgpa': 5.00, 'short': '1st Class', 'tier': 'emerald'},
    {'label': 'Second Class Honours (Upper Division)', 'min_cgpa': 3.50, 'max_cgpa': 4.49, 'short': '2:1 (Upper)', 'tier': 'navy'},
    {'label': 'Second Class Honours (Lower Division)', 'min_cgpa': 2.40, 'max_cgpa': 3.49, 'short': '2:2 (Lower)', 'tier': 'slate'},
    {'label': 'Third Class Honours', 'min_cgpa': 1.50, 'max_cgpa': 2.39, 'short': '3rd Class', 'tier': 'amber'},
    {'label': 'Pass Degree', 'min_cgpa': 1.00, 'max_cgpa': 1.49, 'short': 'Pass', 'tier': 'muted'},
    {'label': 'Academic Probation / Fail', 'min_cgpa': 0.00, 'max_cgpa': 0.99, 'short': 'Fail', 'tier': 'crimson'},
]

POLYTECHNIC_4_SCALE = [
    {'grade': 'A', 'score_range': '75 – 100%', 'points': 4.00, 'remark': 'Distinction'},
    {'grade': 'AB', 'score_range': '70 – 74%', 'points': 3.50, 'remark': 'Very Good'},
    {'grade': 'B', 'score_range': '65 – 69%', 'points': 3.25, 'remark': 'Good'},
    {'grade': 'BC', 'score_range': '60 – 64%', 'points': 3.00, 'remark': 'Above Average'},
    {'grade': 'C', 'score_range': '55 – 59%', 'points': 2.75, 'remark': 'Credit'},
    {'grade': 'CD', 'score_range': '50 – 54%', 'points': 2.50, 'remark': 'Credit'},
    {'grade': 'D', 'score_range': '45 – 49%', 'points': 2.25, 'remark': 'Pass'},
    {'grade': 'E', 'score_range': '40 – 44%', 'points': 2.00, 'remark': 'Lowest Pass'},
    {'grade': 'F', 'score_range': '0 – 39%', 'points': 0.00, 'remark': 'Fail'},
]

POLYTECHNIC_CLASSIFICATIONS_4 = [
    {'label': 'Distinction', 'min_cgpa': 3.50, 'max_cgpa': 4.00},
    {'label': 'Upper Credit', 'min_cgpa': 3.00, 'max_cgpa': 3.49},
    {'label': 'Lower Credit', 'min_cgpa': 2.50, 'max_cgpa': 2.99},
    {'label': 'Pass', 'min_cgpa': 2.00, 'max_cgpa': 2.49},
    {'label': 'Fail / Withdrawn', 'min_cgpa': 0.00, 'max_cgpa': 1.99},
]

STANDARD_SUBJECTS = [
    'English Language',
    'Mathematics',
    'Physics',
    'Chemistry',
    'Biology',
    'Further Mathematics',
    'Agricultural Science',
    'Economics',
    'Government',
    'Literature in English',
    'CRS / IRS',
    'Geography',
    'Commerce',
    'Financial Accounting',
    'Civic Education',
    'Computer Studies',
    'Data Processing',
    'Technical Drawing',
    'Fine Art / Visual Arts',
    'History',
    'French',
    'Yoruba / Igbo / Hausa',
]

UTME_SUBJECTS = [
    'English Language',
    'Mathematics',
    'Physics',
    'Chemistry',
    'Biology',
    'Economics',
    'Government',
    'Literature in English',
    'CRS / IRS',
    'Geography',
    'Commerce',
    'Financial Accounting',
    'Agricultural Science',
    'History',
    'Fine Art / Visual Arts',
    'French',
]

INTEREST_CLUSTERS = [
    {'slug': 'healthcare', 'label': 'Medicine & Healthcare', 'icon': 'fa-solid fa-stethoscope'},
    {'slug': 'technology', 'label': 'Computing & Technology', 'icon': 'fa-solid fa-microchip'},
    {'slug': 'engineering', 'label': 'Engineering & Infrastructure', 'icon': 'fa-solid fa-compass-drafting'},
    {'slug': 'law', 'label': 'Law & Public Policy', 'icon': 'fa-solid fa-scale-balanced'},
    {'slug': 'business', 'label': 'Finance, Economics & Business', 'icon': 'fa-solid fa-chart-line'},
    {'slug': 'media', 'label': 'Media, Arts & Communication', 'icon': 'fa-solid fa-pen-nib'},
    {'slug': 'science', 'label': 'Laboratory & Life Sciences', 'icon': 'fa-solid fa-flask'},
    {'slug': 'environment', 'label': 'Architecture, Real Estate & Agric', 'icon': 'fa-solid fa-city'},
]


def _normalize_subject(name):
    raw = (name or '').strip().lower()
    aliases = {
        'use of english': 'english language',
        'english': 'english language',
        'maths': 'mathematics',
        'general mathematics': 'mathematics',
        'further maths': 'further mathematics',
        'principles of accounts': 'financial accounting',
        'accounting': 'financial accounting',
        'accounts': 'financial accounting',
        'lit in english': 'literature in english',
        'literature': 'literature in english',
        'crs': 'crs / irs',
        'irs': 'crs / irs',
        'crk': 'crs / irs',
        'irk': 'crs / irs',
        'christian religious studies': 'crs / irs',
        'islamic religious studies': 'crs / irs',
        'agric': 'agricultural science',
        'agriculture': 'agricultural science',
        'govt': 'government',
        'econs': 'economics',
        'chem': 'chemistry',
        'phy': 'physics',
        'bio': 'biology',
        'geo': 'geography',
        'comm': 'commerce',
        'ict': 'computer studies',
        'computer science': 'computer studies',
    }
    return aliases.get(raw, raw)


def calculate_aggregate(
    institution,
    jamb_score,
    putme_score=None,
    olevel_grades=None,
    sittings=1,
    offering=None,
):
    """
    Calculate an institution-specific Post-UTME / Screening Aggregate Score
    with a transparent step-by-step mathematical breakdown.
    """
    try:
        jamb = max(0.0, min(400.0, float(jamb_score)))
    except (TypeError, ValueError):
        jamb = 0.0

    try:
        sittings_int = 2 if int(sittings) >= 2 else 1
    except (TypeError, ValueError):
        sittings_int = 1

    # 1. JAMB Component
    jamb_max = float(institution.jamb_weight or 0.0)
    jamb_divisor = round(400.0 / jamb_max, 4) if jamb_max > 0 else 8.0
    jamb_points = round((jamb / 400.0) * jamb_max, 2) if jamb_max > 0 else 0.0

    # 2. Post-UTME Component
    putme_max_weight = float(institution.putme_weight or 0.0)
    putme_max_raw = float(institution.putme_max_raw or 100.0)
    putme_raw = 0.0
    putme_points = 0.0
    if institution.requires_putme and putme_max_raw > 0:
        try:
            putme_raw = max(0.0, min(putme_max_raw, float(putme_score or 0.0)))
        except (TypeError, ValueError):
            putme_raw = 0.0
        putme_points = round((putme_raw / putme_max_raw) * putme_max_weight, 2)

    # 3. O'Level Component
    olevel_max_weight = float(institution.olevel_weight or 0.0)
    scale = institution.olevel_scale or {}
    counted = int(institution.olevel_subjects_counted or 5)
    olevel_breakdown = []
    olevel_raw_sum = 0.0
    non_credit_count = 0

    if institution.scores_olevel:
        grades_input = list(olevel_grades or [])
        # Accept either list of strings ["A1", "B2", ...] or list of dicts [{"subject": ..., "grade": "A1"}]
        for idx in range(counted):
            item = grades_input[idx] if idx < len(grades_input) else {}
            if isinstance(item, dict):
                subj_label = item.get('subject') or f'Subject {idx + 1}'
                grade_val = str(item.get('grade') or 'C6').strip().upper()
            else:
                subj_label = f'Subject {idx + 1}'
                grade_val = str(item or 'C6').strip().upper()

            pts = float(scale.get(grade_val, 0.0))
            is_credit = grade_val in CREDIT_GRADES
            if not is_credit:
                non_credit_count += 1
            olevel_raw_sum += pts
            olevel_breakdown.append({
                'subject': subj_label,
                'grade': grade_val,
                'points': round(pts, 2),
                'is_credit': is_credit,
            })

        # Scale raw O'Level points to institutional olevel_weight if max raw differs
        max_possible_raw = float(scale.get('A1', 0.0)) * counted
        if max_possible_raw > 0 and abs(max_possible_raw - olevel_max_weight) > 0.01:
            olevel_points = round((olevel_raw_sum / max_possible_raw) * olevel_max_weight, 2)
        else:
            olevel_points = round(olevel_raw_sum, 2)
    else:
        olevel_points = 0.0

    # 4. Sitting adjustment
    sitting_adjustment = 0.0
    sitting_note = ''
    if sittings_int == 1 and institution.one_sitting_bonus:
        sitting_adjustment = round(float(institution.one_sitting_bonus), 2)
        sitting_note = f'+{sitting_adjustment} pts single-sitting bonus'
    elif sittings_int == 2 and institution.two_sitting_penalty:
        sitting_adjustment = -round(float(institution.two_sitting_penalty), 2)
        sitting_note = f'{sitting_adjustment} pts two-sitting adjustment'

    total_aggregate = round(
        max(0.0, min(100.0, jamb_points + putme_points + olevel_points + sitting_adjustment)),
        2,
    )

    # 5. Eligibility & Cut-Off Benchmark Evaluation
    min_jamb = offering.effective_min_jamb if offering else institution.jamb_cutoff_general
    max_sittings = (
        offering.effective_max_sittings
        if offering
        else (2 if institution.accepts_two_sittings else 1)
    )
    merit_cutoff = offering.merit_cutoff if offering else None
    catchment_cutoff = offering.catchment_cutoff if offering else None

    warnings = []
    jamb_ok = jamb >= min_jamb
    if not jamb_ok:
        warnings.append(
            f'Your UTME score ({int(jamb)}) is below the minimum {min_jamb} cut-off required for '
            f'{offering.course.name if offering else institution.short_name}.'
        )

    sittings_ok = sittings_int <= max_sittings
    if not sittings_ok:
        warnings.append(
            f'{institution.short_name} strictly requires a single O-Level sitting (1 sitting) for '
            f'{offering.course.name if offering else "admission"}.'
        )

    if institution.scores_olevel and non_credit_count > 0:
        warnings.append(
            f'{non_credit_count} entered O-Level subject(s) are below Credit (C6). At least 5 relevant credits are required.'
        )

    # Determine Standing Verdict
    margin_from_merit = round(total_aggregate - merit_cutoff, 2) if merit_cutoff is not None else None
    margin_from_catchment = (
        round(total_aggregate - catchment_cutoff, 2) if catchment_cutoff is not None else None
    )

    if not jamb_ok or not sittings_ok or non_credit_count > 0:
        verdict_code = 'ineligible'
        verdict_label = 'Prerequisite Requirement Not Met'
        verdict_tone = 'crimson'
        verdict_detail = (
            'Even with your computed aggregate, one or more baseline eligibility conditions '
            '(minimum UTME score, sitting rule, or 5 O-Level credits) are currently unmet.'
        )
    elif merit_cutoff is not None:
        if total_aggregate >= merit_cutoff:
            verdict_code = 'strong_merit'
            verdict_label = 'Strong Merit Standing'
            verdict_tone = 'emerald'
            verdict_detail = (
                f'Your aggregate of {total_aggregate:.2f}% exceeds the recent {institution.short_name} '
                f'merit benchmark ({merit_cutoff:.2f}%) by +{margin_from_merit:.2f} points.'
            )
        elif catchment_cutoff is not None and total_aggregate >= catchment_cutoff:
            verdict_code = 'catchment_zone'
            verdict_label = 'Competitive / Catchment Range'
            verdict_tone = 'amber'
            verdict_detail = (
                f'You are {abs(margin_from_merit):.2f} points shy of the merit cut-off ({merit_cutoff:.2f}%), '
                f'but within the catchment / ELDS range ({catchment_cutoff:.2f}%+).'
            )
        elif (merit_cutoff - total_aggregate) <= 4.0:
            verdict_code = 'borderline'
            verdict_label = 'Borderline / Close to Cut-Off'
            verdict_tone = 'amber'
            verdict_detail = (
                f'You are within {abs(margin_from_merit):.2f} points of the recent merit cut-off '
                f'({merit_cutoff:.2f}%). Consider supplementary or related courses as backup.'
            )
        else:
            verdict_code = 'below_cutoff'
            verdict_label = 'Below Recent Merit Cut-Off'
            verdict_tone = 'crimson'
            verdict_detail = (
                f'Your aggregate ({total_aggregate:.2f}%) is {abs(margin_from_merit):.2f} points below '
                f'the recent {merit_cutoff:.2f}% merit benchmark. Review alternative programmes in our Course Advisor.'
            )
    else:
        verdict_code = 'computed'
        verdict_label = 'Aggregate Computed'
        verdict_tone = 'navy'
        verdict_detail = (
            f'Select a specific course at {institution.short_name} to benchmark your {total_aggregate:.2f}% '
            'aggregate against recent departmental merit and catchment cut-offs.'
        )

    steps = []
    if jamb_max > 0:
        steps.append({
            'label': f'JAMB UTME ({int(jamb_max)}%)',
            'formula': f'{int(jamb)} ÷ {jamb_divisor:g}' if abs(400.0 / jamb_max - round(400.0 / jamb_max)) < 0.01 else f'({int(jamb)} ÷ 400) × {jamb_max:g}',
            'score': jamb_points,
            'max': jamb_max,
        })
    if institution.requires_putme:
        steps.append({
            'label': f'Post-UTME Exam ({int(putme_max_weight)}%)',
            'formula': f'{putme_raw:g} / {putme_max_raw:g}' if abs(putme_max_raw - putme_max_weight) < 0.01 else f'({putme_raw:g} ÷ {putme_max_raw:g}) × {putme_max_weight:g}',
            'score': putme_points,
            'max': putme_max_weight,
        })
    if institution.scores_olevel:
        steps.append({
            'label': f"O'Level Best {counted} ({int(olevel_max_weight)}%)",
            'formula': f'Raw sum {olevel_raw_sum:g} scaled to {olevel_max_weight:g}%' if abs(olevel_raw_sum - olevel_points) > 0.01 else f'Sum of {counted} relevant subjects',
            'score': olevel_points,
            'max': olevel_max_weight,
        })
    if sitting_adjustment != 0:
        steps.append({
            'label': 'Sitting Policy Adjustment',
            'formula': sitting_note,
            'score': sitting_adjustment,
            'max': 0,
        })

    return {
        'institution': institution.to_calculator_dict(),
        'course_name': offering.course.name if offering else None,
        'total_aggregate': total_aggregate,
        'components': {
            'jamb_raw': jamb,
            'jamb_points': jamb_points,
            'jamb_max': jamb_max,
            'putme_raw': putme_raw,
            'putme_points': putme_points,
            'putme_max': putme_max_weight,
            'olevel_points': olevel_points,
            'olevel_max': olevel_max_weight,
            'sitting_adjustment': sitting_adjustment,
        },
        'steps': steps,
        'olevel_breakdown': olevel_breakdown,
        'benchmarks': {
            'min_jamb': min_jamb,
            'max_sittings': max_sittings,
            'merit_cutoff': merit_cutoff,
            'catchment_cutoff': catchment_cutoff,
            'margin_from_merit': margin_from_merit,
            'margin_from_catchment': margin_from_catchment,
        },
        'verdict': {
            'code': verdict_code,
            'label': verdict_label,
            'tone': verdict_tone,
            'detail': verdict_detail,
        },
        'warnings': warnings,
    }


def check_course_eligibility(
    course,
    utme_subjects=None,
    olevel_results=None,
    sittings=1,
    jamb_score=None,
    institution=None,
    offering=None,
    entry_mode='utme',
):
    """
    IBASS-style multi-point eligibility checker validating:
    1. JAMB UTME Subject Combination (compulsory + required electives = 4)
    2. O'Level Credits (minimum 5 credits, compulsory subjects + electives)
    3. Sitting Count Policy (1 vs 2 sittings, honoring institution/course overrides)
    4. UTME Cut-Off Score (against institutional or course benchmark)
    """
    checks = []
    has_fail = False
    has_warn = False

    # Normalize student inputs
    student_utme_raw = [s for s in (utme_subjects or []) if str(s).strip()]
    student_utme_norm = {_normalize_subject(s) for s in student_utme_raw}
    # Always treat English Language as present if user entered Use of English
    if 'english language' in student_utme_norm:
        student_utme_norm.add('english language')

    # O-Level results: list of {"subject": "...", "grade": "B3"}
    student_olevel_credits = set()
    student_olevel_non_credits = []
    total_credit_count = 0
    for item in (olevel_results or []):
        subj = (item.get('subject') or '').strip()
        grade = (item.get('grade') or '').strip().upper()
        if not subj or not grade:
            continue
        if grade in CREDIT_GRADES:
            student_olevel_credits.add(_normalize_subject(subj))
            total_credit_count += 1
        else:
            student_olevel_non_credits.append(f'{subj} ({grade})')

    try:
        sittings_int = 2 if int(sittings) >= 2 else 1
    except (TypeError, ValueError):
        sittings_int = 1

    # ── CHECK 1: UTME Subject Combination (if UTME mode) ──
    if entry_mode == 'utme':
        comp_utme = list(course.utme_compulsory_subjects or ['English Language'])
        elec_utme = list(course.utme_elective_subjects or [])
        comp_norm = {_normalize_subject(s): s for s in comp_utme}
        elec_norm = {_normalize_subject(s): s for s in elec_utme}

        missing_comp_utme = [label for norm, label in comp_norm.items() if norm not in student_utme_norm]
        needed_electives = max(0, 4 - len(comp_utme))
        matched_electives = [label for norm, label in elec_norm.items() if norm in student_utme_norm and norm not in comp_norm]

        if len(student_utme_norm) < 4:
            has_fail = True
            checks.append({
                'title': 'UTME Subject Combination',
                'status': 'fail',
                'summary': f'Only {len(student_utme_norm)} of 4 required UTME subjects selected.',
                'details': [f'Required combination: {course.utme_combination_note}'],
            })
        elif missing_comp_utme or (needed_electives > 0 and len(matched_electives) < needed_electives and elec_utme):
            has_fail = True
            details = []
            if missing_comp_utme:
                details.append('Missing compulsory subject(s): ' + ', '.join(missing_comp_utme))
            if needed_electives > 0 and len(matched_electives) < needed_electives and elec_utme:
                details.append(
                    f'Need {needed_electives} elective(s) from: {", ".join(elec_utme)} '
                    f'(matched {len(matched_electives)}).'
                )
            checks.append({
                'title': 'UTME Subject Combination',
                'status': 'fail',
                'summary': 'Your UTME subject combination does not satisfy JAMB IBASS requirements for this course.',
                'details': details,
            })
        else:
            checks.append({
                'title': 'UTME Subject Combination',
                'status': 'pass',
                'summary': 'All 4 UTME subjects align with official requirements.',
                'details': [course.utme_combination_note],
            })

    # ── CHECK 2: O'Level Credit Requirements ──
    comp_ol = list(course.olevel_compulsory_subjects or ['English Language', 'Mathematics'])
    elec_ol = list(course.olevel_elective_subjects or [])
    comp_ol_norm = {_normalize_subject(s): s for s in comp_ol}
    missing_comp_ol = [label for norm, label in comp_ol_norm.items() if norm not in student_olevel_credits]
    min_credits = int(course.olevel_min_credits or 5)

    if total_credit_count < min_credits or missing_comp_ol:
        has_fail = True
        ol_details = []
        if total_credit_count < min_credits:
            ol_details.append(
                f'You entered {total_credit_count} credit pass(es) (A1–C6); at least {min_credits} relevant credits are mandatory.'
            )
        if missing_comp_ol:
            ol_details.append('Missing compulsory O-Level credit(s): ' + ', '.join(missing_comp_ol))
        if student_olevel_non_credits:
            ol_details.append('Non-credit grades excluded: ' + ', '.join(student_olevel_non_credits))
        checks.append({
            'title': "O'Level Requirements (WAEC / NECO / NABTEB)",
            'status': 'fail',
            'summary': 'O-Level credit requirements are incomplete.',
            'details': ol_details,
        })
    else:
        ol_details = [f'{total_credit_count} credit passes verified including all compulsory subjects.']
        if student_olevel_non_credits:
            ol_details.append('Note: Non-credit subjects (' + ', '.join(student_olevel_non_credits) + ') were excluded.')
        checks.append({
            'title': "O'Level Requirements (WAEC / NECO / NABTEB)",
            'status': 'pass',
            'summary': 'All compulsory O-Level credit requirements are satisfied.',
            'details': ol_details,
        })

    # ── CHECK 3: Sitting Policy ──
    max_sittings = (
        offering.effective_max_sittings
        if offering
        else (1 if (institution and not institution.accepts_two_sittings) else course.olevel_max_sittings)
    )
    if sittings_int > max_sittings:
        has_fail = True
        checks.append({
            'title': "O'Level Sitting Policy",
            'status': 'fail',
            'summary': f'Requires a maximum of {max_sittings} sitting (you indicated {sittings_int} sittings).',
            'details': [
                institution.two_sitting_policy
                if institution and institution.two_sitting_policy
                else 'This programme strictly demands all required credits in a single sitting.'
            ],
        })
    else:
        checks.append({
            'title': "O'Level Sitting Policy",
            'status': 'pass',
            'summary': f'{sittings_int} sitting(s) accepted (maximum allowed: {max_sittings}).',
            'details': [institution.two_sitting_policy] if institution and institution.two_sitting_policy else [],
        })

    # ── CHECK 4: JAMB Cut-Off Score ──
    if entry_mode == 'utme' and jamb_score not in (None, ''):
        try:
            jamb_val = int(float(jamb_score))
        except (TypeError, ValueError):
            jamb_val = 0
        min_jamb = (
            offering.effective_min_jamb
            if offering
            else (institution.jamb_cutoff_general if institution else course.typical_jamb_cutoff)
        )
        competitive_jamb = max(min_jamb, course.typical_jamb_cutoff)

        if jamb_val < min_jamb:
            has_fail = True
            checks.append({
                'title': 'UTME Minimum Cut-Off Score',
                'status': 'fail',
                'summary': f'UTME score of {jamb_val} is below the minimum {min_jamb} eligibility mark.',
                'details': [
                    f'Minimum institutional/course UTME mark is {min_jamb}. Typical competitive score for {course.name} is {competitive_jamb}+.'
                ],
            })
        elif jamb_val < competitive_jamb:
            has_warn = True
            checks.append({
                'title': 'UTME Minimum Cut-Off Score',
                'status': 'warn',
                'summary': f'Meets minimum mark ({min_jamb}), but below typical competitive threshold ({competitive_jamb}+).',
                'details': [
                    'You are eligible to apply for screening, but you will need strong Post-UTME and/or O-Level grades to clear the departmental merit cut-off.'
                ],
            })
        else:
            checks.append({
                'title': 'UTME Minimum Cut-Off Score',
                'status': 'pass',
                'summary': f'UTME score ({jamb_val}) strongly clears both the minimum ({min_jamb}) and competitive ({competitive_jamb}) benchmarks.',
                'details': [],
            })

    # Institutional Special Considerations (IBASS Remarks)
    special_notes = []
    if offering:
        if offering.special_utme_note:
            special_notes.append(f'UTME Remark ({institution.short_name}): {offering.special_utme_note}')
        if offering.special_olevel_note:
            special_notes.append(f"O'Level Remark ({institution.short_name}): {offering.special_olevel_note}")
        if entry_mode == 'de' and offering.special_de_note:
            special_notes.append(f'Direct Entry Remark ({institution.short_name}): {offering.special_de_note}')
    elif entry_mode == 'de' and course.direct_entry_requirements:
        special_notes.append(f'Direct Entry Standard: {course.direct_entry_requirements}')

    if has_fail:
        overall_status = 'ineligible'
        overall_label = 'Not Currently Eligible'
        overall_tone = 'crimson'
        overall_summary = (
            'One or more mandatory JAMB IBASS or institutional requirements are unmet. '
            'Review the flagged items below before completing your application.'
        )
    elif has_warn:
        overall_status = 'conditional'
        overall_label = 'Eligible — Competitive Risk'
        overall_tone = 'amber'
        overall_summary = (
            'You satisfy all mandatory subject and sitting requirements, though your UTME score '
            'falls below the typical competitive benchmark for this programme.'
        )
    else:
        overall_status = 'eligible'
        overall_label = 'Fully Eligible to Apply'
        overall_tone = 'emerald'
        overall_summary = (
            'Congratulations — your subject combination, O-Level credits, sitting count, and score '
            'satisfy all requirements for this programme.'
        )

    return {
        'overall': {
            'status': overall_status,
            'label': overall_label,
            'tone': overall_tone,
            'summary': overall_summary,
        },
        'checks': checks,
        'special_notes': special_notes,
        'course': {
            'id': course.id,
            'name': course.name,
            'slug': course.slug,
            'degree': course.degree_awarded,
            'duration': course.duration_years,
            'utme_note': course.utme_combination_note,
            'olevel_note': course.olevel_requirement_note,
            'de_note': course.direct_entry_requirements,
        },
        'institution': institution.to_calculator_dict() if institution else None,
        'offering': {
            'merit_cutoff': offering.merit_cutoff,
            'catchment_cutoff': offering.catchment_cutoff,
            'min_jamb': offering.effective_min_jamb,
            'max_sittings': offering.effective_max_sittings,
        } if offering else None,
    }


def advise_courses(
    courses_qs,
    jamb_score,
    utme_subjects,
    olevel_credit_subjects,
    sittings=1,
    interests=None,
    institution_type='all',
):
    """
    Evaluate all active courses against the student's academic profile and
    return ranked Qualified Matches and Close Matches with eligible institutions.
    """
    try:
        jamb = max(0, min(400, int(float(jamb_score or 0))))
    except (TypeError, ValueError):
        jamb = 0

    try:
        sittings_int = 2 if int(sittings) >= 2 else 1
    except (TypeError, ValueError):
        sittings_int = 1

    utme_norm = {_normalize_subject(s) for s in (utme_subjects or []) if str(s).strip()}
    utme_norm.add('english language')  # Always compulsory in UTME
    olevel_norm = {_normalize_subject(s) for s in (olevel_credit_subjects or []) if str(s).strip()}
    interest_set = {str(i).strip().lower() for i in (interests or []) if str(i).strip()}

    qualified = []
    close_matches = []

    for course in courses_qs:
        comp_utme = {_normalize_subject(s): s for s in (course.utme_compulsory_subjects or [])}
        elec_utme = {_normalize_subject(s): s for s in (course.utme_elective_subjects or [])}
        comp_ol = {_normalize_subject(s): s for s in (course.olevel_compulsory_subjects or [])}

        missing_utme_comp = [lbl for norm, lbl in comp_utme.items() if norm not in utme_norm]
        needed_elec = max(0, 4 - len(comp_utme))
        matched_elec = [lbl for norm, lbl in elec_utme.items() if norm in utme_norm and norm not in comp_utme]
        utme_elec_gap = max(0, needed_elec - len(matched_elec)) if elec_utme else 0

        missing_ol_comp = [lbl for norm, lbl in comp_ol.items() if norm not in olevel_norm]
        has_min_credits = len(olevel_norm) >= int(course.olevel_min_credits or 5)

        utme_ok = (len(missing_utme_comp) == 0) and (utme_elec_gap == 0)
        olevel_ok = (len(missing_ol_comp) == 0) and has_min_credits

        # Find matching institutions offering this course
        eligible_institutions = []
        for off in course.institution_offerings.all():
            inst = off.institution
            if not off.is_offered or not inst.is_active:
                continue
            if institution_type and institution_type != 'all' and inst.institution_type != institution_type:
                continue
            if sittings_int > off.effective_max_sittings:
                continue
            if jamb >= off.effective_min_jamb:
                eligible_institutions.append({
                    'short_name': inst.short_name,
                    'name': inst.name,
                    'slug': inst.slug,
                    'type': inst.get_institution_type_display(),
                    'state': inst.state,
                    'min_jamb': off.effective_min_jamb,
                    'merit_cutoff': off.merit_cutoff,
                    'catchment_cutoff': off.catchment_cutoff,
                })

        # Compute compatibility score (0 - 100)
        score = 0
        # 1. UTME Subject Match (35 pts)
        if utme_ok:
            score += 35
        else:
            total_needed = max(1, len(comp_utme) + needed_elec)
            matched_total = (len(comp_utme) - len(missing_utme_comp)) + min(needed_elec, len(matched_elec))
            score += int(35 * max(0, matched_total) / total_needed)

        # 2. O-Level Match (30 pts)
        if olevel_ok:
            score += 30
        else:
            total_ol_comp = max(1, len(comp_ol))
            matched_ol = len(comp_ol) - len(missing_ol_comp)
            score += int(22 * max(0, matched_ol) / total_ol_comp)
            if has_min_credits:
                score += 8

        # 3. UTME Score Strength (20 pts)
        if jamb >= course.typical_jamb_cutoff:
            score += 20
        elif jamb >= course.typical_jamb_cutoff - 25:
            score += 13
        elif eligible_institutions:
            score += 8

        # 4. Interest Alignment (15 pts)
        course_tags = {t.lower() for t in (course.interest_tags or [])}
        interest_hit = bool(interest_set and (course_tags & interest_set))
        if not interest_set:
            score += 10
        elif interest_hit:
            score += 15
        else:
            score += 2

        score = min(100, score)

        gaps = []
        if missing_utme_comp:
            gaps.append('Missing UTME subject(s): ' + ', '.join(missing_utme_comp))
        if utme_elec_gap > 0 and elec_utme:
            gaps.append(f'Needs {utme_elec_gap} UTME elective from: ' + ', '.join(course.utme_elective_subjects[:4]))
        if missing_ol_comp:
            gaps.append("Missing O'Level credit(s): " + ', '.join(missing_ol_comp))
        if not has_min_credits:
            gaps.append(f"Needs at least {course.olevel_min_credits} O'Level credits (entered {len(olevel_norm)})")
        if sittings_int > course.olevel_max_sittings and not eligible_institutions:
            gaps.append('Typically requires a single sitting (1 sitting)')
        if jamb < course.typical_jamb_cutoff and not eligible_institutions:
            gaps.append(f'UTME score ({jamb}) is below typical cut-off ({course.typical_jamb_cutoff})')

        entry = {
            'id': course.id,
            'name': course.name,
            'slug': course.slug,
            'faculty': course.faculty.name,
            'degree': course.degree_awarded,
            'duration': course.duration_years,
            'competitiveness': course.get_competitiveness_display(),
            'competitiveness_code': course.competitiveness,
            'typical_jamb_cutoff': course.typical_jamb_cutoff,
            'utme_note': course.utme_combination_note,
            'olevel_note': course.olevel_requirement_note,
            'career_paths': course.career_list[:4],
            'match_score': score,
            'interest_hit': interest_hit,
            'eligible_institutions': eligible_institutions[:6],
            'eligible_institution_count': len(eligible_institutions),
            'gaps': gaps,
        }

        if utme_ok and olevel_ok and eligible_institutions:
            qualified.append(entry)
        elif score >= 52 and (len(missing_utme_comp) <= 1 and len(missing_ol_comp) <= 1):
            close_matches.append(entry)

    qualified.sort(key=lambda x: (-x['match_score'], -x['eligible_institution_count'], x['name']))
    close_matches.sort(key=lambda x: (-x['match_score'], x['name']))

    return {
        'qualified': qualified,
        'close_matches': close_matches[:10],
        'summary': {
            'qualified_count': len(qualified),
            'close_count': len(close_matches[:10]),
            'jamb_score': jamb,
            'sittings': sittings_int,
            'olevel_credits_count': len(olevel_norm),
        },
    }
