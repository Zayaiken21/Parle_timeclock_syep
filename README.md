# Parlé NY TimeClock — Supabase + Streamlit

A clean long-term clock-in system for Parlé NY staff. Staff create an account once, clock in/out in Eastern Time, add regular or extended breaks, and admin can review 100+ people by week/month.

## Main Features

- Staff account creation with first name, last name, phone number, and PIN
- Staff login with full name + PIN
- PIN reset with first name + last name + phone number
- Clock in / clock out in Eastern Time
- Monday–Sunday weekly tracking
- Regular breaks
- Extended break dropdown for breaks longer than 15 minutes or leaving workspace
- 30-minute required break adjustment after a 5-hour shift
- Admin login for tracking everyone
- Staff profile dashboard
- Weekly timesheet dashboard
- CSV export
- Long-term Supabase storage
- Mobile-friendly CSS styling

## Important Policy Rule

The app uses this internal rule:

- If a shift reaches **5 hours**, the staff member needs **30 minutes** of break time.
- If they recorded fewer than 30 break minutes, the system adds a **required break adjustment** in the report.
- This is an internal tracking rule, not legal advice.

## Files

```text
streamlit_app.py
requirements.txt
supabase_schema.sql
config/app_config.json
.streamlit/secrets.toml.example
```

## Supabase Setup

1. Create a Supabase project.
2. Go to **SQL Editor**.
3. Paste everything from `supabase_schema.sql`.
4. Click **Run**.
5. Go to **Project Settings → API**.
6. Copy:
   - Project URL
   - Service role key

## Streamlit Secrets

Create `.streamlit/secrets.toml` locally or add these in Streamlit Cloud secrets:

```toml
SUPABASE_URL="https://YOUR-PROJECT.supabase.co"
SUPABASE_SERVICE_ROLE_KEY="YOUR-SERVICE-ROLE-KEY"
ADMIN_USERNAME="parle_admin"
ADMIN_PASSWORD="change-this-password"
```

## Local Run

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Admin Login

Use the username and password set in Streamlit secrets:

```text
ADMIN_USERNAME
ADMIN_PASSWORD
```

Change the admin password before sharing the app.

## Staff Workflow

1. Staff creates account once.
2. Staff enters first name, last name, phone number, and PIN.
3. Staff clocks in.
4. Staff starts/ends regular or extended breaks.
5. Staff clocks out.
6. App calculates weekly hours Monday–Sunday EST.

## Admin Workflow

1. Admin logs in.
2. Admin selects a week starting Monday.
3. Admin views:
   - staff profiles
   - open shifts
   - weekly timesheets
   - break review
   - policy review flags
4. Admin downloads CSV for records.

## Notes for Deployment

For Streamlit Cloud:

1. Upload these files to GitHub.
2. Create Streamlit app from the GitHub repo.
3. Add secrets in Streamlit Cloud.
4. Run Supabase SQL schema.
5. Launch.

For Render:

Use start command:

```bash
streamlit run streamlit_app.py --server.port $PORT --server.address 0.0.0.0
```

## Privacy Note

The app stores names, phone numbers, PIN hashes, clock-in/out records, and break records. Keep the Supabase service role key private and only give admin login to trusted managers.

## Local Windows fix: StreamlitSecretNotFoundError

This package now safely handles missing secrets, so the app will show the setup screen instead of crashing.

For a real Supabase connection, create this folder inside your project root:

```text
.streamlit
```

Then create this file:

```text
.streamlit/secrets.toml
```

Paste this and replace the Supabase values:

```toml
SUPABASE_URL="https://YOUR-PROJECT.supabase.co"
SUPABASE_SERVICE_ROLE_KEY="YOUR-SERVICE-ROLE-KEY"
ADMIN_USERNAME="parle_admin"
ADMIN_PASSWORD="change-this-password"
```

Restart Streamlit after saving:

```bash
streamlit run streamlit_app.py
```

Do not commit `secrets.toml` to GitHub.
