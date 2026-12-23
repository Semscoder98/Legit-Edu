import base64
import csv
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify
from .models import (
    ALLOWED_IMAGE_EXTENSIONS,
    MAX_IMAGE_SIZE,
    ExamType,
    Subject,
    Topic,
    Question,
    QuestionImportBatch,
    compute_question_hash,
)


EXAM_ALIASES = {
    'jamb': 'jamb',
    'utme': 'jamb',
    'jamb utme': 'jamb',
    'jamb (utme)': 'jamb',
    'waec': 'waec',
    'wassce': 'waec',
    'waec (wassce)': 'waec',
    'neco': 'neco',
    'neco (ssce)': 'neco',
    'ssce': 'neco',
    'post-utme': 'post-utme',
    'post_utme': 'post-utme',
    'post utme': 'post-utme',
    'putme': 'post-utme',
    'pume': 'post-utme',
}

SUBJECT_ALIASES = {
    'english': 'english-language',
    'use of english': 'english-language',
    'english language': 'english-language',
    'eng': 'english-language',
    'math': 'mathematics',
    'maths': 'mathematics',
    'mathematics': 'mathematics',
    'mth': 'mathematics',
    'physics': 'physics',
    'phy': 'physics',
    'chemistry': 'chemistry',
    'chem': 'chemistry',
    'chm': 'chemistry',
    'biology': 'biology',
    'bio': 'biology',
    'economics': 'economics',
    'econ': 'economics',
    'econs': 'economics',
    'government': 'government',
    'govt': 'government',
    'gov': 'government',
    'literature': 'literature-in-english',
    'literature in english': 'literature-in-english',
    'literature-in-english': 'literature-in-english',
    'englishlit': 'literature-in-english',
    'lit': 'literature-in-english',
    'commerce': 'commerce',
    'accounting': 'financial-accounting',
    'financial accounting': 'financial-accounting',
    'accounts': 'financial-accounting',
    'crs': 'christian-religious-studies',
    'crk': 'christian-religious-studies',
    'christian religious studies': 'christian-religious-studies',
    'christian religious knowledge': 'christian-religious-studies',
    'irs': 'islamic-religious-studies',
    'irk': 'islamic-religious-studies',
    'islamic religious studies': 'islamic-religious-studies',
    'agric': 'agricultural-science',
    'agriculture': 'agricultural-science',
    'agricultural science': 'agricultural-science',
    'geography': 'geography',
    'geo': 'geography',
    'civic': 'civic-education',
    'civic education': 'civic-education',
    'civiledu': 'civic-education',
    'history': 'history',
    'current affairs': 'current-affairs',
    'currentaffairs': 'current-affairs',
}

CSV_TEMPLATE_HEADERS = [
    'exam_type',
    'subject',
    'year',
    'topic',
    'section',
    'passage',
    'question_text',
    'option_a',
    'option_b',
    'option_c',
    'option_d',
    'option_e',
    'correct_option',
    'explanation',
    'difficulty',
    'source_reference',
    'question_image',
    'option_a_image',
    'option_b_image',
    'option_c_image',
    'option_d_image',
    'option_e_image',
    'explanation_image',
]

MAX_ZIP_TOTAL_BYTES = 100 * 1024 * 1024  # 100MB uncompressed safeguard


def resolve_exam_type(value, fallback=None):
    if isinstance(value, ExamType):
        return value
    raw = (str(value or '')).strip().lower()
    if not raw:
        return fallback
    slug = EXAM_ALIASES.get(raw, slugify(raw))
    exam = ExamType.objects.filter(slug=slug).first()
    if exam:
        return exam
    exam = ExamType.objects.filter(name__iexact=raw).first() or ExamType.objects.filter(short_code__iexact=raw).first()
    return exam or fallback


def resolve_subject(value, fallback=None, auto_create=False):
    if isinstance(value, Subject):
        return value
    raw = (str(value or '')).strip()
    if not raw:
        return fallback
    key = raw.lower()
    slug = SUBJECT_ALIASES.get(key, slugify(key))
    subject = Subject.objects.filter(slug=slug).first() or Subject.objects.filter(name__iexact=raw).first()
    if subject:
        return subject
    if auto_create and raw:
        subject, _ = Subject.objects.get_or_create(
            slug=slug[:120],
            defaults={'name': raw.title()[:120], 'code': raw[:3].upper()},
        )
        return subject
    return fallback


