from __future__ import annotations

import os
import re
import json
import socket
from urllib.parse import urlparse
import bcrypt
from dataclasses import dataclass
from datetime import datetime, date, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from supabase import create_client, Client

# ------------------------------------------------------------
# Parlé NY TimeClock — Supabase + Streamlit
# ------------------------------------------------------------
# Purpose:
# - Staff account creation with full name + phone + PIN
# - Clock in / clock out in Eastern Time
# - Regular and extended breaks
# - Required 30-minute break adjustment after 5 hours worked
# - Admin dashboard for 100+ people across weeks and months
# ------------------------------------------------------------

APP_NAME = "Parlé NY TimeClock"
EST = ZoneInfo("America/New_York")
UTC = timezone.utc
REQUIRED_BREAK_AFTER_MINUTES = 5 * 60
REQUIRED_BREAK_MINUTES = 30
EXTENDED_BREAK_THRESHOLD_MINUTES = 15

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🕒",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CSS = """
<style>
:root{
  --ink:#151016; --ink2:#2b202c; --paper:#f7f1e8; --card:#fffaf3;
  --muted:#746a61; --line:rgba(21,16,22,.12); --accent:#e23b1e;
  --accent2:#b82b12; --gold:#c18a2b; --green:#116f3d; --red:#a92316;
  --blue:#145B8F; --shadow:0 18px 45px -28px rgba(21,16,22,.55);
}
html, body, [class*="css"] {font-family: Inter, system-ui, -apple-system, Segoe UI, sans-serif;}
.stApp{background:radial-gradient(circle at top left, rgba(226,59,30,.10), transparent 34%), var(--paper); color:var(--ink);}
.block-container{padding-top:1.2rem; padding-bottom:4rem; max-width:1280px;}
[data-testid="stSidebar"]{background:var(--ink); color:white;}
.parle-hero{
  background:linear-gradient(135deg,var(--ink),var(--ink2)); color:#fff; border-radius:28px;
  padding:28px 28px; box-shadow:var(--shadow); border:1px solid rgba(255,255,255,.09);
  margin-bottom:22px; position:relative; overflow:hidden;
}
.parle-hero:after{content:""; position:absolute; right:-80px; top:-80px; width:220px; height:220px; border-radius:50%; background:rgba(226,59,30,.25);}
.parle-kicker{font-size:.76rem; letter-spacing:.18em; text-transform:uppercase; color:#f0b577; font-weight:800; margin-bottom:6px;}
.parle-title{font-size:clamp(2rem,4vw,4.2rem); line-height:.95; font-weight:900; letter-spacing:-.04em; margin:0;}
.parle-title span{color:#ff583a;}
.parle-sub{max-width:760px; color:#eee0d4; font-size:1.05rem; margin-top:12px;}
.card{
  background:rgba(255,250,243,.9); border:1px solid var(--line); border-radius:22px; padding:20px;
  box-shadow:var(--shadow); margin-bottom:16px;
}
.metric-card{
  background:#fffaf3; border:1px solid var(--line); border-radius:18px; padding:16px 18px;
  box-shadow:0 14px 30px -26px rgba(21,16,22,.45); min-height:112px;
}
.metric-label{font-size:.78rem; color:var(--muted); text-transform:uppercase; letter-spacing:.12em; font-weight:800;}
.metric-value{font-size:2rem; font-weight:900; color:var(--ink); margin-top:4px;}
.metric-note{font-size:.85rem; color:var(--muted); margin-top:4px;}
.badge{display:inline-flex; align-items:center; gap:6px; padding:6px 10px; border-radius:999px; font-size:.78rem; font-weight:800; letter-spacing:.04em; text-transform:uppercase;}
.badge.green{background:rgba(17,111,61,.12); color:var(--green); border:1px solid rgba(17,111,61,.22);}
.badge.red{background:rgba(169,35,22,.12); color:var(--red); border:1px solid rgba(169,35,22,.22);}
.badge.gold{background:rgba(193,138,43,.16); color:#7b520f; border:1px solid rgba(193,138,43,.22);}
.badge.blue{background:rgba(20,91,143,.12); color:var(--blue); border:1px solid rgba(20,91,143,.22);}
hr{border:none; border-top:1px solid var(--line); margin:18px 0;}
.stButton > button{
  border-radius:999px !important; border:1px solid rgba(21,16,22,.12) !important; font-weight:800 !important;
  padding:.72rem 1rem !important; min-height:44px;
}
.stButton > button[kind="primary"]{background:var(--accent) !important; color:#fff !important; border-color:var(--accent) !important;}
.stTextInput input, .stNumberInput input, .stDateInput input, .stTimeInput input, .stSelectbox div[data-baseweb="select"]{
  border-radius:14px !important;
}
.small{font-size:.9rem; color:var(--muted);}
.footer-note{font-size:.82rem; color:var(--muted); text-align:center; margin-top:28px;}
.table-wrap{border:1px solid var(--line); border-radius:18px; overflow:hidden; background:#fff;}
.warning-box{background:#fff5e6; border:1px solid rgba(193,138,43,.3); border-radius:18px; padding:14px 16px; color:#644209;}
.success-box{background:#effaf3; border:1px solid rgba(17,111,61,.2); border-radius:18px; padding:14px 16px; color:#0f5b32;}
.error-box{background:#fff0ed; border:1px solid rgba(169,35,22,.2); border-radius:18px; padding:14px 16px; color:#8c1b12;}
@media(max-width:700px){
  .block-container{padding-left:1rem; padding-right:1rem;}
  .parle-hero{padding:22px 20px; border-radius:22px;}
  .metric-value{font-size:1.55rem;}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def now_utc() -> datetime:
    return datetime.now(UTC)


def now_est() -> datetime:
    return now_utc().astimezone(EST)


def to_est(dt: Optional[datetime | str]) -> Optional[datetime]:
    if dt is None:
        return None
    if isinstance(dt, str):
        raw = dt.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
        dt = parsed
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(EST)


def iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=EST)
    return dt.astimezone(UTC).isoformat()


def full_name(first: str, last: str) -> str:
    return f"{first.strip()} {last.strip()}".strip()


def normalize_name(first: str, last: str) -> str:
    return re.sub(r"\s+", " ", full_name(first, last).lower()).strip()


def phone_digits(phone: str) -> str:
    return re.sub(r"\D+", "", phone or "")


def hash_secret(secret: str) -> str:
    return bcrypt.hashpw(secret.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_secret(secret: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(secret.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def monday_for(d: date) -> date:
    return d - timedelta(days=d.weekday())


def fmt_dt(dt: Optional[datetime | str]) -> str:
    x = to_est(dt)
    if not x:
        return "—"
    return x.strftime("%a, %b %-d · %-I:%M %p EST") if os.name != "nt" else x.strftime("%a, %b %#d · %#I:%M %p EST")


def fmt_time(dt: Optional[datetime | str]) -> str:
    x = to_est(dt)
    if not x:
        return "—"
    return x.strftime("%-I:%M %p") if os.name != "nt" else x.strftime("%#I:%M %p")


def minutes_between(start: Any, end: Any) -> int:
    s = to_est(start)
    e = to_est(end) if end else now_est()
    if not s or not e:
        return 0
    return max(0, int((e - s).total_seconds() // 60))


def h_m(minutes: int) -> str:
    minutes = int(max(0, minutes or 0))
    h = minutes // 60
    m = minutes % 60
    if h and m:
        return f"{h}h {m}m"
    if h:
        return f"{h}h"
    return f"{m}m"


def moneyless_hours(minutes: int) -> float:
    return round((minutes or 0) / 60, 2)


def load_config() -> dict:
    default = {
        "organization_name": "Parlé NY",
        "timezone": "America/New_York",
        "required_break_after_hours": 5,
        "required_break_minutes": 30,
        "extended_break_threshold_minutes": 15,
    }
    path = os.path.join(os.path.dirname(__file__), "config", "app_config.json")
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            default.update(data)
    except Exception:
        pass
    return default

CONFIG = load_config()

# ------------------------------------------------------------
# Supabase
# ------------------------------------------------------------

def get_setting(name: str, default: str = "") -> str:
    """Read config from environment first, then Streamlit secrets.

    This avoids StreamlitSecretNotFoundError on a fresh local install where
    .streamlit/secrets.toml has not been created yet.
    """
    env_value = os.getenv(name, "")
    if env_value:
        return env_value.strip()

    try:
        value = st.secrets[name]
        return str(value).strip() if value is not None else default
    except Exception:
        return default


def validate_supabase_settings() -> Tuple[bool, str, str, str]:
    """Validate Supabase settings before attempting any network call.

    This prevents confusing DNS errors like getaddrinfo failed when the URL
    is still a placeholder or has a typo.
    """
    url = get_setting("SUPABASE_URL")
    key = get_setting("SUPABASE_SERVICE_ROLE_KEY")

    if not url or not key:
        return False, "Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY.", url, key

    bad_markers = ["YOUR-PROJECT", "YOUR_PROJECT", "YOUR-SERVICE", "YOUR_SERVICE", "example", "change-this", "[", "]", " "]
    if any(marker.lower() in f"{url} {key}".lower() for marker in bad_markers):
        return False, "Your Supabase settings still contain placeholder text. Copy the real Project URL and service_role key from Supabase.", url, key

    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return False, "SUPABASE_URL must look like https://your-project-ref.supabase.co", url, key

    if not parsed.netloc.endswith(".supabase.co"):
        return False, "SUPABASE_URL does not look like a Supabase Project URL. It should end with .supabase.co", url, key

    if len(key) < 40:
        return False, "SUPABASE_SERVICE_ROLE_KEY looks too short. Copy the service_role key, not the anon key label or placeholder.", url, key

    return True, "Settings look valid.", url, key


@st.cache_resource(show_spinner=False)
def get_supabase() -> Optional[Client]:
    valid, _msg, url, key = validate_supabase_settings()
    if not valid:
        return None
    return create_client(url, key)


def db() -> Client:
    client = get_supabase()
    if client is None:
        st.error("Supabase is not connected yet. Add SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to Streamlit secrets.")
        st.stop()
    return client


def safe_execute(label: str, fn):
    try:
        return fn()
    except Exception as e:
        st.error(f"{label} failed: {e}")
        return None


def check_db_ready() -> Tuple[bool, str]:
    valid, msg, url, _key = validate_supabase_settings()
    if not valid:
        return False, msg

    client = get_supabase()
    if client is None:
        return False, msg

    try:
        client.table("staff_profiles").select("id").limit(1).execute()
        client.table("time_entries").select("id").limit(1).execute()
        client.table("break_entries").select("id").limit(1).execute()
        return True, "Connected"
    except Exception as e:
        error_text = str(e)
        if "getaddrinfo" in error_text or isinstance(e, socket.gaierror):
            return False, f"Supabase URL cannot be reached: {url}. Check for typos in the project ref before .supabase.co, then restart Streamlit."
        if "relation" in error_text and "does not exist" in error_text:
            return False, "Supabase connected, but the database tables are missing. Run supabase_schema.sql in Supabase SQL Editor once."
        return False, error_text

# ------------------------------------------------------------
# Data Access
# ------------------------------------------------------------

def find_staff_by_name(first: str, last: str) -> List[dict]:
    nm = normalize_name(first, last)
    res = db().table("staff_profiles").select("*").eq("normalized_name", nm).eq("active", True).execute()
    return res.data or []


def find_staff_by_name_phone(first: str, last: str, phone: str) -> Optional[dict]:
    nm = normalize_name(first, last)
    pdig = phone_digits(phone)
    res = db().table("staff_profiles").select("*").eq("normalized_name", nm).eq("phone_digits", pdig).eq("active", True).limit(1).execute()
    data = res.data or []
    return data[0] if data else None


def get_staff(staff_id: str) -> Optional[dict]:
    res = db().table("staff_profiles").select("*").eq("id", staff_id).limit(1).execute()
    data = res.data or []
    return data[0] if data else None


def create_staff(first: str, last: str, phone: str, pin: str) -> Optional[dict]:
    first = first.strip().title()
    last = last.strip().title()
    pdig = phone_digits(phone)
    if len(pdig) < 10:
        st.error("Please enter a valid phone number with area code.")
        return None
    if len(pin) < 4:
        st.error("PIN must be at least 4 digits.")
        return None
    existing = find_staff_by_name_phone(first, last, phone)
    if existing:
        st.warning("An account already exists for this name and phone. Use Login or Reset PIN.")
        return existing
    payload = {
        "first_name": first,
        "last_name": last,
        "full_name": full_name(first, last),
        "normalized_name": normalize_name(first, last),
        "phone": phone.strip(),
        "phone_digits": pdig,
        "pin_hash": hash_secret(pin),
        "role": "worker",
        "active": True,
        "created_at": iso_utc(now_utc()),
        "updated_at": iso_utc(now_utc()),
    }
    res = db().table("staff_profiles").insert(payload).execute()
    data = res.data or []
    return data[0] if data else None


def update_staff_pin(staff_id: str, new_pin: str) -> bool:
    if len(new_pin) < 4:
        st.error("PIN must be at least 4 digits.")
        return False
    db().table("staff_profiles").update({"pin_hash": hash_secret(new_pin), "updated_at": iso_utc(now_utc())}).eq("id", staff_id).execute()
    log_event(staff_id, "pin_reset", "Worker PIN reset through name + phone recovery.")
    return True


def active_shift(staff_id: str) -> Optional[dict]:
    res = db().table("time_entries").select("*").eq("staff_id", staff_id).eq("status", "active").order("clock_in", desc=True).limit(1).execute()
    data = res.data or []
    return data[0] if data else None


def active_break(entry_id: str) -> Optional[dict]:
    res = db().table("break_entries").select("*").eq("time_entry_id", entry_id).is_("ended_at", "null").order("started_at", desc=True).limit(1).execute()
    data = res.data or []
    return data[0] if data else None


def get_breaks(entry_id: str) -> List[dict]:
    res = db().table("break_entries").select("*").eq("time_entry_id", entry_id).order("started_at", desc=False).execute()
    return res.data or []


def get_week_entries(staff_id: str, week_start: date) -> List[dict]:
    week_end = week_start + timedelta(days=7)
    res = db().table("time_entries").select("*").eq("staff_id", staff_id).gte("work_date", str(week_start)).lt("work_date", str(week_end)).order("clock_in", desc=False).execute()
    return res.data or []


def get_entries_for_week(week_start: date, staff_id: Optional[str] = None) -> List[dict]:
    week_end = week_start + timedelta(days=7)
    query = db().table("time_entries").select("*, staff_profiles(full_name, phone, first_name, last_name)").gte("work_date", str(week_start)).lt("work_date", str(week_end)).order("clock_in", desc=False)
    if staff_id:
        query = query.eq("staff_id", staff_id)
    res = query.execute()
    return res.data or []


def all_staff(search: str = "") -> List[dict]:
    query = db().table("staff_profiles").select("*").order("full_name", desc=False)
    if search.strip():
        # Supabase ilike works for text only.
        query = query.ilike("full_name", f"%{search.strip()}%")
    res = query.execute()
    return res.data or []


def log_event(staff_id: Optional[str], event_type: str, note: str = ""):
    try:
        db().table("audit_logs").insert({
            "staff_id": staff_id,
            "event_type": event_type,
            "note": note,
            "created_at": iso_utc(now_utc()),
        }).execute()
    except Exception:
        # Audit logging should never block staff clocking in/out.
        pass

# ------------------------------------------------------------
# Time Calculations
# ------------------------------------------------------------

def summarize_entry(entry: dict, breaks: Optional[List[dict]] = None) -> dict:
    breaks = breaks if breaks is not None else get_breaks(entry["id"])
    gross = minutes_between(entry.get("clock_in"), entry.get("clock_out"))
    recorded_break = 0
    regular = 0
    extended = 0
    for br in breaks:
        dur = br.get("duration_minutes")
        if dur is None:
            dur = minutes_between(br.get("started_at"), br.get("ended_at"))
        dur = int(dur or 0)
        if br.get("break_type") == "extended":
            extended += dur
        elif br.get("break_type") == "regular":
            regular += dur
        recorded_break += dur
    required = REQUIRED_BREAK_MINUTES if gross >= REQUIRED_BREAK_AFTER_MINUTES else 0
    adjustment = max(0, required - recorded_break) if required else 0
    net = max(0, gross - recorded_break - adjustment)
    return {
        "gross_minutes": gross,
        "regular_break_minutes": regular,
        "extended_break_minutes": extended,
        "recorded_break_minutes": recorded_break,
        "required_break_minutes": required,
        "required_break_adjustment_minutes": adjustment,
        "net_minutes": net,
        "breaks_count": len(breaks),
        "policy_met": (required == 0 or recorded_break >= REQUIRED_BREAK_MINUTES),
    }


def entries_to_df(entries: List[dict]) -> pd.DataFrame:
    rows = []
    for e in entries:
        staff = e.get("staff_profiles") or {}
        breaks = get_breaks(e["id"])
        s = summarize_entry(e, breaks)
        rows.append({
            "Name": staff.get("full_name") or e.get("full_name") or "—",
            "Phone": staff.get("phone") or "—",
            "Date": e.get("work_date"),
            "Clock In": fmt_dt(e.get("clock_in")),
            "Clock Out": fmt_dt(e.get("clock_out")),
            "Status": e.get("status"),
            "Gross": h_m(s["gross_minutes"]),
            "Regular Break": h_m(s["regular_break_minutes"]),
            "Extended Break": h_m(s["extended_break_minutes"]),
            "Required Break Adjustment": h_m(s["required_break_adjustment_minutes"]),
            "Net Hours": moneyless_hours(s["net_minutes"]),
            "Policy Met": "Yes" if s["policy_met"] else "Needs review",
            "Notes": e.get("notes") or "",
        })
    return pd.DataFrame(rows)

# ------------------------------------------------------------
# UI Components
# ------------------------------------------------------------

def hero(title: str, subtitle: str, kicker: str = "Parlé NY"):
    st.markdown(f"""
    <div class="parle-hero">
      <div class="parle-kicker">{kicker}</div>
      <h1 class="parle-title">{title}</h1>
      <div class="parle-sub">{subtitle}</div>
    </div>
    """, unsafe_allow_html=True)


def metric(label: str, value: str, note: str = ""):
    st.markdown(f"""
    <div class="metric-card">
      <div class="metric-label">{label}</div>
      <div class="metric-value">{value}</div>
      <div class="metric-note">{note}</div>
    </div>
    """, unsafe_allow_html=True)


def badge(text: str, kind: str = "blue"):
    st.markdown(f'<span class="badge {kind}">{text}</span>', unsafe_allow_html=True)


def setup_screen():
    hero("TimeClock <span>Setup</span>", "Connect Supabase once, then run the SQL schema. If you see a URL/DNS error, the Project URL is still wrong or unreachable.", "First Run")
    ok, msg = check_db_ready()
    if ok:
        st.success("Supabase is connected and tables are ready.")
        if st.button("Continue to App", type="primary"):
            st.rerun()
    else:
        st.markdown(f"<div class='error-box'><b>Database not ready:</b><br>{msg}</div>", unsafe_allow_html=True)
        st.subheader("1. Fix your local secrets file")
        st.write("Create this exact file in your project folder:")
        st.code(r"C:\Users\Isaiah\PycharmProjects\Parle_timeclock_syep\.streamlit\secrets.toml", language="text")
        st.write("Paste your real Supabase values. Do not leave YOUR-PROJECT or YOUR-SERVICE-ROLE-KEY in the file.")
        st.code("""SUPABASE_URL="https://your-real-project-ref.supabase.co"
SUPABASE_SERVICE_ROLE_KEY="paste-your-real-service-role-key-here"
ADMIN_USERNAME="parle_admin"
ADMIN_PASSWORD="change-this-password""", language="toml")
        st.subheader("2. Where to find the correct Supabase values")
        st.markdown("""
        - Supabase → your project → **Project Settings** → **API**
        - Copy **Project URL** into `SUPABASE_URL`
        - Copy **service_role secret key** into `SUPABASE_SERVICE_ROLE_KEY`
        - Save the file, stop Streamlit, then run `streamlit run streamlit_app.py` again
        """)
        st.subheader("3. Run the SQL schema once")
        st.write("Open `supabase_schema.sql`, paste it into Supabase SQL Editor, and run it once. Then refresh this app.")
        if st.button("Clear cached connection and retry"):
            st.cache_resource.clear()
            st.rerun()


def login_screen():
    hero("Parlé NY <span>TimeClock</span>", "Staff can clock in, record breaks, and track Monday–Sunday EST. Admin can review everyone cleanly for weeks and months.", "Clock-In System")
    tabs = st.tabs(["Staff Login", "Create Staff Account", "Reset PIN", "Admin Login"])

    with tabs[0]:
        st.markdown("### Staff Login")
        c1, c2 = st.columns(2)
        with c1:
            first = st.text_input("First name", key="login_first")
        with c2:
            last = st.text_input("Last name", key="login_last")
        pin = st.text_input("PIN", type="password", key="login_pin")
        if st.button("Login as Staff", type="primary", use_container_width=True):
            matches = find_staff_by_name(first, last)
            if not matches:
                st.error("No active account found for that name. Create an account first or ask the admin.")
            elif len(matches) > 1:
                st.warning("More than one person has that name. Use Reset PIN with phone or ask admin to confirm your account.")
            else:
                staff = matches[0]
                if verify_secret(pin, staff.get("pin_hash", "")):
                    st.session_state["role"] = "staff"
                    st.session_state["staff_id"] = staff["id"]
                    st.session_state["staff_name"] = staff["full_name"]
                    log_event(staff["id"], "login", "Staff logged in.")
                    st.rerun()
                else:
                    st.error("Incorrect PIN.")

    with tabs[1]:
        st.markdown("### First-Time Staff Account")
        c1, c2 = st.columns(2)
        with c1:
            first = st.text_input("First name", key="signup_first")
        with c2:
            last = st.text_input("Last name", key="signup_last")
        phone = st.text_input("Phone number", placeholder="Example: 347-555-0199", key="signup_phone")
        c3, c4 = st.columns(2)
        with c3:
            pin = st.text_input("Create PIN", type="password", key="signup_pin")
        with c4:
            pin2 = st.text_input("Confirm PIN", type="password", key="signup_pin2")
        st.caption("The system stores phone numbers for staff lookup, admin tracking, and secure PIN reset.")
        if st.button("Create Account", type="primary", use_container_width=True):
            if not first.strip() or not last.strip() or not phone.strip():
                st.error("First name, last name, and phone are required.")
            elif pin != pin2:
                st.error("PINs do not match.")
            else:
                staff = create_staff(first, last, phone, pin)
                if staff:
                    st.session_state["role"] = "staff"
                    st.session_state["staff_id"] = staff["id"]
                    st.session_state["staff_name"] = staff["full_name"]
                    log_event(staff["id"], "signup", "Staff account created.")
                    st.success("Account created. You are logged in.")
                    st.rerun()

    with tabs[2]:
        st.markdown("### Reset Forgotten PIN")
        st.write("For safety, reset uses first name, last name, and the phone number saved on the account.")
        c1, c2 = st.columns(2)
        with c1:
            first = st.text_input("First name", key="reset_first")
        with c2:
            last = st.text_input("Last name", key="reset_last")
        phone = st.text_input("Phone number on account", key="reset_phone")
        new_pin = st.text_input("New PIN", type="password", key="reset_pin")
        if st.button("Reset PIN", use_container_width=True):
            staff = find_staff_by_name_phone(first, last, phone)
            if not staff:
                st.error("No account matched that full name and phone number.")
            else:
                if update_staff_pin(staff["id"], new_pin):
                    st.success("PIN reset. Go to Staff Login.")

    with tabs[3]:
        st.markdown("### Admin Login")
        admin_user = st.text_input("Admin username")
        admin_pass = st.text_input("Admin password", type="password")
        expected_user = get_setting("ADMIN_USERNAME", "parle_admin")
        expected_pass = get_setting("ADMIN_PASSWORD", "change-this-password")
        if st.button("Login as Admin", type="primary", use_container_width=True):
            if admin_user == expected_user and admin_pass == expected_pass:
                st.session_state["role"] = "admin"
                st.session_state["admin_user"] = admin_user
                st.rerun()
            else:
                st.error("Invalid admin login.")


def staff_app(staff: dict):
    hero(f"Welcome, <span>{staff['first_name']}</span>", "Clock in, add regular or extended breaks, and review your Monday–Sunday EST weekly time card.", "Staff Dashboard")

    week_start = monday_for(now_est().date())
    active = active_shift(staff["id"])
    active_br = active_break(active["id"]) if active else None

    cols = st.columns(4)
    week_entries = get_week_entries(staff["id"], week_start)
    total_net = 0
    total_gross = 0
    total_break = 0
    for e in week_entries:
        s = summarize_entry(e)
        total_net += s["net_minutes"]
        total_gross += s["gross_minutes"]
        total_break += s["recorded_break_minutes"] + s["required_break_adjustment_minutes"]
    with cols[0]: metric("Current Status", "Clocked In" if active else "Off", "Active shift" if active else "No active shift")
    with cols[1]: metric("Week Net", h_m(total_net), f"Since Monday {week_start}")
    with cols[2]: metric("Week Gross", h_m(total_gross), "Before unpaid breaks")
    with cols[3]: metric("Week Breaks", h_m(total_break), "Recorded + required")

    st.markdown("<div class='card'>", unsafe_allow_html=True)
    if active:
        summary = summarize_entry(active)
        st.subheader("Active Shift")
        badge("Clocked In", "green")
        st.write(f"**Clock in:** {fmt_dt(active.get('clock_in'))}")
        st.write(f"**Current gross time:** {h_m(summary['gross_minutes'])}")
        if active_br:
            badge("Break Active", "gold")
            st.write(f"**Break type:** {active_br.get('break_type','break').title()}")
            st.write(f"**Break started:** {fmt_dt(active_br.get('started_at'))}")
            st.write(f"**Current break length:** {h_m(minutes_between(active_br.get('started_at'), None))}")
            if st.button("End Break", type="primary", use_container_width=True):
                end = now_utc()
                duration = minutes_between(active_br.get("started_at"), end)
                br_type = active_br.get("break_type") or "regular"
                note = active_br.get("note") or ""
                if br_type == "regular" and duration > EXTENDED_BREAK_THRESHOLD_MINUTES:
                    br_type = "extended"
                    note = (note + " Auto-marked as extended because it exceeded 15 minutes.").strip()
                db().table("break_entries").update({
                    "ended_at": iso_utc(end),
                    "duration_minutes": duration,
                    "break_type": br_type,
                    "note": note,
                    "updated_at": iso_utc(now_utc()),
                }).eq("id", active_br["id"]).execute()
                log_event(staff["id"], "break_end", f"Ended {br_type} break: {duration} minutes")
                st.rerun()
        else:
            st.markdown("#### Add a Break")
            break_choice = st.selectbox(
                "Break type",
                ["Regular Break", "Extended Break — leaving workspace longer than 15 minutes"],
                help="Extended break is for when someone leaves their workspace for longer than 15 minutes.",
            )
            reason = ""
            if break_choice.startswith("Extended"):
                reason = st.text_area("Extended break reason / note", placeholder="Example: appointment, personal emergency, offsite task...")
            if st.button("Start Break", use_container_width=True):
                br_type = "extended" if break_choice.startswith("Extended") else "regular"
                db().table("break_entries").insert({
                    "time_entry_id": active["id"],
                    "staff_id": staff["id"],
                    "break_type": br_type,
                    "started_at": iso_utc(now_utc()),
                    "note": reason.strip(),
                    "created_at": iso_utc(now_utc()),
                    "updated_at": iso_utc(now_utc()),
                }).execute()
                log_event(staff["id"], "break_start", f"Started {br_type} break.")
                st.rerun()
            st.divider()
            notes = st.text_area("Clock-out note", placeholder="Optional note for admin...")
            if st.button("Clock Out", type="primary", use_container_width=True):
                end = now_utc()
                final_summary = summarize_entry(active, get_breaks(active["id"]))
                gross = minutes_between(active.get("clock_in"), end)
                recorded = final_summary["recorded_break_minutes"]
                required_adjustment = max(0, REQUIRED_BREAK_MINUTES - recorded) if gross >= REQUIRED_BREAK_AFTER_MINUTES else 0
                db().table("time_entries").update({
                    "clock_out": iso_utc(end),
                    "status": "closed",
                    "policy_adjustment_minutes": required_adjustment,
                    "notes": notes.strip(),
                    "updated_at": iso_utc(now_utc()),
                }).eq("id", active["id"]).execute()
                log_event(staff["id"], "clock_out", f"Clocked out. Required break adjustment: {required_adjustment} minutes")
                if required_adjustment > 0:
                    st.warning(f"Shift closed. A required {h_m(required_adjustment)} break adjustment was added because the shift reached 5 hours without 30 recorded break minutes.")
                st.rerun()
    else:
        st.subheader("Start Shift")
        st.write("Clock-in time is recorded in Eastern Time. Your full name and phone are already saved on your staff profile.")
        if st.button("Clock In Now", type="primary", use_container_width=True):
            n = now_est()
            payload = {
                "staff_id": staff["id"],
                "work_date": str(n.date()),
                "week_start": str(monday_for(n.date())),
                "clock_in": iso_utc(now_utc()),
                "status": "active",
                "created_at": iso_utc(now_utc()),
                "updated_at": iso_utc(now_utc()),
            }
            db().table("time_entries").insert(payload).execute()
            log_event(staff["id"], "clock_in", "Staff clocked in.")
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    st.subheader("This Week · Monday–Sunday EST")
    week_df = []
    for e in week_entries:
        s = summarize_entry(e)
        week_df.append({
            "Date": e.get("work_date"),
            "In": fmt_time(e.get("clock_in")),
            "Out": fmt_time(e.get("clock_out")),
            "Status": e.get("status"),
            "Gross": h_m(s["gross_minutes"]),
            "Breaks": h_m(s["recorded_break_minutes"]),
            "Required Adjustment": h_m(s["required_break_adjustment_minutes"]),
            "Net": h_m(s["net_minutes"]),
        })
    st.dataframe(pd.DataFrame(week_df), use_container_width=True, hide_index=True)


def admin_dashboard():
    hero("Admin <span>Time Tracking</span>", "Review clock-ins, breaks, required break adjustments, weekly totals, staff profiles, and long-term records from Supabase.", "Manager Dashboard")

    today = now_est().date()
    week_start = st.date_input("Week starting Monday", value=monday_for(today), help="Select the Monday for the week you want to review.")
    if isinstance(week_start, datetime):
        week_start = week_start.date()
    if week_start.weekday() != 0:
        st.warning("For clean weekly reports, choose a Monday. The app will still load the selected date range starting from this date.")

    all_people = all_staff()
    entries = get_entries_for_week(week_start)
    active_entries = [e for e in entries if e.get("status") == "active"]
    closed_entries = [e for e in entries if e.get("status") == "closed"]
    df = entries_to_df(entries) if entries else pd.DataFrame()
    total_net = int((df["Net Hours"].sum() * 60) if not df.empty and "Net Hours" in df else 0)
    needs_review = int((df["Policy Met"].eq("Needs review").sum()) if not df.empty and "Policy Met" in df else 0)

    c1, c2, c3, c4 = st.columns(4)
    with c1: metric("Active Staff", str(sum(1 for p in all_people if p.get("active"))), "Currently saved profiles")
    with c2: metric("Clocked In Now", str(len(active_entries)), "Open shifts this week")
    with c3: metric("Closed Shifts", str(len(closed_entries)), "Completed entries")
    with c4: metric("Needs Review", str(needs_review), "Break policy flags")

    tabs = st.tabs(["Weekly Timesheets", "Staff Profiles", "Open Shifts", "Break Review", "Export", "Admin Notes"])

    with tabs[0]:
        st.subheader("Weekly Timesheets")
        search = st.text_input("Search name inside this week", placeholder="Type a staff name...")
        view_df = df.copy()
        if search.strip() and not view_df.empty:
            view_df = view_df[view_df["Name"].str.contains(search.strip(), case=False, na=False)]
        st.dataframe(view_df, use_container_width=True, hide_index=True)
        if not view_df.empty:
            summary = view_df.groupby("Name", as_index=False).agg({"Net Hours":"sum"}).sort_values("Net Hours", ascending=False)
            st.markdown("#### Weekly Net Hours by Person")
            st.dataframe(summary, use_container_width=True, hide_index=True)

    with tabs[1]:
        st.subheader("Staff Profiles")
        search_people = st.text_input("Search all staff", key="people_search")
        people = all_staff(search_people)
        people_df = pd.DataFrame([{
            "Name": p.get("full_name"),
            "Phone": p.get("phone"),
            "Role": p.get("role"),
            "Active": p.get("active"),
            "Created": fmt_dt(p.get("created_at")),
        } for p in people])
        st.dataframe(people_df, use_container_width=True, hide_index=True)
        with st.expander("Admin: reset a staff PIN"):
            if people:
                name_map = {f"{p.get('full_name')} · {p.get('phone')}": p for p in people}
                selected = st.selectbox("Select staff", list(name_map.keys()))
                new_pin = st.text_input("New PIN for selected staff", type="password")
                if st.button("Reset Selected PIN"):
                    if update_staff_pin(name_map[selected]["id"], new_pin):
                        st.success("PIN reset.")
        with st.expander("Admin: deactivate/reactivate staff"):
            if people:
                name_map2 = {f"{p.get('full_name')} · Active: {p.get('active')}": p for p in people}
                selected2 = st.selectbox("Select staff profile", list(name_map2.keys()), key="activate_select")
                new_active = st.toggle("Active", value=bool(name_map2[selected2].get("active")))
                if st.button("Save Active Status"):
                    db().table("staff_profiles").update({"active": new_active, "updated_at": iso_utc(now_utc())}).eq("id", name_map2[selected2]["id"]).execute()
                    st.success("Staff status updated.")
                    st.rerun()

    with tabs[2]:
        st.subheader("Open Shifts")
        open_df = df[df["Status"] == "active"] if not df.empty else pd.DataFrame()
        st.dataframe(open_df, use_container_width=True, hide_index=True)

    with tabs[3]:
        st.subheader("Break Review")
        break_rows = []
        for e in entries:
            staff = e.get("staff_profiles") or {}
            for br in get_breaks(e["id"]):
                dur = br.get("duration_minutes") or minutes_between(br.get("started_at"), br.get("ended_at"))
                break_rows.append({
                    "Name": staff.get("full_name"),
                    "Date": e.get("work_date"),
                    "Break Type": br.get("break_type"),
                    "Started": fmt_dt(br.get("started_at")),
                    "Ended": fmt_dt(br.get("ended_at")),
                    "Duration": h_m(dur),
                    "Note": br.get("note") or "",
                })
        st.dataframe(pd.DataFrame(break_rows), use_container_width=True, hide_index=True)

    with tabs[4]:
        st.subheader("Export Week")
        if df.empty:
            st.info("No entries for this week yet.")
        else:
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Download Weekly CSV",
                data=csv,
                file_name=f"parle_ny_timesheets_{week_start}.csv",
                mime="text/csv",
                use_container_width=True,
            )
            st.markdown("Export this CSV monthly or keep reports in Supabase for long-term history.")

    with tabs[5]:
        st.subheader("Important System Rules")
        st.markdown("""
        - All times display in **Eastern Time**.
        - Each staff profile is created once with full name, phone number, and PIN.
        - Staff can reset PIN with **first name + last name + phone number**.
        - A shift reaching **5 hours** requires **30 minutes of unpaid break time**.
        - If the staff member records fewer than 30 break minutes on a 5+ hour shift, the app adds a **required break adjustment** for reporting.
        - Extended breaks are used when someone leaves the workspace for longer than **15 minutes**.
        - Supabase stores profiles, shifts, breaks, and audit logs for long-term tracking.
        """)


def logout_button():
    col1, col2 = st.columns([1, 5])
    with col1:
        if st.button("Logout"):
            for k in ["role", "staff_id", "staff_name", "admin_user"]:
                st.session_state.pop(k, None)
            st.rerun()

# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():
    ready, msg = check_db_ready()
    if not ready:
        setup_screen()
        return

    role = st.session_state.get("role")
    if not role:
        login_screen()
        return

    logout_button()
    if role == "staff":
        staff_id = st.session_state.get("staff_id")
        staff = get_staff(staff_id) if staff_id else None
        if not staff:
            st.error("Staff profile not found. Please login again.")
            for k in ["role", "staff_id", "staff_name"]:
                st.session_state.pop(k, None)
            st.stop()
        staff_app(staff)
    elif role == "admin":
        admin_dashboard()
    else:
        login_screen()

    st.markdown("<div class='footer-note'>Parlé NY TimeClock · Stored in Supabase · Monday–Sunday EST</div>", unsafe_allow_html=True)

if __name__ == "__main__":
    main()
