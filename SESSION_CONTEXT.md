# Legit-Edu — Session Context & Handoff Guide

**Last Updated:** 2026-12-22
**Branch:** `main`
**Project:** LegitEdu Consults (`c:\Projects\Legit-Edu`)
**Stack:** Django 6.0.6, Python 3.14, SQLite (local dev), Bootstrap 5, Font Awesome 6, WhiteNoise, DRF
**Apps:** `accounts`, `blog`, `scholarship`, `classroom`, `config`

---

## 1. Current Progress (Completed in This Session)

All changes below are implemented, migrated locally, and verified with `python manage.py check` and `python manage.py test` (**7/7 tests passing**).

### A. Moved Document / Question Upload Portal to Admin-Only Panel
- **Removed completely from the public website** (zero visible links/CTAs for regular users):
  - `templates/base.html`: Removed `Upload Questions (PDF/CSV)` from the `Classroom & CBT` navbar dropdown.
  - `templates/classroom/_subnav.html`: Removed the `Upload Questions` sub-nav tab.
  - `templates/classroom/hub.html`: Removed upload wording in hero copy, replaced the 4th capability strip card with **Worked Explanations**, and removed the sidebar **Have PDF Past Questions?** promo card and **Recent Bank Updates** import log.
  - `templates/classroom/question_bank.html`: Removed header **Upload Questions** button and empty-state **Open Upload Portal** button.
  - `classroom/urls.py`: Removed all `/classroom/upload/*` public routes (`/classroom/upload/` now returns `404`).
- **Relocated intact under `/admin/classroom/upload/` and locked to staff/admins**:
  - `config/urls.py`: Mounted admin-only routes before `path('admin/', admin.site.urls)`:
    - `/admin/classroom/upload/` (`question_upload_portal`)
    - `/admin/classroom/upload/template/csv/` (`download_csv_template`)
    - `/admin/classroom/upload/template/json/` (`download_json_template`)
    - `/admin/classroom/upload/template/zip/` (`download_zip_template`)
    - `/admin/classroom/upload/parse-pdf/` (`parse_pdf_upload`)
    - `/admin/classroom/upload/commit/` (`commit_parsed_questions`)
  - `classroom/views.py`: Decorated page and template download views with `@staff_member_required(login_url='admin:login')`; AJAX endpoints (`parse_pdf_upload`, `commit_parsed_questions`) return HTTP `403` JSON for non-staff or inactive users.
  - `templates/classroom/upload_portal.html`: Preserved the exact 4-tab upload UI (PDF/Text Smart Importer, CSV/JSON/ZIP Upload, Single Question Form, External API Sync, Import History Log) with an Admin Panel top navigation bar replacing `_subnav.html`.
- **Direct entry points added inside Django Admin**:
  - `templates/admin/base_site.html`: Added **Upload Documents & Questions** link to the top-right admin header bar.
  - `templates/admin/index.html`: Added a **Classroom Document & Past-Question Uploader** quick-access card above the app list.
  - `templates/admin/classroom/question/change_list.html` & `templates/admin/classroom/questionimportbatch/change_list.html`: Added upload portal buttons in `object-tools`.

### B. Fixed CSV Template Upload Bug
- **Fixed `ValueError: Field 'id' expected a number but got ''`** when submitting CSV/JSON uploads with `"From CSV"` / `"From JSON"` selected (`default_subject=""`).
  - `classroom/views.py`: Added `_get_model_by_id(model_cls, raw_id)` helper and replaced all raw `.filter(id=...)` calls across CSV/JSON upload, single-question entry, API import, and PDF commit.
  - `classroom/importers.py`: Hardened `parse_csv_file()` to try `utf-8-sig` first and fall back to `cp1252` (for Excel-saved CSVs containing smart quotes/dashes like `’` and `—`), and safely handle rows with extra trailing columns.

### C. Added Full Diagram, Picture & Graph Support (#1 Bulk ZIP + #3 Option/Explanation Images)
- **Database & Model (`classroom/models.py`)**:
  - Added optional `ImageField`s on `Question`: `option_a_image`, `option_b_image`, `option_c_image`, `option_d_image`, `option_e_image` (`upload_to='classroom/options/'`) and `explanation_image` (`upload_to='classroom/explanations/'`) alongside existing `question_image`.
  - Made `option_a`–`option_d` text fields `blank=True, default=''` so image-only options (e.g., *"Which graph represents uniform acceleration?"*) are valid.
  - Updated `Question.clean()` to validate all image fields and require each of A–D to have either text or an image.
  - Added `Question.has_diagram` property and `Question.get_options_detailed()` helper.
  - Created and applied migration `classroom/migrations/0002_question_explanation_image_question_option_a_image_and_more.py`.
- **Bulk Importer (`classroom/importers.py`)**:
  - Extended `CSV_TEMPLATE_HEADERS` and JSON template with 7 optional diagram columns at the end (100% backward-compatible with older 16-column CSVs):
    `question_image`, `option_a_image`, `option_b_image`, `option_c_image`, `option_d_image`, `option_e_image`, `explanation_image`.
  - Added `parse_zip_bundle()` to import `.zip` archives containing a `.csv` or `.json` file plus an `images/` folder (matching by relative path or basename, ignoring `__MACOSX/` and hidden files, enforcing `.jpg/.jpeg/.png/.webp/.gif`, 5MB/image, and 100MB uncompressed safety cap).
  - Added `build_image_map_from_uploads()` so admins can alternatively upload a plain `.csv`/`.json` plus multiple diagram files via the multi-file input without zipping.
  - Added `generate_zip_template_bytes()` for one-click download of a sample ZIP bundle (`questions.csv` + `images/sample_circuit.png` + `README.txt`).