def parse_year(value, fallback=None):
    if value in (None, ''):
        return fallback
    m = re.search(r'(19|20)\d{2}', str(value))
    if m:
        return int(m.group(0))
    return fallback


def normalize_option_letter(value):
    raw = re.sub(r'[^A-Ea-e]', '', str(value or '').strip()).upper()
    return raw[0] if raw else ''


def normalize_record(item, default_exam=None, default_subject=None, default_year=None, default_source=''):
    """Normalize a question dict from CSV, LegitEdu JSON, ALOC v1/v2, or SdashAPI."""
    if not isinstance(item, dict):
        return None

    # Support nested ALOC `option: {a, b, c, d, e}` format
    opt_dict = item.get('option') or item.get('options') or {}
    if isinstance(opt_dict, list):
        letters = ['a', 'b', 'c', 'd', 'e']
        opt_dict = {letters[i]: str(v) for i, v in enumerate(opt_dict[:5])}
    elif not isinstance(opt_dict, dict):
        opt_dict = {}

    def pick_opt(letter):
        for k in (f'option_{letter}', f'option{letter.upper()}', f'opt_{letter}', letter, letter.upper()):
            if item.get(k) not in (None, ''):
                return str(item.get(k)).strip()
        for k in (letter, letter.upper()):
            if opt_dict.get(k) not in (None, ''):
                return str(opt_dict.get(k)).strip()
        return ''

    q_text = (
        item.get('question_text')
        or item.get('question')
        or item.get('text')
        or item.get('prompt')
        or ''
    )
    q_text = str(q_text).strip()

    opt_a = pick_opt('a')
    opt_b = pick_opt('b')
    opt_c = pick_opt('c')
    opt_d = pick_opt('d')
    opt_e = pick_opt('e')

    correct = normalize_option_letter(
        item.get('correct_option')
        or item.get('correct_answer')
        or item.get('answer')
        or item.get('ans')
        or ''
    )

    metadata = item.get('metadata') if isinstance(item.get('metadata'), dict) else {}
    topic_name = str(item.get('topic') or metadata.get('topic') or '').strip()
    section = str(item.get('section') or item.get('instruction') or '').strip()
    passage = str(item.get('passage') or item.get('comprehension') or '').strip()
    explanation = str(
        item.get('explanation')
        or item.get('solution')
        or item.get('rationale')
        or ''
    ).strip()
    difficulty = str(item.get('difficulty') or 'medium').strip().lower()
    if difficulty not in ('easy', 'medium', 'hard'):
        difficulty = 'medium'

    exam_val = item.get('exam_type') or item.get('examType') or item.get('examtype') or default_exam
    subj_val = item.get('subject') or default_subject
    year_val = parse_year(item.get('year') or item.get('examyear'), fallback=default_year)
    source_ref = str(item.get('source_reference') or item.get('source') or default_source).strip()

    opt_img_dict = item.get('option_images') if isinstance(item.get('option_images'), dict) else {}

    def pick_opt_img(letter):
        for k in (f'option_{letter}_image', f'option{letter.upper()}_image', f'opt_{letter}_image'):
            if item.get(k) not in (None, ''):
                return str(item.get(k)).strip()
        for k in (letter, letter.upper()):
            if opt_img_dict.get(k) not in (None, ''):
                return str(opt_img_dict.get(k)).strip()
        return ''

    q_image_ref = str(item.get('question_image') or item.get('image') or item.get('diagram') or '').strip()
    exp_image_ref = str(item.get('explanation_image') or item.get('solution_image') or '').strip()

    return {
        'exam_type': exam_val,
        'subject': subj_val,
        'year': year_val,
        'topic': topic_name[:160],
        'section': section[:150],
        'passage': passage,
        'question_text': q_text,
        'question_image': q_image_ref,
        'option_a': opt_a,
        'option_a_image': pick_opt_img('a'),
        'option_b': opt_b,
        'option_b_image': pick_opt_img('b'),
        'option_c': opt_c,
        'option_c_image': pick_opt_img('c'),
        'option_d': opt_d,
        'option_d_image': pick_opt_img('d'),
        'option_e': opt_e,
        'option_e_image': pick_opt_img('e'),
        'correct_option': correct or 'A',
        'has_answer': bool(correct),
        'explanation': explanation,
        'explanation_image': exp_image_ref,
        'difficulty': difficulty,
        'source_reference': source_ref[:255],
    }


