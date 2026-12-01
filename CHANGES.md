# Steps 1 to 3: security, database foundation, purposes

## Apply it (5 minutes)

1. Unzip over your project. **Keep your own** `.env`, `ttps_school.db` and `uploads/` (they are not in this zip).
2. `pip install -r requirements.txt`
3. Add to your `.env` (see `.env.example`):
   - `JWT_SECRET_KEY=` a fixed random value, 32+ characters. Generate one:
     `python -c "import secrets; print(secrets.token_urlsafe(48))"`
   - optional: `ALLOWED_ORIGINS=http://localhost:5173`
4. `python migrate.py`. Backs up your DB, adds the new columns and tables, carries each class fee over, links old parent accounts, and prints every admission number. (It also runs automatically when the API starts.)
5. `pytest` (54 tests), then `uvicorn app.main:app --reload` and `cd frontend && npm install && npm run dev`.

**Parents now sign in with the admission number, not the child's name.** Run `python migrate.py` to list them, or use the bursar's `GET /admin/students`.

## Step 1: security

| Problem | Fix |
|---|---|
| Every `/admin/*` route was open to anyone | Whole router requires an admin/bursar token; role is read from the DB, not the token |
| `/parent/register` could overwrite any account's password | Registration only claims an existing student (admission number + phone on file); never changes an existing account (409) |
| Login by child's name (guessable, collides) | Login by admission number; generic error messages |
| No brute-force protection | 5 failed attempts per 15 min per account+IP, then 429 (in-memory; move to Redis if you run several workers) |
| JWT secret regenerated on every restart | `JWT_SECRET_KEY` is required and must be 32+ characters; errors no longer print your `.env` values |
| Plaintext-password fallback in `verify_password` | Removed. Hashes upgrade to 600k-iteration PBKDF2 on next login; old hashes still work |
| Receipts publicly downloadable at `/uploads` | Static mount removed; proofs served by `GET /admin/payments/{id}/proof` (admin only) |
| Upload accepted any file, client filename, any size | Checked by file content (JPG/PNG/WEBP/PDF), random filename, size cap (`MAX_UPLOAD_MB`, default 5) |
| `DATABASE_URL` in `.env` was ignored | `database.py` now uses settings |
| CORS `*`, hardcoded `127.0.0.1:8000` | CORS limited to `ALLOWED_ORIGINS`; frontend URL from `VITE_API_BASE_URL` |
| The AI warning never reached the bursar | `admin_notes` now included in the pending queue |

Also fixed while there: duplicate receipt images (SHA-256) and reused bank references are refused with a clear message; approving twice, or approving a rejected payment, is blocked; an approval that would exceed the term fee asks for confirmation; every decision records who and when.

## Step 2: database

- `payments`: `purpose`, `purpose_note`, `verification_method`, `reviewed_by_id`, `reviewed_at`, `file_hash`. Old rows become `SCHOOL_FEES`.
- New tables: `fee_schedule` (class x term x purpose), `bank_alerts` and `notifications` (used by the Gmail and notification steps).
- `classes.term_fee` is replaced by `fee_schedule`; the old ₦75,000 fallbacks are gone. An unset fee shows "Fee not set" instead of a made-up balance.
- Only `SCHOOL_FEES` payments count against the term fee; books/uniform/etc. never change it.
- Balances are per term (they summed every term before).
- New admin endpoints so nothing needs DB edits: `POST/GET /admin/students`, `POST /admin/students/bulk` (CSV), `GET/POST /admin/terms`, `POST /admin/terms/{id}/activate`, `GET/PUT /admin/fees`.
- `POST /parent/upload-receipt` already accepts `purpose` and `purpose_note` (required for OTHERS); the UI for it is Step 3.

## Removed
`force_seed.py`, `create_user.py`, `check_db.py` (broken or superseded) and the unused `frontend/src/component.jsx`.

## Before you go live
- Your `.env` holds a short default parent password; change it, and don't share the `.env`.
- Set a strong `DEFAULT_ADMIN_PASSWORD` for any new database.

## Step 3: purposes, segmentation, show/hide password (frontend only)

- **Parent upload form:** "What are you paying for?" (School Fees, Books, School Uniform, Sportswear, Others). Choosing Others shows a required box to type what the payment is for.
- **Segmentation:** the bursar dashboard has a card per purpose (verified total + pending count); click a card to filter both the pending queue and the history log, click again to clear. History has a Purpose column. Parents get the same filter chips over their transactions.
- Fee columns (term fee, balance, "Fee Cleared") only apply to School Fees; other purposes show "-" / "Not a fee" instead of a misleading balance.
- **Printed receipt** no longer always says "Tuition & Term Fees"; it names the purpose.
- **Show/hide password** (eye icon) on parent sign-in, create-account and bursar login.
- Upload errors now show readable messages instead of "[object Object]".

## Students and Fees screens (bursar)

Two new tabs in the bursar portal, so scripts are no longer needed for day-to-day setup:
- **Students:** add one student, or upload a CSV (with a template download); search by name or admission number; see which parents have registered. Phone numbers are normalised (`+234801...` = `0801...`).
- **Fees & Terms:** set the school fee per class for each term (empty box = "fee not set", clearing a box removes the fee), add classes, add a term, and switch the active term. Fees belong to a term, so a new term starts with no fees.
- Fixed: after a successful upload the file box still showed the old file name.
- Browser-tested end to end: parent sign-up, upload with "Others", duplicate-receipt message, proof preview as a private file, fee persistence after reload.

Scripts for resetting: `reset_database.py` (wipe and create a new admin, with backup), `import_students.py` (CSV import, optional parent logins), `reset_password.py` (admin password).

## Next
The non-receipt upload gate (block non-receipts and check the reference ID), then Night 2: Gmail auto-verification, notification bell, risk score, dashboard.
