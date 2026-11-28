# Ilm Link: University LMS (Django + Wagtail, offline-first, AI-powered)

Three separate portals in one project:

| Portal | URL | Who | What they do |
|---|---|---|---|
| Student | `/student/` | students | subjects, lessons, quizzes, assignments, results, AI chatbot |
| Teacher | `/teach/` | teachers | sections, lessons (Wagtail editor), assignments + marks, attendance, gradebook, AI assistant |
| Admin | `/portal-admin/` | admins | live dashboard, approve accounts, monitor every student / teacher / section, university notices |

Extra tools: `/cms/` (Wagtail editor, teachers write lessons here) and `/manage/` (data manager:
departments, programs, terms, subjects, sections, enrolments).

## 1. Setup (Windows PowerShell)
You need **Python 3.12 or newer** (check with `python --version`).
```powershell
python -m venv venv                  # lowercase "venv"
venv\Scripts\activate                # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_demo           # demo data (run once)
python manage.py runserver
```
Open http://localhost:8000  (service workers / offline mode only work on localhost or HTTPS).

To start again from scratch: delete `db.sqlite3` and the `media` folder, then repeat migrate + seed_demo.

## 2. Demo accounts
| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Teacher | `teacher1` (Ayesha Khan) | `teacher123` |
| Teacher | `teacher2` (Hamza Malik) | `teacher123` |
| Student | `student` (Ali Raza) | `student123` |

Waiting for approval: `newstudent`, `newteacher` (log in as admin to approve them).
Teacher sign-up code: `ILM-TEACH-2026` (change it in `.env`).

## 3. AI setup (Gemini)
1. Create a free API key in Google AI Studio.
2. Open `.env`, put it after `AI_API_KEY=`, save, restart the server.
3. If the model name is rejected, set `AI_MODEL` in `.env` to a current Gemini model name.
Teachers: open a section, press **AI summary + quiz** on a lesson. Students: use the chatbot.
The key is only read on the server. Other AI companies: edit only `ai_assistant/providers.py`.

## 4. Change the name
Edit `SITE_NAME` and `SITE_TAGLINE` in `.env`, restart. The logo and every page update.

## 5. Security rules built in
- Students and teachers sign up on `/signup/`; every new account waits for **admin approval**.
- Teachers also need the **teacher registration code**.
- Each page checks the role (a student opening `/teach/` gets 403). Teachers can edit only their own sections' lessons in Wagtail.
- Quiz scores are re-calculated on the server. Offline items cannot be saved twice.

## 6. Demo script (presentation)
1. `/signup/` as a new student, shows "waiting for approval". Log in as **admin**, Approvals, approve.
2. Admin dashboard: charts, monitor a student, a teacher, a section.
3. Log in as **teacher1**: open a section, **Add lesson**, build a lesson with text + slides + video in Wagtail, publish.
4. Press **AI summary + quiz** on the lesson. Open the **AI Assistant**.
5. Log in as **student**: subject page, press **Save for offline use**, ask the chatbot a question.
6. Turn Wi-Fi off. Open the lesson, take the quiz, submit an assignment, then turn Wi-Fi on and watch it sync.
7. Teacher: take **attendance offline**, reconnect, it syncs.

## 7. Where things are
| Path | Purpose |
|---|---|
| `accounts/models.py` | User (role, approval status) |
| `core/models.py` | Departments, Programs, Terms, Subjects, Sections (Offering), Enrollment, Wagtail lesson pages (StreamField), Quiz, Assignment, Attendance, Announcements |
| `core/cms.py` + `core/signals.py` | Creates each section's Wagtail page and gives only its teacher edit rights |
| `core/views/` | `student.py`, `teacher.py`, `adminp.py`, `auth.py`, `api.py` (offline sync) |
| `ai_assistant/` | Separate AI module: providers, chatbot, summary + quiz |
| `templates/` | All pages. `core/blocks/` = how Wagtail blocks (video, slides...) look |
| `core/static/js/` | `sw.js` (service worker), `offline.js` (queue + sync), `chat.js`, `app.js` |
| `core/tests.py` | 29 automated tests: `python manage.py test` |

## 8. Known limits (good "Future Work" points)
- Offline submissions are text only. Big videos and YouTube need internet; small clips can be saved.
- The AI chatbot needs internet (summaries and quizzes are saved, so they work offline).
- Content must be saved offline while the student is online.