def extract_text_from_pdf_bytes(pdf_bytes):
    """Extract text from PDF bytes using pypdf/PyMuPDF if installed, else pure-Python zlib stream fallback."""
    # 1. Try pypdf if available
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = [page.extract_text() or '' for page in reader.pages]
        text = '\n'.join(pages).strip()
        if text:
            return text
    except Exception:
        pass

    # 2. Try PyMuPDF (fitz) if available
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf')
        pages = [page.get_text('text') or '' for page in doc]
        text = '\n'.join(pages).strip()
        if text:
            return text
    except Exception:
        pass

    # 3. Pure-Python FlateDecode PDF text extractor fallback
    chunks = []
    for match in re.finditer(rb'stream\r?\n(.*?)\r?\nendstream', pdf_bytes, re.DOTALL):
        raw_stream = match.group(1)
        data = raw_stream
        try:
            data = zlib.decompress(raw_stream)
        except Exception:
            pass
        if b'BT' in data and (b'Tj' in data or b'TJ' in data):
            text_block = data.decode('latin-1', errors='ignore')
            # Extract strings inside (...) followed by Tj or inside [...] TJ
            for seg in re.findall(r'\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj', text_block):
                chunks.append(_unescape_pdf_string(seg))
            for arr in re.findall(r'\[(.*?)\]\s*TJ', text_block, re.DOTALL):
                parts = [_unescape_pdf_string(s) for s in re.findall(r'\(([^()\\]*(?:\\.[^()\\]*)*)\)', arr)]
                if parts:
                    chunks.append(''.join(parts))
            chunks.append('\n')
    return '\n'.join(chunks).strip()


def _unescape_pdf_string(s):
    s = s.replace(r'\n', '\n').replace(r'\r', '\r').replace(r'\t', '\t')
    s = s.replace(r'\(', '(').replace(r'\)', ')').replace(r'\\', '\\')
    return s


