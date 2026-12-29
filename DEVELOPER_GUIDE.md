# Exam Portal: Developer Guide

This guide has two parts: **how to deploy the project** and **how it works inside**.
Never write real passwords, keys or the database address in this file, because it may end up on GitHub.

- [1. Overview](#1-overview)
- [2. Deploy a code change to the current site](#2-deploy-a-code-change-to-the-current-site)
- [3. Deploy everything from scratch](#3-deploy-everything-from-scratch)
- [4. Environment variables](#4-environment-variables)
- [5. Run it on your own computer](#5-run-it-on-your-own-computer)
- [6. How the site works](#6-how-the-site-works)
- [7. Where data is stored](#7-where-data-is-stored)
- [8. How messages are sent](#8-how-messages-are-sent)
- [9. Troubleshooting](#9-troubleshooting)
- [10. Known limits](#10-known-limits)

---

## 1. Overview

```mermaid
flowchart LR
    B[Browser<br/>React app] -->|loads pages| W[examportal-web<br/>Render static site]
    B -->|JSON over HTTPS| A[examportal-api<br/>FastAPI on Render]
    A -->|SQL| N[(Neon<br/>PostgreSQL)]
    A -->|OTP emails| E[Brevo]
    A -->|AI questions| G[Google Gemini]
    A -->|runs student code| J[Judge0]
```

| Part | Technology | Hosted on | Folder |
|---|---|---|---|
| Website | React 18, Vite, Bootstrap 5 | Render static site `examportal-web` | `frontend/` |
| API | Python 3.12, FastAPI, SQLAlchemy | Render web service `examportal-api` | `backend/` |
| Database | PostgreSQL | Neon | tables in `backend/app/models/` |
| Render settings | Blueprint | Render | `render.yaml` |

The browser never talks to the database, Brevo, Gemini or Judge0. Only the API does, so their keys stay on the server.

| | Address |
|---|---|
| Live site | https://examportal-web.onrender.com |
| Live API | https://examportal-api-dxtv.onrender.com |
| List of all API endpoints | https://examportal-api-dxtv.onrender.com/docs |

---

## 2. Deploy a code change to the current site

Use this when the site already exists and you only changed code.

1. Run the tests:

   ```powershell
   cd backend
   venv\Scripts\python.exe -m pytest -q
   ```

2. Check that the website builds:

   ```powershell
   cd frontend
   npm run build
   ```

3. Commit and push to the branch Render uses, which is `deploy/render-setup`:

   ```powershell
   git status
   git add <the files you changed>
   git commit -m "Describe the change"
   git push origin deploy/render-setup
   ```

   Name the files instead of using `git add .`, because the question CSV files contain answers and must not be pushed.

4. In the Render dashboard, open **examportal-api** and choose **Manual Deploy > Deploy latest commit**. Wait until it says **Live**.
5. Do the same for **examportal-web**.
6. Open the site and test your change.

**Pushing alone does not update the site.** Automatic deploys are switched off (`autoDeployTrigger: "off"` in `render.yaml`), so an exam can't be interrupted by a push.

**Backend first, then frontend**, because a new page may need a new API endpoint. If you changed only one of them, deploy only that one.

**Don't deploy the backend during an exam.** It restarts the server.

**To undo a bad deploy:** open the service in Render, find the last good deploy in the deploy list, and choose **Rollback**. This restores the code only, not the data.

To deploy from `main` instead, change the branch in each service's **Settings** in Render.

---

## 3. Deploy everything from scratch

Use this for a new Render account, or a second copy of the site.

### Step 1: Push the code to GitHub

1. For a new site, choose your own admin email. It is written in the code, in `seed_admin_account()` in `backend/app/services/role_service.py` (`admin_email = ...`). Use an inbox you can open, because password resets go there.
2. For a new repository, create an empty one on GitHub, then:

   ```powershell
   git remote set-url origin https://github.com/YOUR_NAME/YOUR_REPO.git
   git push -u origin main
   ```

3. Check on GitHub that no `.env` file was uploaded. `.gitignore` already excludes them.

### Step 2: Create the database on Neon

1. Sign in at https://neon.com and create a project. Pick a region close to the Render region you will use.
2. Open **Connect** and copy the connection string. It looks like this:

   ```
   postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require
   ```

3. Keep it private. It becomes `DATABASE_URL` in step 4.

You don't create any tables. The API creates them when it first starts.

**To keep the existing data**, skip this step and use the current Neon connection string. A new Neon project starts empty.

### Step 3: Get the other keys

| Service | What to do | You get |
|---|---|---|
| Brevo (https://www.brevo.com) | Verify a sender address, then create an **API key** (not an SMTP key) | `BREVO_API_KEY`, `SMTP_FROM_EMAIL` |
| Google AI Studio (https://aistudio.google.com/apikey) | Create an API key | `GEMINI_API_KEY` |
| Judge0 | Nothing. The public server needs no key | |

Without Brevo, nobody can sign up or reset a password. Without Gemini, only "Generate with AI" stops working.

### Step 4: Create both services on Render

1. Sign in at https://render.com and connect your GitHub account.
2. Choose **New > Blueprint**, pick the repository and the branch. Render reads `render.yaml` and lists `examportal-api` and `examportal-web`.
3. Fill in the values it asks for:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | Neon connection string |
   | `ADMIN_PASSWORD` | First admin password, at least 12 characters |
   | `FRONTEND_ORIGINS` | `https://examportal-web.onrender.com` (your best guess for now) |
   | `BREVO_API_KEY` | Key from Brevo |
   | `SMTP_FROM_EMAIL` | The sender address you verified in Brevo |
   | `GEMINI_API_KEY` | Key from Google AI Studio |
   | `VITE_API_BASE_URL` | `https://examportal-api.onrender.com` (your best guess for now) |

   `JWT_SECRET_KEY` is created by Render.
4. Apply the blueprint and wait for both services. If one doesn't start building, use **Manual Deploy**.

### Step 5: Connect the two services

Render adds extra letters to an address that is already taken, such as `examportal-api-dxtv`. So check the real ones:

1. Copy the real address of each service from the top of its page in Render.
2. In **examportal-api > Environment**, set `FRONTEND_ORIGINS` to the real **website** address.
3. In **examportal-web > Environment**, set `VITE_API_BASE_URL` to the real **API** address, with no `/` at the end.
4. Deploy both again. The website really needs this, because Vite writes the API address into the files **while building**.

### Step 6: Check that it works

1. Open the API address. You should see `"status":"online"`.
2. Sign in on the website with the admin email and `ADMIN_PASSWORD`.
3. Change the password under **Profile > Change Password**. After this, `ADMIN_PASSWORD` in Render no longer opens the account, but the variable must stay.
4. Create an examiner account from the admin pages.
5. Sign up as a student with a real email address. This tests Brevo.
6. Add questions, create an exam with a camera, take it as the student and look at the result.

---

## 4. Environment variables

They are set in Render under **Environment**. Locally they come from `backend/.env` and `frontend/.env`. All backend settings and defaults are in `backend/app/core/config.py`.

**Backend**

| Variable | Needed | Purpose |
|---|---|---|
| `ENVIRONMENT` | Yes | `production` on Render. The API then refuses to start with unsafe settings |
| `DATABASE_URL` | Yes | Neon connection string |
| `JWT_SECRET_KEY` | Yes | Signs login tokens, at least 32 characters. Changing it signs everyone out |
| `ADMIN_PASSWORD` | Yes | Used **only** when the admin account is first created |
| `FRONTEND_ORIGINS` | Yes | Website address allowed to call the API. Separate several with commas |
| `BREVO_API_KEY` | For email | Sends OTP emails |
| `SMTP_FROM_EMAIL` | For email | Verified sender address |
| `GEMINI_API_KEY` | For AI | Generates questions |
| `GEMINI_MODEL` | No | Overrides the default model in `config.py` |
| `EXECUTION_PROVIDER`, `JUDGE0_BASE_URL` | Yes | Set in `render.yaml` |
| `PYTHON_VERSION` | Yes | Set in `render.yaml` |

Optional limits you can also set: `ACCESS_TOKEN_EXPIRE_MINUTES` (30), `REFRESH_TOKEN_EXPIRE_DAYS` (7), `SESSION_IDLE_TIMEOUT_MINUTES` (30), `OTP_EXPIRE_MINUTES` (10), `OTP_MAX_REQUESTS` (3), `OTP_BLOCK_MINUTES` (60), `CAMERA_MAX_WARNINGS` (3), `CAMERA_PHOTO_RETENTION_DAYS` (30), `ACTIVITY_LOG_RETENTION_DAYS` (60).

**Frontend**

| Variable | Needed | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | Yes | API address. Rebuild after changing it. Never put a secret in a `VITE_` variable, because visitors can read it |

---

## 5. Run it on your own computer

You need Python 3.12, Node.js and PostgreSQL.

1. Create an empty PostgreSQL database called `exam_portal_db`.
2. Start the API:

   ```powershell
   cd backend
   python -m venv venv
   venv\Scripts\pip install -r requirements.txt
   copy .env.example .env
   venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

   Before the last command, open `.env` and fill in `DATABASE_URL`, `ADMIN_PASSWORD` and `JWT_SECRET_KEY`. Use a local database, not the live Neon one.

3. Start the website in a second terminal:

   ```powershell
   cd frontend
   npm install
   copy .env.example .env
   npm run dev
   ```

4. Open http://localhost:3000.

The tests use a temporary in-memory database, so they never touch your data.

`backend/seed_postgres_data.py` **deletes everything** in the database and adds demo data. It refuses to run when `ENVIRONMENT` is `production`, but it would wipe the live data if your local `.env` pointed at Neon.

---

## 6. How the site works

### 6.1 Backend structure

```
request -> routers/   address, permission check, input check
        -> services/  the actual rules
        -> models/    database tables
```

| Folder in `backend/app/` | Contents |
|---|---|
| `main.py` | Startup, background task, CORS, list of routers |
| `routers/` | API endpoints |
| `services/` | Logic: exams, scoring, camera, email, AI |
| `models/` | One class per table |
| `schemas/` | Shape and checks of request and response data |
| `core/` | Settings, tokens, passwords, permission checks |
| `db/` | Connection, and columns added later (`migrations.py`) |

### 6.2 What happens when the API starts

1. Settings are checked. In production, unsafe ones stop the start with a clear message in the log.
2. Missing **tables** are created (`create_all`).
3. Missing **columns** listed in `db/migrations.py` are added.
4. The three roles and the admin account are created if they don't exist.
5. A background task starts. Every 30 seconds it submits exams whose time is over and deletes old photos and logs.

**Adding a column to an existing table:** put it in the model **and** in `ADDED_COLUMNS` in `db/migrations.py`. `create_all` only creates whole tables, so without the second step the live site fails.

### 6.3 Frontend structure

| Folder in `frontend/src/` | Contents |
|---|---|
| `routes/AppRoutes.jsx` | All pages and which role may open them |
| `pages/` | Pages by role: `admin`, `examiner`, `student`, `exam`, `auth` |
| `components/` | Reusable parts |
| `api/` | Functions that call the API. `axiosInstance.js` adds the token |
| `context/` | Shared state such as the signed-in user |
| `hooks/` | Camera monitoring, anti-cheating, timers |

Hiding a page in the frontend is only for convenience. The real protection is `require_role(...)` in the backend.

### 6.4 Roles

| Role | How the account is made | Can do |
|---|---|---|
| Admin | Created at first start | Everything, including users, saved photos and bulk question deletion |
| Examiner | Created by an admin | Exams, questions, monitoring, results, notifications |
| Student | Signs up with an email OTP | Takes exams, sees own results |

Exams are shared: every examiner and admin sees all of them. Examiners can't see admin activity in the logs.

### 6.5 Sign-in

1. The website sends the email and password to `POST /auth/login`.
2. The API compares the password with its **bcrypt hash**. The real password is never stored.
3. It saves a row in `login_sessions` and returns two tokens:

   | Token | Lasts | Kept in the browser |
   |---|---|---|
   | Access token | 30 minutes | Memory only |
   | Refresh token | 7 days | `localStorage` |

4. Every request carries the access token. When it expires, `axiosInstance.js` gets a new one from `/auth/refresh` and repeats the request.
5. After 30 minutes without mouse or keyboard activity, the user is signed out.

Signing out closes the session in the database, so its tokens stop working at once. Resetting a password by OTP closes **all** sessions of that user. Changing it under **Profile** does not.

### 6.6 Creating an exam

1. The examiner fills in the exam form. Questions come from the question bank at random, or from Gemini.
2. For AI questions, the API asks Gemini for drafts. **Nothing is saved until the examiner approves them.**
3. The exam goes into `exams` and `exam_settings`, and its questions into `exam_questions`.
4. With "assign all students" on, each student who is active at that moment gets a row in `exam_assignments`.

Times are stored in UTC and shown in the visitor's own time zone.

### 6.7 Taking an exam

1. **Start:** the API checks that the exam is published, the student is assigned, and the test window is open. It then creates one row in `exam_attempts`. A student has one attempt per exam.
2. **Timer:** the browser shows the countdown, but the server decides, based on `started_at`. Refreshing the page doesn't give extra time.
3. **Multiple-choice answers** are saved to `attempt_answers` on every click.
4. **Code** goes to Judge0 through the API, which compares the output with the test cases. It is stored and marked only when the student submits that question.
5. **Tab switches:** leaving the tab, window or full screen counts as a violation. The third one submits the exam.
6. **End:** the student submits, the time runs out, or a limit is reached. If the browser is closed, the background task submits the exam.
7. **Marking** happens at once in `result_service.py`. Wrong choices lose marks by the negative marking ratio, and coding marks follow the test cases passed. The result goes into `results`.
8. **Ranking** order: higher score, then earlier submission, then less time taken.

### 6.8 Camera monitoring

It only runs when the exam has the camera switched on.

1. Google MediaPipe counts faces **in the student's browser**, once per second. The video itself is never uploaded.
2. About every 10 seconds, a small photo (320 pixels wide) goes to the API for the live monitoring page, which refreshes every 10 seconds.
3. No face, or the camera off, for 5 seconds gives a warning, and another follows every 15 seconds while it continues. The server counts them, and the third submits the exam.
4. Several faces create an alert for the examiner, but don't count towards the limit.

| Photo | Stored in | Deleted |
|---|---|---|
| Latest live photo | API server memory | When the exam ends or the server restarts |
| Warning or alert photo | Database, `camera_alerts` | After 30 days, or by an admin |

---

## 7. Where data is stored

All permanent data is in **PostgreSQL on Neon**. Render stores no data: its disk is emptied on every deploy, so never save uploads to files there.

| Data | Tables |
|---|---|
| Accounts and roles | `users`, `roles`, `user_roles` |
| Sign-ins | `login_sessions` |
| OTP codes (hashed) | `signup_otps`, `password_reset_otps` |
| Questions | `questions`, `question_categories`, `mcq_options`, `coding_questions`, `coding_test_cases` |
| Exams | `exams`, `exam_settings`, `exam_questions`, `exam_assignments` |
| Exam attempts | `exam_attempts`, `attempt_answers`, `coding_submissions`, `execution_results` |
| Results | `results`, `rankings` |
| Camera | `camera_sessions`, `camera_alerts` (photos included) |
| Logs | `activity_logs` (kept 60 days), `tab_switch_logs`, `security_events` |
| Messages | `notifications` |

An exam's instructions are stored inside `exams.description`, after an `[INSTRUCTIONS]` marker. `exam_service.py` splits the two.

**To look at the data:** open your project in the Neon console and use **Tables** or the **SQL Editor**. Changes there affect the live site immediately. For example:

```sql
SELECT id, email, role, is_active FROM users ORDER BY id;
```

**Backup:** with the PostgreSQL tools installed, run this and keep the file private:

```powershell
pg_dump "YOUR_NEON_CONNECTION_STRING" -Fc -f examportal.dump
```

**Restore into a new, empty Neon database:**

```powershell
pg_restore --no-owner -d "NEW_NEON_CONNECTION_STRING" examportal.dump
```

Do the restore before the API first starts on the new database, otherwise the tables already exist.

---

## 8. How messages are sent

There are two separate systems.

### 8.1 Emails (OTP codes only)

Used for signing up and for "Forgot password". The code is in `auth_service.py` and `email_service.py`.

1. The user enters an email address. For a password reset, the account must exist.
2. The API creates a random 6-digit code and stores only its **hash**.
3. It sends the email with an HTTPS request to Brevo's API.
4. The user types the code, and the API compares it with the hash.

| Rule | Value |
|---|---|
| Code is valid for | 10 minutes |
| Wrong guesses allowed | 3 |
| Wait before asking again | 60 seconds |
| Codes per email address | 3, then blocked for 1 hour |

Why Brevo's API and not SMTP: Render's free plan blocks the SMTP ports. If `BREVO_API_KEY` is empty, the code falls back to SMTP, which is only useful locally.

### 8.2 Notifications inside the site (the bell)

These are rows in the `notifications` table, **not emails**. The website asks for the unread count every 60 seconds, so a new message can take up to a minute to appear.

| Sent when | To |
|---|---|
| An examiner or admin sends an announcement | All students |
| An exam is submitted because time ran out | That student |
| A result is ready | That student |
| Rankings are calculated | Ranked students |
| 3 failed sign-ins within 15 minutes | The account owner |

To also send notifications by email later, add a provider class to `NotificationDispatcher` in `notification_service.py`.

---

## 9. Troubleshooting

Start with the service's **Logs** page in Render.

| Problem | Likely cause and fix |
|---|---|
| API won't start: "Unsafe production settings" | The message names the variable that is missing or too weak |
| Website loads, but sign-in fails with a CORS or network error | `FRONTEND_ORIGINS` or `VITE_API_BASE_URL` is wrong. Fix it and redeploy. After changing `VITE_API_BASE_URL`, rebuild the website |
| First page takes about a minute | The free API was asleep. This is normal |
| OTP email doesn't arrive | Check the spam folder, then the log for "Brevo rejected the email". Usual causes: sender not verified, wrong key, or daily limit reached |
| "column ... does not exist" | A new column is missing from `ADDED_COLUMNS` in `db/migrations.py` |
| AI: "free AI limit is reached" | Wait, or try again tomorrow |
| "The code runner is temporarily unavailable" | Judge0 is down or busy. No marks are lost. Try again |
| Student sees "You are not assigned to this exam" | The student signed up after the exam was made. Open the exam's edit form and save it with "assign all students" on |
| Changed `ADMIN_PASSWORD`, but the sign-in is the same | That is how it works. Change it under **Profile**, or use **Forgot password?** |
| Database can't be reached | Check in Neon whether the project is suspended because its monthly hours are used up |

---

## 10. Known limits

**Free plans** (checked in December 2026; they can change)

| Service | Limit | Effect |
|---|---|---|
| Render | API sleeps after 15 minutes without visitors | Slow first page. Exams can't be auto-submitted while it sleeps; this happens after it wakes up |
| Render | 750 free hours per month per workspace | Enough for one API running all month |
| Neon | 100 compute hours per month and 1 GB per project | About 400 hours at the smallest size. The background task uses the database every 30 seconds, so Neon stays awake whenever the API is awake. Don't use a "keep awake" service all month |
| Brevo | 300 emails per day | About 300 sign-ups and resets together |
| Gemini, Judge0 | Free limits vary | AI or code running may pause |

Sources: [Render](https://render.com/docs/free), [Neon](https://neon.com/docs/introduction/plans), [Brevo](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan).

**In the project itself**

- **Run the API as one process.** Live photos are kept in memory, so with several workers the monitoring page would miss some of them.
- **Code that isn't submitted is lost.** If time runs out before the student submits a coding question, their typed code is neither saved nor marked.
- **A failed answer save isn't shown.** The exam page says "saved" even when the request failed, for example without internet.
- **Tab-switch violations are counted in the browser**, so refreshing the page resets the count. Camera warnings are counted on the server and don't reset.
- **Exam category and the "instant result" switch** are shown in the exam form but not saved.
- **`tab_switch_logs` and `security_events`** are never deleted automatically.
