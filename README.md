# CBSE Exam Tracker (Class 10 and 12)

## Run it
You need Python 3.9 or newer, and internet the first time (to install two packages).

- Windows: double-click `start.bat`
- Mac / Linux: run `./start.sh`

Then open http://127.0.0.1:5000 and choose "New student? Create account".

## Pages
| Page | What it does |
|---|---|
| Home | Upcoming exams with date, time and countdown; edit or delete |
| + ADD EXAM | Subject, type, date, time, notes; quick add of main CBSE board papers |
| Important Dates | Practicals, admit card, pre-boards, results; add school dates |
| Preparation Timetable | Daily time slot, minutes, target date, chapters and % done per subject |
| Today's Tasks | Chapters to study today, in time order |

## How today's plan works
Unfinished chapters are spread evenly over the days left until the target date, or
the day before the matching exam if that is sooner. A subject past its deadline gets
at most 3 chapters a day. Name the subject like the exam (e.g. "Science") to link them.

## Where data is stored
`data/tracker.db` (SQLite). It survives page refreshes, server restarts and reboots.
Deleting the `data` folder erases everything. When updating the code, keep that folder.

- Backup: `.venv/bin/python manage.py backup` (Windows: `.venv\Scripts\python manage.py backup`)
- Forgotten password: `... manage.py reset-password USERNAME`

## Security
In place: salted password hashes (PBKDF2), HttpOnly SameSite cookies, CSRF tokens,
parameterised SQL, per-student access checks, input validation, login lockout after
5 wrong tries, Content-Security-Policy and related headers.

Not in place: the database file is not encrypted, there is no email verification or
self-service password reset, and registration is open to anyone who can reach the site.

## Putting it on the internet
By default only your own computer can open the site. Before going public:
1. Use a host with a **persistent disk** and point `TRACKER_DATA_DIR` to it.
   Hosts with temporary disks will lose the data on restart.
2. Serve it over HTTPS and set `TRACKER_HTTPS=1`.
3. Behind a reverse proxy, configure Werkzeug `ProxyFix`, or login lockout will see
   every visitor as the same address.
4. Add sign-up rate limiting, schedule backups and write a privacy notice, as most
   users will be under 18.

## Updating CBSE dates
Edit `cbse_data.py` and restart. Dates were collected on 5 December 2026; the ones
marked "expected" are estimates.

## Tests
`pip install pytest` then `python -m pytest`