def parse_past_question_text(raw_text):
    """
    Intelligent parser for Nigerian JAMB/WAEC/NECO/Post-UTME past question documents.
    Supports:
    - Numbered questions: `1.`, `Q1.`, `Question 1:`, `1)`
    - Options A-E on separate lines or inline: `A.`, `(A)`, `A)`, `(a)`
    - Inline answers: `Answer: B`, `Ans: B`, `Correct Answer: B`
    - Inline explanations: `Explanation: ...`, `Solution: ...`
    - End-of-document Answer Key section: `ANSWERS` / `ANSWER KEY` -> `1. B  2. C  3. A`
    """
    if not raw_text:
        return []

    text = raw_text.replace('\r\n', '\n').replace('\r', '\n')
    # Clean page headers/footers like "Page 1 of 20"
    text = re.sub(r'(?im)^\s*page\s+\d+(\s+of\s+\d+)?\s*$', '', text)

    # Check for an Answer Key section near the end of the document
    answer_key_map = {}
    key_header_match = re.search(
        r'(?im)^\s*(?:answer\s*key|answers|marking\s*scheme|correct\s*answers)\s*:?\s*$',
        text,
    )
    body_text = text
    if key_header_match:
        key_section = text[key_header_match.end():]
        body_text = text[:key_header_match.start()]
        for num_str, letter in re.findall(r'(?<!\d)(\d{1,4})\s*[\.\)\-:]\s*\(?([A-Ea-e])\)?(?![A-Za-z])', key_section):
            answer_key_map[int(num_str)] = letter.upper()

    # Split body into question blocks using question-number boundaries at line starts
    q_pattern = re.compile(
        r'(?m)^[ \t]*(?:(?:Q|Question)\s*)?(\d{1,4})\s*[\.\):][ \t]+',
        re.IGNORECASE,
    )
    matches = list(q_pattern.finditer(body_text))
    if not matches:
        return []

    parsed = []
    for idx, m in enumerate(matches):
        q_num = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body_text)
        block = body_text[start:end].strip()
        if not block:
            continue

        # Extract optional explanation first
        explanation = ''
        exp_match = re.search(
            r'(?is)(?:^|\n)\s*(?:explanation|solution|hint|reason)\s*[:\-]\s*(.+)$',
            block,
        )
        if exp_match:
            explanation = re.sub(r'\s+', ' ', exp_match.group(1)).strip()
            block = block[:exp_match.start()].strip()

        # Extract optional inline answer
        inline_ans = ''
        ans_match = re.search(
            r'(?im)(?:^|\n)\s*(?:correct\s*)?(?:answer|ans|key)\s*[:\-]?\s*\(?([A-Ea-e])\)?(?:\b.*)?$',
            block,
        )
        if ans_match:
            inline_ans = ans_match.group(1).upper()
            block = block[:ans_match.start()].strip()

        # Find options A, B, C, D (and optional E)
        # Support both line-start options and inline options separated by whitespace
        opt_regex = re.compile(
            r'(?:^|\n|[ \t]{2,})\s*\(?([A-Ea-e])\)?[\.\)]\s+',
        )
        opt_matches = list(opt_regex.finditer(block))

        # Keep only monotonically increasing A -> B -> C -> D (-> E) starting from A
        valid_opts = []
        expected_order = ['A', 'B', 'C', 'D', 'E']
        next_idx = 0
        for om in opt_matches:
            letter = om.group(1).upper()
            if next_idx < len(expected_order) and letter == expected_order[next_idx]:
                valid_opts.append((letter, om))
                next_idx += 1

        if len(valid_opts) < 4:
            # Try looser single-space inline option split (e.g., "A. Cat B. Dog C. Cow D. Goat")
            loose_regex = re.compile(r'(?:^|\s)\(?([A-E])\)?[\.\)]\s+')
            opt_matches = list(loose_regex.finditer(block))
            valid_opts = []
            next_idx = 0
            for om in opt_matches:
                letter = om.group(1).upper()
                if next_idx < len(expected_order) and letter == expected_order[next_idx]:
                    valid_opts.append((letter, om))
                    next_idx += 1

        if len(valid_opts) < 4:
            continue

        question_text = re.sub(r'\s+', ' ', block[:valid_opts[0][1].start()]).strip()
        if not question_text or len(question_text) < 4:
            continue

        options = {'A': '', 'B': '', 'C': '', 'D': '', 'E': ''}
        for i, (letter, om) in enumerate(valid_opts):
            o_start = om.end()
            o_end = valid_opts[i + 1][1].start() if i + 1 < len(valid_opts) else len(block)
            options[letter] = re.sub(r'\s+', ' ', block[o_start:o_end]).strip()

        correct = inline_ans or answer_key_map.get(q_num, '')
        parsed.append({
            'number': q_num,
            'question_text': question_text,
            'option_a': options['A'],
            'option_b': options['B'],
            'option_c': options['C'],
            'option_d': options['D'],
            'option_e': options['E'],
            'correct_option': correct or 'A',
            'has_answer': bool(correct),
            'explanation': explanation,
            'topic': '',
            'section': '',
            'passage': '',
        })

    return parsed


def parse_csv_file(file_obj):
    raw = file_obj.read()
    if isinstance(raw, bytes):
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252', errors='replace')
    else:
        text = raw
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        cleaned = {}
        for k, v in row.items():
            if k is None:
                continue
            key = k.strip().lower()
            if isinstance(v, list):
                val = ', '.join(str(x).strip() for x in v if x)
            else:
                val = str(v or '').strip()
            cleaned[key] = val
        if any(cleaned.values()):
            rows.append(cleaned)
    return rows


def parse_json_file(file_obj):
    raw = file_obj.read()
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8-sig', errors='replace')
    payload = json.loads(raw)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ('questions', 'data', 'results', 'items'):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise ValueError('JSON file must be a list of questions or an object containing a "questions" or "data" array.')


def _normalize_image_key(path_str):
    cleaned = str(path_str or '').strip().replace('\\', '/')
    while cleaned.startswith('./'):
        cleaned = cleaned[2:]
    return cleaned.lstrip('/').lower()


