from pathlib import Path
from decouple import config
from django.core.management.base import BaseCommand, CommandError
from classroom.importers import (
    commit_questions,
    extract_text_from_pdf_bytes,
    fetch_from_external_api,
    parse_csv_file,
    parse_json_file,
    parse_past_question_text,
    parse_year,
    resolve_exam_type,
    resolve_subject,
)


class Command(BaseCommand):
    help = 'Bulk import CBT questions from a PDF, CSV, JSON file, folder of PDFs, or External API (ALOC Station / JSON URL).'

    def add_arguments(self, parser):
        parser.add_argument('--pdf', type=str, help='Path to a PDF or TXT past-questions file (or directory of PDFs)')
        parser.add_argument('--csv', type=str, help='Path to a CSV file matching the LegitEdu template')
        parser.add_argument('--json', type=str, help='Path to a JSON file')
        parser.add_argument('--aloc', action='store_true', help='Import from ALOC Station API v1')
        parser.add_argument('--url', type=str, help='Import from a custom public JSON URL')
        parser.add_argument('--key', type=str, default='', help='API key (defaults to ALOC_API_KEY in .env)')
        parser.add_argument('--exam', type=str, default='jamb', help='Default exam type slug (jamb, waec, neco, post-utme)')
        parser.add_argument('--subject', type=str, default='', help='Default subject name or slug')
        parser.add_argument('--year', type=str, default='', help='Default exam year e.g. 2022')
        parser.add_argument('--limit', type=int, default=40, help='Max items when importing from API')

    def handle(self, *args, **opts):
        exam = resolve_exam_type(opts['exam'])
        subject = resolve_subject(opts['subject'], auto_create=bool(opts['subject'])) if opts['subject'] else None
        year = parse_year(opts['year'])

        if opts['pdf']:
            p = Path(opts['pdf'])
            if not p.exists():
                raise CommandError(f'Path not found: {p}')
            files = sorted(p.glob('*.pdf')) if p.is_dir() else [p]
            for f in files:
                raw_bytes = f.read_bytes()
                text = raw_bytes.decode('utf-8-sig', errors='replace') if f.suffix.lower() == '.txt' else extract_text_from_pdf_bytes(raw_bytes)
                parsed = parse_past_question_text(text)
                if not parsed:
                    self.stdout.write(self.style.WARNING(f'No questions parsed from {f.name}.'))
                    continue
                _, summary = commit_questions(
                    parsed,
                    source_type='pdf',
                    source_name=f.name,
                    default_exam=exam,
                    default_subject=subject,
                    default_year=year,
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        f"{f.name}: imported={summary['imported']}, duplicates={summary['skipped_duplicates']}, errors={summary['error_count']}"
                    )
                )
            return

        if opts['csv']:
            p = Path(opts['csv'])
            if not p.exists():
                raise CommandError(f'CSV file not found: {p}')
            with p.open('rb') as fh:
                records = parse_csv_file(fh)
            _, summary = commit_questions(
                records,
                source_type='csv',
                source_name=p.name,
                default_exam=exam,
                default_subject=subject,
                default_year=year,
            )
            self.stdout.write(self.style.SUCCESS(f"CSV Import: {summary}"))
            return

        if opts['json']:
            p = Path(opts['json'])
            if not p.exists():
                raise CommandError(f'JSON file not found: {p}')
            with p.open('rb') as fh:
                records = parse_json_file(fh)
            _, summary = commit_questions(
                records,
                source_type='json',
                source_name=p.name,
                default_exam=exam,
                default_subject=subject,
                default_year=year,
            )
            self.stdout.write(self.style.SUCCESS(f"JSON Import: {summary}"))
            return

        if opts['aloc'] or opts['url']:
            provider = 'aloc' if opts['aloc'] else 'custom_url'
            api_key = opts['key'] or config('ALOC_API_KEY', default='')
            items, label = fetch_from_external_api(
                provider=provider,
                api_key=api_key,
                custom_url=opts['url'] or '',
                exam_type=exam.slug if exam else 'jamb',
                subject=subject.slug if subject else 'mathematics',
                year=year or '',
                limit=opts['limit'],
            )
            _, summary = commit_questions(
                items,
                source_type='api',
                source_name=label,
                default_exam=exam,
                default_subject=subject,
                default_year=year,
            )
            self.stdout.write(self.style.SUCCESS(f"API Import ({label}): {summary}"))
            return

        raise CommandError('Specify one of --pdf, --csv, --json, --aloc, or --url.')