- **Admin & Upload UI (`classroom/admin.py`, `templates/classroom/upload_portal.html`)**:
  - Tab 2 accepts `.csv,.zip` and `.json,.zip` plus optional `diagram_images` multi-file upload and a **Download Sample ZIP** button.
  - Tab 3 (Single Question Form) supports optional diagram uploads for Options A–E and Explanation.
  - `QuestionAdmin` now includes a `Diagram` boolean column, a `Has diagram` sidebar filter (`With diagram(s)` / `Text only`), paired text+image fieldsets, and live clickable **Attached Diagram Previews**.
- **Student Rendering (`templates/classroom/cbt_session.html`, `question_bank.html`, `cbt_result.html`, `static/css/classroom.css`)**:
  - Renders `question_image`, `option_*_image` (text+image or image-only), and `explanation_image` across Live CBT sessions, Past Questions Study Bank, and Result Slips with crisp white-backed diagram containers.

---

## 2. Key Architectural Decisions

1. **Admin URL Mounting Order (`config/urls.py`)**:
   - The `/admin/classroom/upload/*` routes are mounted **before** `path('admin/', admin.site.urls)` so they live inside the `/admin/` namespace without colliding with Django Admin's catch-all URL resolver, while preserving existing URL names (`question_upload_portal`, `download_csv_template`, etc.).
2. **Strict Admin-Only Security Boundary**:
   - Page/template endpoints use `@staff_member_required(login_url='admin:login')` (redirects both anonymous users and authenticated non-staff students to `/admin/login/`).
   - AJAX endpoints (`parse_pdf_upload`, `commit_parsed_questions`) return HTTP `403` JSON instead of HTML redirects so client code and API probes get explicit authorization errors.
3. **Backward-Compatible CSV/JSON Schema**:
   - All 7 diagram columns are appended after the original 16 columns and are optional. Existing CSVs (such as the JAMB Government 2010–2018 pack) import unchanged without adding the new columns.
   - Missing diagram filenames in a CSV/ZIP row produce non-fatal warnings if option text is present, or a clear row error if an image-only option is missing its file.
4. **Diagram Matching Flexibility**:
   - Image references in CSV/JSON match both normalized relative paths (`images/phy_q1.png`) and bare filenames (`phy_q1.png`), case-insensitively, and filenames are sanitized before saving via Django `ContentFile`.
5. **Isolated Media in Tests (`classroom/tests.py`)**:
   - Diagram upload tests wrap execution in `tempfile.TemporaryDirectory()` + `@override_settings(MEDIA_ROOT=...)` so running `manage.py test` never writes test PNGs into the repository's `media/` folder.

---

## 3. Switching to Another PC — Checklist

### Before leaving this PC
> **Important:** The changes from this session are currently **uncommitted** in the working tree!
1. Review and commit everything (including `SESSION_CONTEXT.md`, `templates/admin/`, and migration `0002_...`):
   ```powershell
   git status
   git add -A
   git commit -m "Move question upload portal to admin, fix CSV upload, and add diagram/ZIP support"
   git push
   ```
2. Note: `db.sqlite3` and `media/` may contain local data/uploaded questions — check `.gitignore` or back up `db.sqlite3` / `media/` separately if you want local uploaded data carried over directly.

### On the new PC
```powershell
git clone <repo-url>   # or: git pull
cd Legit-Edu
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_classroom          # only needed on a fresh DB
python manage.py createsuperuser         # if you need an admin account locally
python manage.py test                    # verify all 7 tests pass
python manage.py runserver
```
Then visit `http://127.0.0.1:8000/admin/` → click **Open Upload Portal →** (or go straight to `http://127.0.0.1:8000/admin/classroom/upload/`).

---

## 4. Exact Next Tasks to Tackle

1. **Commit & Push Pending Session Work** (before switching PCs) and verify clean pull + test run on the new machine.
2. **Import Past Question Packs via `/admin/classroom/upload/`**:
   - Re-upload the JAMB Government (2010–2018) CSV pack with `"From CSV"` selected and confirm all questions + topics appear properly in Study Bank and JAMB CBT.
   - Test a real diagram-heavy science pack (e.g., Physics / Biology / Mathematics) using the new **CSV + Images ZIP** workflow (download the sample ZIP from `/admin/classroom/upload/template/zip/` as a starting template).
3. **Optional Diagram UX Enhancements (Deferred from earlier discussion)**:
   - **Click-to-zoom lightbox** on `.cbt-question-image`, `.cbt-option-image`, and `.cbt-explanation-image` so students on mobile/small screens can enlarge dense graphs or circuit diagrams during CBT.
   - **PDF Preview Image Picker (#2)**: Allow attaching cropped diagram screenshots per row directly inside Tab 1's PDF/Text parsed preview table before clicking **Save All**.
   - **Auto-Extract Embedded PDF Figures (#4)**: Extract embedded images alongside text when uploading PDF past-question packs (using `pypdf` / `PyMuPDF`).
4. **Pre-Deployment / Production Readiness Cleanup**:
   - In `config/settings.py`: Move `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` back to environment variables (`config(...)`) instead of hardcoded `trycloudflare.com` tunnel hostnames.
   - Configure persistent media storage (or server volume/S3/Cloudinary) for uploaded `classroom/questions/`, `classroom/options/`, and `classroom/explanations/` diagrams before hosting in production, and run `python manage.py collectstatic`.