def _safe_image_basename(path_str):
    base = os.path.basename(str(path_str or '').replace('\\', '/')).strip()
    stem, ext = os.path.splitext(base)
    safe_stem = re.sub(r'[^A-Za-z0-9._-]+', '_', stem).strip('._') or 'diagram'
    return f'{safe_stem[:80]}{ext.lower()}'


def _register_image_in_map(image_map, rel_path, img_bytes):
    norm_rel = _normalize_image_key(rel_path)
    base_name = os.path.basename(norm_rel)
    safe_name = _safe_image_basename(rel_path)
    entry = (safe_name, img_bytes)
    if norm_rel:
        image_map[norm_rel] = entry
        # Also strip a leading top-level folder (e.g. "pack/images/q1.png" -> "images/q1.png")
        parts = norm_rel.split('/', 1)
        if len(parts) == 2 and parts[1]:
            image_map.setdefault(parts[1], entry)
    if base_name:
        image_map.setdefault(base_name, entry)


def build_image_map_from_uploads(uploaded_files):
    """Build a filename -> (safe_name, bytes) lookup from multiple uploaded image files."""
    image_map = {}
    for uf in uploaded_files or []:
        name = getattr(uf, 'name', '') or ''
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise ValueError(f'Unsupported diagram format for "{name}". Allowed: JPG, PNG, WEBP, GIF.')
        if getattr(uf, 'size', 0) and uf.size > MAX_IMAGE_SIZE:
            raise ValueError(f'Diagram "{name}" exceeds the 5MB per-image limit.')
        data = uf.read()
        if len(data) > MAX_IMAGE_SIZE:
            raise ValueError(f'Diagram "{name}" exceeds the 5MB per-image limit.')
        _register_image_in_map(image_map, name, data)
    return image_map


def parse_zip_bundle(file_obj, expected_format=None):
    """
    Parse a .zip bundle containing a .csv or .json question file plus diagram images.
    Returns (records, detected_source_type, image_map).
    """
    raw_bytes = file_obj.read()
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile:
        raise ValueError('Uploaded file is not a valid ZIP archive.')

    csv_candidates = []
    json_candidates = []
    image_map = {}
    total_uncompressed = 0

    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            member_name = info.filename.replace('\\', '/')
            base_name = os.path.basename(member_name)
            if not base_name or base_name.startswith('.') or '__MACOSX/' in member_name:
                continue

            total_uncompressed += info.file_size
            if total_uncompressed > MAX_ZIP_TOTAL_BYTES:
                raise ValueError('ZIP archive exceeds the 100MB uncompressed safety limit.')

            ext = os.path.splitext(base_name)[1].lower()
            if ext == '.csv':
                csv_candidates.append(info)
            elif ext == '.json':
                json_candidates.append(info)
            elif ext in ALLOWED_IMAGE_EXTENSIONS:
                if info.file_size > MAX_IMAGE_SIZE:
                    raise ValueError(f'Diagram "{base_name}" inside ZIP exceeds the 5MB limit.')
                img_bytes = zf.read(info)
                _register_image_in_map(image_map, member_name, img_bytes)

        data_info = None
        src_type = None
        if expected_format == 'csv' and csv_candidates:
            data_info = csv_candidates[0]
            src_type = 'csv'
        elif expected_format == 'json' and json_candidates:
            data_info = json_candidates[0]
            src_type = 'json'
        elif csv_candidates:
            data_info = csv_candidates[0]
            src_type = 'csv'
        elif json_candidates:
            data_info = json_candidates[0]
            src_type = 'json'
        else:
            raise ValueError('ZIP bundle must contain a .csv or .json question file alongside your images.')

        data_bytes = zf.read(data_info)
        if src_type == 'csv':
            records = parse_csv_file(io.BytesIO(data_bytes))
        else:
            records = parse_json_file(io.BytesIO(data_bytes))

    return records, src_type, image_map


def _resolve_image_from_map(image_ref, image_map):
    if not image_ref or not image_map:
        return None
    norm = _normalize_image_key(image_ref)
    if norm in image_map:
        return image_map[norm]
    base = os.path.basename(norm)
    if base in image_map:
        return image_map[base]
    return None


def fetch_from_external_api(provider='aloc', api_key='', custom_url='', exam_type='jamb', subject='mathematics', year='', limit=20):
    """
    Fetch verified past questions from ALOC Station API v1 or any custom JSON URL.
    Uses Python's built-in urllib so no third-party HTTP library is required.
    """
    headers = {
        'User-Agent': 'LegitEdu-Classroom-Importer/1.0',
        'Accept': 'application/json',
    }

    if provider == 'aloc':
        if not api_key:
            raise ValueError('An ALOC Station API key is required. Get a free key at https://aloc.com.ng and enter it here or set ALOC_API_KEY in .env.')
        params = {
            'subject': subject.lower().replace('-', '_'),
            'examType': exam_type.lower().replace('-', '_'),
        }
        if year:
            params['year'] = str(year)
        if limit:
            params['limit'] = str(min(int(limit), 100))
        url = 'https://dev.aloc.com.ng/api/v1/questions?' + urllib.parse.urlencode(params)
        headers['X-API-Key'] = api_key.strip()
        source_label = f'ALOC Station API ({exam_type.upper()} {subject})'
    elif provider == 'custom_url':
        if not custom_url or not custom_url.startswith(('http://', 'https://')):
            raise ValueError('Please enter a valid http:// or https:// JSON feed URL.')
        url = custom_url.strip()
        if api_key:
            headers['Authorization'] = f'Bearer {api_key.strip()}'
            headers['X-API-Key'] = api_key.strip()
        source_label = f'External JSON Feed ({urllib.parse.urlparse(url).netloc})'
    else:
        raise ValueError('Unsupported API provider.')

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode('utf-8', errors='replace')
            payload = json.loads(body)
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace')[:240]
        raise ValueError(f'API returned HTTP {e.code}: {detail}')
    except urllib.error.URLError as e:
        raise ValueError(f'Could not reach API endpoint: {e.reason}')
    except json.JSONDecodeError:
        raise ValueError('The API response was not valid JSON.')

    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get('data') or payload.get('questions') or payload.get('results') or []
        if isinstance(items, dict):
            items = [items]
    else:
        items = []

    return items, source_label


def commit_questions(
    records,
    *,
    source_type='csv',
    source_name='Upload',
    default_exam=None,
    default_subject=None,
    default_year=None,
    uploaded_by=None,
    notes='',
    image_files=None,
):
    """
    Validate, deduplicate, and bulk-insert normalized question records into the database.
    Optionally attaches diagram images matched from `image_files` (ZIP bundle or multi-upload).
    Returns (batch, summary_dict).
    """
    imported = 0
    skipped_duplicates = 0
    attached_images = 0
    errors = []
    warnings = []
    image_map = image_files or {}

    with transaction.atomic():
        batch = QuestionImportBatch.objects.create(
            source_type=source_type,
            source_name=source_name[:255],
            exam_type=default_exam,
            subject=default_subject,
            year=default_year,
            uploaded_by=uploaded_by if (uploaded_by and uploaded_by.is_authenticated) else None,
            notes=notes,
        )

        # Pre-load existing hashes for fast duplicate checks
        existing_hashes = set(Question.objects.values_list('content_hash', flat=True))
        topic_cache = {}

        for idx, raw_item in enumerate(records, start=1):
            norm = normalize_record(
                raw_item,
                default_exam=default_exam,
                default_subject=default_subject,
                default_year=default_year,
                default_source=source_name,
            )
            if not norm:
                errors.append(f'Row {idx}: Invalid record format.')
                continue

            exam = resolve_exam_type(norm['exam_type'], fallback=default_exam)
            subject = resolve_subject(norm['subject'], fallback=default_subject, auto_create=True)

            if not exam:
                errors.append(f'Row {idx}: Unknown exam type "{norm["exam_type"]}".')
                continue
            if not subject:
                errors.append(f'Row {idx}: Missing or unknown subject.')
                continue
            if not norm['question_text']:
                errors.append(f'Row {idx}: Question text is empty.')
                continue

            # Resolve optional diagram image references for this row
            resolved_images = {}
            missing_images = []
            for img_field in (
                'question_image',
                'option_a_image',
                'option_b_image',
                'option_c_image',
                'option_d_image',
                'option_e_image',
                'explanation_image',
            ):
                ref = norm.get(img_field)
                if ref:
                    matched = _resolve_image_from_map(ref, image_map)
                    if matched:
                        resolved_images[img_field] = matched
                    else:
                        missing_images.append(f'{img_field}="{ref}"')

            # Each of A-D must have either text or a matched diagram image
            opt_valid = True
            for letter in ('a', 'b', 'c', 'd'):
                if not norm[f'option_{letter}'] and f'option_{letter}_image' not in resolved_images:
                    opt_valid = False
                    break
            if not opt_valid:
                extra_hint = f' (missing image: {", ".join(missing_images)})' if missing_images else ''
                errors.append(f'Row {idx}: Options A, B, C, and D must each have text or a diagram image{extra_hint}.')
                continue

            correct = norm['correct_option']
            if correct not in ('A', 'B', 'C', 'D', 'E'):
                errors.append(f'Row {idx}: Invalid correct option "{correct}".')
                continue
            if correct == 'E' and not (norm['option_e'] or 'option_e_image' in resolved_images):
                correct = 'A'

            q_hash = compute_question_hash(exam.id, subject.id, norm['question_text'])
            if q_hash in existing_hashes:
                skipped_duplicates += 1
                continue

            topic_obj = None
            if norm['topic']:
                t_slug = slugify(norm['topic'])[:160] or 'general'
                cache_key = (subject.id, t_slug)
                if cache_key not in topic_cache:
                    topic_obj, _ = Topic.objects.get_or_create(
                        subject=subject,
                        slug=t_slug,
                        defaults={'name': norm['topic'][:160]},
                    )
                    topic_cache[cache_key] = topic_obj
                else:
                    topic_obj = topic_cache[cache_key]

            q = Question(
                exam_type=exam,
                subject=subject,
                topic=topic_obj,
                year=norm['year'],
                section=norm['section'],
                passage=norm['passage'],
                question_text=norm['question_text'],
                option_a=norm['option_a'],
                option_b=norm['option_b'],
                option_c=norm['option_c'],
                option_d=norm['option_d'],
                option_e=norm['option_e'],
                correct_option=correct,
                explanation=norm['explanation'],
                difficulty=norm['difficulty'],
                source_reference=norm['source_reference'] or source_name[:255],
                content_hash=q_hash,
                is_verified=True,
                is_active=True,
                created_by=uploaded_by if (uploaded_by and uploaded_by.is_authenticated) else None,
                import_batch=batch,
            )
            for img_field, (safe_name, img_bytes) in resolved_images.items():
                getattr(q, img_field).save(safe_name, ContentFile(img_bytes), save=False)
                attached_images += 1
            q.save()

            if missing_images:
                warnings.append(f'Row {idx}: Imported question, but diagram(s) not found in upload: {", ".join(missing_images)}.')

            existing_hashes.add(q_hash)
            imported += 1

        batch.imported_count = imported
        batch.skipped_duplicates = skipped_duplicates
        batch.error_count = len(errors)
        notes_lines = errors[:25] + warnings[:15]
        if notes_lines and not batch.notes:
            batch.notes = '\n'.join(notes_lines)
        batch.save()

    return batch, {
        'batch_id': batch.id,
        'imported': imported,
        'skipped_duplicates': skipped_duplicates,
        'attached_images': attached_images,
        'error_count': len(errors),
        'errors': errors[:15],
        'warnings': warnings[:15],
    }


def generate_csv_template_string():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_TEMPLATE_HEADERS)
    writer.writerow([
        'jamb',
        'English Language',
        '2022',
        'Lexis & Structure',
        'Nearest in Meaning',
        '',
        'Despite his wealth, the businessman lived a spartan life.',
        'luxurious',
        'austere',
        'flamboyant',
        'chaotic',
        '',
        'B',
        'Spartan means simple, disciplined, and lacking luxury. Austere is the closest synonym.',
        'medium',
        'JAMB UTME 2022 Past Question',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
    ])
    writer.writerow([
        'jamb',
        'Physics',
        '2021',
        'Heat & Humidity',
        '',
        '',
        'Which of the following instruments is used to measure relative humidity?',
        'Hydrometer',
        'Hygrometer',
        'Barometer',
        'Manometer',
        '',
        'B',
        'A hygrometer measures relative humidity of the atmosphere.',
        'easy',
        'JAMB UTME 2021 Past Question',
        '',
        '',
        '',
        '',
        '',
        '',
        '',
    ])
    return '\ufeff' + buf.getvalue()


def generate_json_template_string():
    sample = {
        'format': 'legitedu-cbt-v1',
        'notes': 'Upload via /admin/classroom/upload/ (JSON or ZIP tab). exam_type can be jamb, waec, neco, or post-utme. Optional image fields accept filenames bundled in a .zip or uploaded alongside the file.',
        'questions': [
            {
                'exam_type': 'jamb',
                'subject': 'Mathematics',
                'year': 2022,
                'topic': 'Simultaneous Equations',
                'section': '',
                'passage': '',
                'question_text': 'If 2x + y = 7 and x - y = 2, find the value of x.',
                'question_image': '',
                'option_a': '1',
                'option_a_image': '',
                'option_b': '2',
                'option_b_image': '',
                'option_c': '3',
                'option_c_image': '',
                'option_d': '4',
                'option_d_image': '',
                'option_e': '',
                'option_e_image': '',
                'correct_option': 'C',
                'explanation': 'Adding both equations gives 3x = 9, therefore x = 3.',
                'explanation_image': '',
                'difficulty': 'easy',
                'source_reference': 'JAMB UTME 2022 Past Question',
            },
            {
                'exam_type': 'waec',
                'subject': 'Biology',
                'year': 2021,
                'topic': 'Endocrine System',
                'section': '',
                'passage': '',
                'question_text': 'The mammalian organ which acts both as an endocrine and an exocrine gland is the ____.',
                'question_image': '',
                'option_a': 'liver',
                'option_a_image': '',
                'option_b': 'pancreas',
                'option_b_image': '',
                'option_c': 'adrenal gland',
                'option_c_image': '',
                'option_d': 'salivary gland',
                'option_d_image': '',
                'option_e': '',
                'option_e_image': '',
                'correct_option': 'B',
                'explanation': 'The pancreas secretes digestive enzymes through ducts (exocrine) and insulin/glucagon directly into blood (endocrine).',
                'explanation_image': '',
                'difficulty': 'medium',
                'source_reference': 'WAEC WASSCE Past Question',
            },
        ],
    }
    return json.dumps(sample, indent=2)


# Minimal valid 1x1 PNG used for the sample ZIP bundle
_SAMPLE_PNG_BYTES = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
)


def generate_zip_template_bytes():
    """Generate a ready-to-edit ZIP template containing questions.csv, an images/ folder, and README.txt."""
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(CSV_TEMPLATE_HEADERS)
    writer.writerow([
        'jamb',
        'Physics',
        '2022',
        'Current Electricity',
        '',
        '',
        'Study the circuit diagram above and calculate the total resistance.',
        '2 Ohms',
        '4 Ohms',
        '6 Ohms',
        '8 Ohms',
        '',
        'B',
        'Resistors in parallel combine as 1/R = 1/R1 + 1/R2.',
        'medium',
        'JAMB UTME 2022 Past Question',
        'sample_circuit.png',
        '',
        '',
        '',
        '',
        '',
        '',
    ])

    readme = (
        'LegitEdu CBT — CSV + Diagrams ZIP Upload Guide\n'
        '==============================================\n\n'
        '1. Put all your question diagrams/graphs inside the "images/" folder (JPG, PNG, WEBP, or GIF, max 5MB each).\n'
        '2. In questions.csv, type the image filename in any of these optional columns:\n'
        '   - question_image      (diagram shown above the question)\n'
        '   - option_a_image ... option_e_image  (diagram/graph for individual choices)\n'
        '   - explanation_image   (worked solution diagram)\n'
        '3. Leave option text blank if an option is an image/graph only.\n'
        '4. Zip the folder (questions.csv + images/) and upload the .zip in Admin -> Upload Documents -> Tab 2.\n'
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('questions.csv', '\ufeff' + csv_buf.getvalue())
        zf.writestr('images/sample_circuit.png', _SAMPLE_PNG_BYTES)
        zf.writestr('README.txt', readme)
    return out.getvalue()
