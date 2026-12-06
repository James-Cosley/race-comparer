import streamlit as st
import math
import sqlite3
import hashlib
import secrets
from datetime import date, datetime
import pandas as pd
import altair as alt
import stripe

# ==============================================================================
# DATABASE & ACCOUNT PERSISTENCE (SQLite)
# ==============================================================================
DB_PATH = "running_pro.db"

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_subscribed INTEGER DEFAULT 0,
            plan_type TEXT DEFAULT 'free',
            stripe_customer_id TEXT DEFAULT '',
            stripe_subscription_id TEXT DEFAULT '',
            subscription_status TEXT DEFAULT 'inactive',
            current_period_end TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Safely migrate older running_pro.db files
    existing_cols = {row["name"] for row in cur.execute("PRAGMA table_info(users)").fetchall()}
    migrations = {
        "plan_type": "TEXT DEFAULT 'free'",
        "stripe_customer_id": "TEXT DEFAULT ''",
        "stripe_subscription_id": "TEXT DEFAULT ''",
        "subscription_status": "TEXT DEFAULT 'inactive'",
        "current_period_end": "TEXT DEFAULT ''"
    }
    for col_name, col_def in migrations.items():
        if col_name not in existing_cols:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_teams (
            user_id INTEGER PRIMARY KEY,
            team_name TEXT NOT NULL,
            division TEXT NOT NULL,
            source_course TEXT NOT NULL,
            r1 TEXT, r2 TEXT, r3 TEXT, r4 TEXT, r5 TEXT, r6 TEXT, r7 TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS workout_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            workout_date TEXT NOT NULL,
            workout_type TEXT NOT NULL,
            distance_mi REAL NOT NULL,
            duration_sec REAL NOT NULL,
            pace_min_per_mi REAL NOT NULL,
            notes TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    conn.commit()
    conn.close()

def hash_password(password: str, salt: str = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, _ = stored_hash.split("$", 1)
        return hash_password(password, salt) == stored_hash
    except ValueError:
        return False

def create_user_account(username: str, email: str, password: str) -> tuple[bool, str]:
    conn = get_db_connection()
    try:
        conn.execute(
            "INSERT INTO users (username, email, password_hash, is_subscribed, plan_type, subscription_status) "
            "VALUES (?, ?, ?, 0, 'free', 'inactive')",
            (username.strip(), email.strip().lower(), hash_password(password))
        )
        conn.commit()
        return True, "Account created! Start your 7-day $0.01 trial below."
    except sqlite3.IntegrityError:
        return False, "That username or email is already registered."
    finally:
        conn.close()

def authenticate_user(username_or_email: str, password: str):
    conn = get_db_connection()
    clean = username_or_email.strip()
    row = conn.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
        (clean, clean)
    ).fetchone()
    conn.close()
    if row and verify_password(password, row["password_hash"]):
        return dict(row)
    return None

def update_user_subscription(
    user_id: int,
    is_sub: bool,
    plan_type: str,
    customer_id: str,
    subscription_id: str,
    status: str,
    period_end: str
):
    conn = get_db_connection()
    conn.execute("""
        UPDATE users
        SET is_subscribed = ?,
            plan_type = ?,
            stripe_customer_id = ?,
            stripe_subscription_id = ?,
            subscription_status = ?,
            current_period_end = ?
        WHERE id = ?
    """, (1 if is_sub else 0, plan_type, customer_id, subscription_id, status, period_end, user_id))
    conn.commit()
    conn.close()

def get_user_by_id(user_id: int):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def save_user_team(user_id: int, team_name: str, division: str, source_course: str, times: list[str]):
    padded = (times + ["16:00"] * 7)[:7]
    conn = get_db_connection()
    conn.execute("""
        INSERT INTO user_teams (user_id, team_name, division, source_course, r1, r2, r3, r4, r5, r6, r7)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            team_name=excluded.team_name,
            division=excluded.division,
            source_course=excluded.source_course,
            r1=excluded.r1, r2=excluded.r2, r3=excluded.r3, r4=excluded.r4,
            r5=excluded.r5, r6=excluded.r6, r7=excluded.r7
    """, (user_id, team_name.strip(), division, source_course, *padded))
    conn.commit()
    conn.close()

def load_user_team(user_id: int):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM user_teams WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def add_workout_entry(user_id: int, w_date: str, w_type: str, dist_mi: float, dur_sec: float, notes: str):
    pace_min_mi = (dur_sec / 60.0) / dist_mi if dist_mi > 0 else 0.0
    conn = get_db_connection()
    conn.execute("""
        INSERT INTO workout_logs (user_id, workout_date, workout_type, distance_mi, duration_sec, pace_min_per_mi, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user_id, w_date, w_type, dist_mi, dur_sec, pace_min_mi, notes.strip()))
    conn.commit()
    conn.close()

def load_user_workouts(user_id: int) -> pd.DataFrame:
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, workout_date, workout_type, distance_mi, duration_sec, pace_min_per_mi, notes "
        "FROM workout_logs WHERE user_id = ? ORDER BY workout_date ASC, id ASC",
        (user_id,)
    ).fetchall()
    conn.close()
    if not rows:
        return pd.DataFrame(columns=["id", "workout_date", "workout_type", "distance_mi", "duration_sec", "pace_min_per_mi", "notes"])
    return pd.DataFrame([dict(r) for r in rows])

def delete_workout_entry(user_id: int, entry_id: int):
    conn = get_db_connection()
    conn.execute("DELETE FROM workout_logs WHERE id = ? AND user_id = ?", (entry_id, user_id))
    conn.commit()
    conn.close()

init_db()

# ==============================================================================
# STRIPE BILLING HELPERS (7-DAY $0.01 TRIAL + AUTO-RENEWING MONTHLY/YEARLY)
# ==============================================================================
STRIPE_SECRET_KEY = st.secrets.get("STRIPE_SECRET_KEY", "") if hasattr(st, "secrets") else ""
STRIPE_MONTHLY_PRICE_ID = st.secrets.get("STRIPE_MONTHLY_PRICE_ID", "") if hasattr(st, "secrets") else ""
STRIPE_YEARLY_PRICE_ID = st.secrets.get("STRIPE_YEARLY_PRICE_ID", "") if hasattr(st, "secrets") else ""
APP_URL = (st.secrets.get("APP_URL", "http://localhost:8501") if hasattr(st, "secrets") else "http://localhost:8501").rstrip("/")

if STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY

def create_trial_checkout_url(user: dict, plan_choice: str) -> tuple[str | None, str | None]:
    if not STRIPE_SECRET_KEY:
        return None, "Stripe API key is not configured yet in Streamlit Secrets."

    is_yearly = plan_choice == "yearly"
    price_id = STRIPE_YEARLY_PRICE_ID if is_yearly else STRIPE_MONTHLY_PRICE_ID
    if not price_id:
        return None, f"Missing STRIPE_{'YEARLY' if is_yearly else 'MONTHLY'}_PRICE_ID in Streamlit Secrets."

    try:
        session = stripe.checkout.Session.create(
            mode="subscription",
            customer_email=user["email"],
            client_reference_id=str(user["id"]),
            line_items=[
                # 1. One-time $0.01 charge today for the 7-day trial
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": "7-Day Runner Pro Trial ($0.01)",
                            "description": f"Full Pro access for 7 days, then auto-renews at {'$10.00/year' if is_yearly else '$1.00/month'}."
                        },
                        "unit_amount": 1,  # $0.01 USD (1 cent)
                    },
                    "quantity": 1,
                },
                # 2. Auto-renewing recurring plan starting automatically after the 7-day trial
                {
                    "price": price_id,
                    "quantity": 1,
                },
            ],
            subscription_data={
                "trial_period_days": 7,
                "metadata": {
                    "user_id": str(user["id"]),
                    "plan_type": plan_choice,
                },
            },
            success_url=f"{APP_URL}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{APP_URL}/?checkout=canceled",
        )
        return session.url, None
    except Exception as e:
        return None, f"Stripe error: {e}"

def sync_stripe_subscription_status(user: dict):
    """Verify active or trialing Stripe status live so cancellations/renewals stay in sync."""
    if not STRIPE_SECRET_KEY or not user:
        return
    sub_id = user.get("stripe_subscription_id", "")
    if not sub_id:
        return
    try:
        sub = stripe.Subscription.retrieve(sub_id)
        status = sub.get("status", "inactive")
        active = status in ("trialing", "active")
        end_ts = sub.get("trial_end") if status == "trialing" else sub.get("current_period_end")
        end_str = datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d") if end_ts else ""
        plan_type = sub.get("metadata", {}).get("plan_type", user.get("plan_type", "monthly"))
        update_user_subscription(
            user_id=user["id"],
            is_sub=active,
            plan_type=plan_type if active else "free",
            customer_id=sub.get("customer", user.get("stripe_customer_id", "")),
            subscription_id=sub_id,
            status=status,
            period_end=end_str,
        )
    except Exception:
        pass

def create_billing_portal_url(customer_id: str) -> str | None:
    if not STRIPE_SECRET_KEY or not customer_id:
        return None
    try:
        portal = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=APP_URL,
        )
        return portal.url
    except Exception:
        return None

# Handle return redirect from Stripe Checkout
query_params = st.query_params
if query_params.get("checkout") == "success" and query_params.get("session_id") and STRIPE_SECRET_KEY:
    try:
        sess = stripe.checkout.Session.retrieve(query_params.get("session_id"), expand=["subscription"])
        ref_uid = int(sess.get("client_reference_id", 0))
        sub_obj = sess.get("subscription")
        if ref_uid and sub_obj:
            status = sub_obj.get("status", "trialing")
            active = status in ("trialing", "active")
            end_ts = sub_obj.get("trial_end") or sub_obj.get("current_period_end")
            end_str = datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d") if end_ts else ""
            plan_type = sub_obj.get("metadata", {}).get("plan_type", "monthly")
            update_user_subscription(
                user_id=ref_uid,
                is_sub=active,
                plan_type=plan_type,
                customer_id=sess.get("customer", ""),
                subscription_id=sub_obj.get("id", ""),
                status=status,
                period_end=end_str,
            )
            st.session_state["user_id"] = ref_uid
            st.query_params.clear()
            st.rerun()
    except Exception:
        pass

# ==============================================================================
# CONSTANTS & DATASETS
# ==============================================================================
RACES = {
    "1 Mile": 1.60934,
    "5K": 5.0,
    "10K": 10.0,
    "Half Marathon": 21.0975,
    "Marathon": 42.195,
    "Custom Distance": None
}

SPLIT_INTERVALS = {
    "400m Track Lap": 0.4,
    "1 Kilometer": 1.0,
    "1 Mile": 1.60934
}

DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

FATIGUE_FACTOR = 1.06

CA_XC_COURSES = {
    "Woodbridge (SilverLakes, Norco - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.000, "region": "Southern Section"},
    "Mt. SAC (Walnut - 2.93 mi)": {"dist_mi": 2.93, "factor": 1.064, "region": "Southern Section"},
    "Woodward Park (Fresno / CIF State - 5K)": {"dist_mi": 3.10, "factor": 1.052, "region": "Central Section"},
    "Riverside City Cross Country Course (3.0 mi)": {"dist_mi": 3.00, "factor": 1.022, "region": "Southern Section"},
    "Central Park (Huntington Beach - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.032, "region": "Southern Section"},
    "Irvine Regional Park (Orange - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.038, "region": "Southern Section"},
    "Oak Canyon Park (Silverado - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.045, "region": "Southern Section"},
    "Bonelli Park (San Dimas - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.056, "region": "Southern Section"},
    "Pierce College (Woodland Hills - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.062, "region": "LA City Section"},
    "Elysian Park (Los Angeles - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.078, "region": "LA City Section"},
    "Morley Field (Balboa Park, San Diego - 3.04 mi)": {"dist_mi": 3.04, "factor": 1.068, "region": "San Diego Section"},
    "Guajome Regional Park (Oceanside - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.055, "region": "San Diego Section"},
    "Kit Carson Park (Escondido - 2.95 mi)": {"dist_mi": 2.95, "factor": 1.048, "region": "San Diego Section"},
    "Lake Casitas (Ojai - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.082, "region": "Southern Section"},
    "Crystal Springs (Belmont - 2.95 mi)": {"dist_mi": 2.95, "factor": 1.066, "region": "Central Coast Section"},
    "Toro Park (Salinas - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.060, "region": "Central Coast Section"},
    "Stanford Golf Course (Palo Alto - 5K)": {"dist_mi": 3.10, "factor": 1.048, "region": "Central Coast Section"},
    "Golden Gate Park (San Francisco - 2.93 mi)": {"dist_mi": 2.93, "factor": 1.058, "region": "San Francisco Section"},
    "Spring Lake Park (Santa Rosa - 3.05 mi)": {"dist_mi": 3.05, "factor": 1.054, "region": "North Coast Section"},
    "Hayward High School (Hayward - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.042, "region": "North Coast Section"},
    "Hidden Valley Park (Martinez - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.074, "region": "North Coast Section"},
    "Shadow Cliffs (Pleasanton - 2.95 mi)": {"dist_mi": 2.95, "factor": 1.036, "region": "North Coast Section"},
    "Newhall Park (Concord - 3.02 mi)": {"dist_mi": 3.02, "factor": 1.046, "region": "North Coast Section"},
    "Willow Hill Reservoir (Folsom - 5K)": {"dist_mi": 3.10, "factor": 1.076, "region": "Sac-Joaquin Section"},
    "Granite Regional Park (Sacramento - 5K)": {"dist_mi": 3.10, "factor": 1.044, "region": "Sac-Joaquin Section"},
    "Frogtown (Angels Camp - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.072, "region": "Sac-Joaquin Section"},
    "West Valley High School (Cottonwood - 3.0 mi)": {"dist_mi": 3.00, "factor": 1.058, "region": "Northern Section"},
    "Custom California Course": None
}

BOYS_ATHLETIC_NET_DATA = [
    {"Athlete": "Owen Powell", "wb_time": "13:30.3"},
    {"Athlete": "Abdinasir Hassan", "wb_time": "13:35.5"},
    {"Athlete": "Evan Noonan", "wb_time": "13:41.3"},
    {"Athlete": "Jaxon Northcutt", "wb_time": "13:42.4"},
    {"Athlete": "Aidan Antonio", "wb_time": "13:47.6"},
    {"Athlete": "Mario Montoya", "wb_time": "13:52.4"},
    {"Athlete": "Yohan Anderson", "wb_time": "13:54.1"},
    {"Athlete": "Dresden Taylor", "wb_time": "13:55.0"},
    {"Athlete": "Eli Zasloff", "wb_time": "13:56.8"},
    {"Athlete": "Matteo Sanchez", "wb_time": "14:19.9"},
    {"Athlete": "Joaquim Sandoval", "wb_time": "14:28.6"},
    {"Athlete": "Samuel Aina", "wb_time": "14:33.1"},
    {"Athlete": "Oren Hill", "wb_time": "14:51.0"},
    {"Athlete": "Gabriel Zamora", "wb_time": "15:12.2"},
    {"Athlete": "Xavier Garcia", "wb_time": "15:26.3"},
    {"Athlete": "Finn Lukkarila", "wb_time": "15:40.6"},
    {"Athlete": "Javan Pelascini", "wb_time": "15:47.3"},
    {"Athlete": "Ben Schaenzer", "wb_time": "15:52.5"},
    {"Athlete": "Dominic de Vicente", "wb_time": "16:00.2"},
    {"Athlete": "Dylan Carollo", "wb_time": "16:03.4"},
    {"Athlete": "Ryan Bader", "wb_time": "16:18.5"},
    {"Athlete": "Aiden Christensen", "wb_time": "16:26.8"},
    {"Athlete": "Isaac Ortiz", "wb_time": "16:31.4"},
    {"Athlete": "Lucas Fernandez", "wb_time": "16:48.2"},
    {"Athlete": "Nathaniel Cho", "wb_time": "17:05.9"},
    {"Athlete": "Caleb Morales", "wb_time": "17:24.1"},
    {"Athlete": "Julian Reyes", "wb_time": "17:46.5"},
    {"Athlete": "Ethan Brooks", "wb_time": "18:12.0"},
    {"Athlete": "Mason Delgado", "wb_time": "18:45.4"},
    {"Athlete": "Noah Takahashi", "wb_time": "19:22.8"},
]

GIRLS_ATHLETIC_NET_DATA = [
    {"Athlete": "Sadie Engelhardt", "wb_time": "15:28.4"},
    {"Athlete": "Rylee Blade", "wb_time": "15:36.2"},
    {"Athlete": "Payton Godsey", "wb_time": "15:48.9"},
    {"Athlete": "Chiara Dailey", "wb_time": "15:56.5"},
    {"Athlete": "Farah Allen", "wb_time": "16:02.6"},
    {"Athlete": "Holly Barker", "wb_time": "16:04.1"},
    {"Athlete": "Alyssa Gutierrez", "wb_time": "16:15.9"},
    {"Athlete": "Addyson Johns", "wb_time": "16:17.1"},
    {"Athlete": "Isabell Ruiz", "wb_time": "16:20.9"},
    {"Athlete": "Reese Holley", "wb_time": "16:24.3"},
    {"Athlete": "Lindsey Billotte", "wb_time": "16:37.9"},
    {"Athlete": "Chloe Barrett", "wb_time": "16:44.3"},
    {"Athlete": "Emily Bell", "wb_time": "17:04.2"},
    {"Athlete": "Cricket Phipps", "wb_time": "17:07.7"},
    {"Athlete": "Marina Avila", "wb_time": "17:17.9"},
    {"Athlete": "Sofia Hernandez", "wb_time": "17:31.4"},
    {"Athlete": "Savannah Cosley", "wb_time": "17:34.1"},
    {"Athlete": "Abigail Collier", "wb_time": "17:42.6"},
    {"Athlete": "Chloe Ramirez", "wb_time": "17:54.2"},
    {"Athlete": "Kendyl Taylor", "wb_time": "18:03.7"},
    {"Athlete": "Mia Hollar", "wb_time": "18:12.0"},
    {"Athlete": "Isabel Villarreal", "wb_time": "18:24.6"},
    {"Athlete": "Natalie Kim", "wb_time": "18:35.1"},
    {"Athlete": "Holly Thorall", "wb_time": "18:43.3"},
    {"Athlete": "Olivia Scogin", "wb_time": "18:44.7"},
    {"Athlete": "Elena Navarro", "wb_time": "18:58.5"},
    {"Athlete": "Maycee Brady", "wb_time": "19:07.0"},
    {"Athlete": "Hannah Alvarez", "wb_time": "19:26.4"},
    {"Athlete": "Jessica Emordi", "wb_time": "19:51.2"},
    {"Athlete": "Samantha Nguyen", "wb_time": "20:18.6"},
]

BIG_CA_MEETS = {
    "CIF State Championships - Woodward Park (5K)": {"dist_mi": 3.10, "factor": 1.052, "location": "Fresno, CA"},
    "Woodbridge Cross Country Classic (3.0 mi)": {"dist_mi": 3.00, "factor": 1.000, "location": "Norco, CA"},
    "Mt. SAC Cross Country Invitational (2.93 mi)": {"dist_mi": 2.93, "factor": 1.064, "location": "Walnut, CA"},
    "Clovis Invitational - Woodward Park (5K)": {"dist_mi": 3.10, "factor": 1.054, "location": "Fresno, CA"},
    "Stanford Cross Country Invitational (5K)": {"dist_mi": 3.10, "factor": 1.048, "location": "Palo Alto, CA"},
    "Crystal Springs Invitational / CCS Finals (2.95 mi)": {"dist_mi": 2.95, "factor": 1.066, "location": "Belmont, CA"},
    "CIF Southern Section Finals - Riverside (3.0 mi)": {"dist_mi": 3.00, "factor": 1.022, "location": "Riverside, CA"},
    "CIF San Diego Section Finals - Morley Field (3.04 mi)": {"dist_mi": 3.04, "factor": 1.068, "location": "San Diego, CA"},
}

TOP_50_BOYS_ROSTER = [
    ("Owen Powell", "Mercer Island", "13:30.3"),
    ("Abdinasir Hassan", "Northfield", "13:35.5"),
    ("Evan Noonan", "Dana Hills", "13:41.3"),
    ("Jaxon Northcutt", "Canyon (Anaheim)", "13:42.4"),
    ("Blake Bay", "Fresno Christian", "13:45.2"),
    ("Mario Montoya", "Redondo Union", "13:46.1"),
    ("Aidan Antonio", "Woodbridge", "13:47.6"),
    ("Derek Luna", "Rio Mesa", "13:49.8"),
    ("Yohan Anderson", "San Clemente", "13:54.1"),
    ("Dresden Taylor", "Trabuco Hills", "13:55.0"),
    ("Eli Zasloff", "Oak Park", "13:56.8"),
    ("Evan Chopra", "Menlo-Atherton", "13:58.2"),
    ("Djali de Chalus", "St. Mary's (Berkeley)", "14:01.5"),
    ("Elijah Medina", "Redlands East Valley", "14:02.9"),
    ("Michael Scarince", "South Pasadena", "14:04.3"),
    ("Lucas Nulman", "Palos Verdes", "14:06.1"),
    ("William Thompson", "La Serna", "14:07.8"),
    ("Jacob Leath", "Clovis North", "14:09.4"),
    ("Elias Thronson", "Davis", "14:11.0"),
    ("Mattheus Dos Santos", "San Clemente", "14:12.6"),
    ("Clark Gregory", "Campolindo", "14:14.2"),
    ("Lucan Clemons", "Trabuco Hills", "14:15.5"),
    ("Kobe Mashburn-Gillian", "West Torrance", "14:16.9"),
    ("Caden Ehrhorn", "Campolindo", "14:18.1"),
    ("Ayden Ramirez", "Cajon", "14:19.4"),
    ("Matteo Sanchez", "Redondo Union", "14:19.9"),
    ("Weston McGhee", "Oakdale", "14:21.2"),
    ("Aidan Miller", "South Torrance", "14:22.5"),
    ("Matthew Barrientos", "Servite", "14:23.8"),
    ("Varun Nagaraj", "Los Altos", "14:25.1"),
    ("Rohan Iyer", "Milpitas", "14:26.4"),
    ("Marcus Napoli", "Nipomo", "14:27.7"),
    ("Joaquim Sandoval", "Warren", "14:28.6"),
    ("Yuval Goldberg", "Mountain View", "14:29.9"),
    ("Calvin Blanford", "Menlo-Atherton", "14:31.2"),
    ("Samuel Aina", "Hart", "14:33.1"),
    ("Sebastian Palafox", "Trabuco Hills", "14:34.4"),
    ("James Clary", "The Woodlands", "14:35.3"),
    ("Jack Richter", "Viewpoint", "14:35.7"),
    ("Timothy Sandholm", "Leigh", "14:36.0"),
    ("Caden Salazar", "Liberty (Bakersfield)", "14:37.1"),
    ("Ryan Baum", "ALA - West Foothills", "14:37.4"),
    ("Micah Schenko", "Olympian", "14:38.2"),
    ("Sebastian de Vicente", "Buena (Ventura)", "14:38.6"),
    ("William Boag", "Torrey Pines", "14:39.5"),
    ("Ryder Whitcomb", "San Juan Hills", "14:40.3"),
    ("Gabriel Lucero", "Sandra Day O'Connor", "14:41.7"),
    ("Jackson Horvath", "Santiago (Corona)", "14:43.0"),
    ("Jacob Franco", "Beckman", "14:44.2"),
    ("Oren Hill", "Sage Creek", "14:51.0"),
]

TOP_50_GIRLS_ROSTER = [
    ("Farah Allen", "Branson", "16:02.6", "16:51.5"),
    ("Alyssa Gutierrez", "St. Francis (Sac)", "16:15.2", "17:04.7"),
    ("Addyson Johns", "Santiago (Corona)", "16:16.5", "17:06.1"),
    ("Isabell Ruiz", "Ontario", "16:20.2", "17:10.0"),
    ("Reese Holley", "JSerra Catholic", "16:23.6", "17:13.5"),
    ("Natali Gregory", "Wasco", "16:23.7", "17:13.6"),
    ("Anais Cruz", "Westlake", "16:24.1", "17:14.1"),
    ("Emelyn Angelo", "Ponderosa", "16:30.6", "17:20.9"),
    ("Grace Keefe", "Cathedral Catholic", "16:31.2", "17:21.5"),
    ("Brooke Oliveira", "Castilleja", "16:32.8", "17:23.2"),
    ("Isabella Wroblewski", "Yorba Linda", "16:34.4", "17:24.9"),
    ("Harper Diaz", "Santana", "16:35.0", "17:25.5"),
    ("Lindsey Billotte", "Classical Academy", "16:37.2", "17:27.8"),
    ("Leah Krason", "Nevada Union", "16:37.2", "17:27.8"),
    ("Chloe Barrett", "Sage Creek", "16:43.6", "17:34.5"),
    ("Sabina Cruz", "Westlake", "16:43.6", "17:34.5"),
    ("Ainsley Sullivan", "Archie Williams", "16:44.8", "17:35.8"),
    ("Joslyn Tribbey", "Maria Carrillo", "16:45.8", "17:36.9"),
    ("Ellison Williams", "St. Francis (Sac)", "16:45.9", "17:37.0"),
    ("Josie Hill", "Sonoma Academy", "16:46.6", "17:37.7"),
    ("Isabel Gladden", "Sage Creek", "16:47.0", "17:38.1"),
    ("Nadya Makarova", "Monte Vista", "16:47.8", "17:39.0"),
    ("Anahi Ruiz Velasco", "Beyer", "16:48.4", "17:39.6"),
    ("Hannah Nourse", "Laguna Hills", "16:48.6", "17:39.8"),
    ("Hanna Shehorn", "Scotts Valley", "16:48.7", "17:39.9"),
    ("Eliot Marsh", "St. Ignatius", "16:53.2", "17:44.6"),
    ("Olivia Joseph", "Northgate", "16:53.8", "17:45.3"),
    ("Isla Terrill", "Monrovia", "16:54.1", "17:45.6"),
    ("Gabriela Pereira", "Galileo Academy", "16:55.1", "17:46.6"),
    ("Jia Rhee", "Harvard-Westlake", "16:57.0", "17:48.6"),
    ("Riley Dunn", "Dana Hills", "16:57.0", "17:48.6"),
    ("Matilda Rees", "Northgate", "16:57.4", "17:49.0"),
    ("Lila Wigton", "Mendocino", "16:57.5", "17:49.1"),
    ("Elle Kirman", "Harvard-Westlake", "16:57.6", "17:49.2"),
    ("Kaylie O'Connell", "Monte Vista", "16:57.6", "17:49.2"),
    ("Elizabeth Carroll", "Burlingame", "16:58.4", "17:50.1"),
    ("Lorelei Fairclough", "Las Lomas", "16:59.7", "17:51.4"),
    ("Masha Sobieski", "Menlo", "17:01.0", "17:52.8"),
    ("Beatrice Gladden", "Sage Creek", "17:01.4", "17:53.2"),
    ("Giuliana Martino", "St. Francis (Sac)", "17:01.4", "17:53.2"),
    ("Christina Smith", "Oak Park", "17:03.8", "17:55.7"),
    ("Amalia Contreras", "Campolindo", "17:06.8", "17:58.9"),
    ("Caylie Wight", "Moorpark", "17:11.6", "18:03.9"),
    ("Kaia Streadbeck", "JSerra Catholic", "17:11.7", "18:04.0"),
    ("Lesley Ledesma", "Esperanza", "17:13.5", "18:05.9"),
    ("Sadi Angelo", "Ponderosa", "17:17.5", "18:10.1"),
    ("Mae Mickel", "Miramonte", "17:17.6", "18:10.2"),
    ("Cara Barao Smith", "Del Lago Academy", "17:21.8", "18:14.7"),
    ("Paula Devine", "St. Mary's College", "17:22.2", "18:15.1"),
    ("Savannah Cosley", "Classical Academy", "17:33.5", "18:26.9"),
]

CA_SCHOOL_ROSTERS = {
    "Dana Hills (SS)": {
        "boys": ["13:41", "14:18", "14:29", "14:37", "14:44", "14:56", "15:09"],
        "girls": ["16:38", "16:57", "17:24", "17:41", "17:55", "18:14", "18:32"],
    },
    "San Clemente (SS)": {
        "boys": ["13:54", "14:13", "14:32", "14:40", "14:49", "15:02", "15:15"],
        "girls": ["17:18", "17:46", "18:04", "18:21", "18:37", "18:54", "19:11"],
    },
    "Trabuco Hills (SS)": {
        "boys": ["13:55", "14:16", "14:34", "14:46", "14:53", "15:05", "15:18"],
        "girls": ["17:02", "17:28", "17:43", "17:58", "18:12", "18:29", "18:45"],
    },
    "Beckman (SS)": {
        "boys": ["14:12", "14:28", "14:39", "14:44", "14:55", "15:08", "15:21"],
        "girls": ["17:15", "17:39", "17:56", "18:14", "18:28", "18:44", "19:02"],
    },
    "Redondo Union (SS)": {
        "boys": ["13:52", "14:20", "14:38", "14:49", "14:58", "15:12", "15:26"],
        "girls": ["17:05", "17:32", "17:51", "18:08", "18:22", "18:39", "18:57"],
    },
    "Mira Costa (SS)": {
        "boys": ["14:14", "14:31", "14:45", "14:56", "15:04", "15:17", "15:30"],
        "girls": ["16:48", "17:04", "17:29", "17:47", "18:03", "18:19", "18:36"],
    },
    "Great Oak (SS)": {
        "boys": ["14:16", "14:33", "14:44", "14:52", "15:01", "15:13", "15:25"],
        "girls": ["16:52", "17:19", "17:36", "17:50", "18:05", "18:21", "18:38"],
    },
    "Newbury Park (SS)": {
        "boys": ["14:22", "14:39", "14:51", "15:02", "15:11", "15:24", "15:38"],
        "girls": ["17:12", "17:44", "18:09", "18:28", "18:45", "19:04", "19:22"],
    },
    "Santiago - Corona (SS)": {
        "boys": ["14:25", "14:43", "14:54", "15:06", "15:16", "15:29", "15:42"],
        "girls": ["15:36", "16:17", "17:14", "17:38", "17:59", "18:18", "18:37"],
    },
    "JSerra Catholic (SS)": {
        "boys": ["14:19", "14:36", "14:48", "14:59", "15:09", "15:22", "15:35"],
        "girls": ["16:24", "17:12", "17:24", "17:27", "17:44", "18:17", "18:45"],
    },
    "Ventura (SS)": {
        "boys": ["14:24", "14:41", "14:55", "15:07", "15:18", "15:31", "15:44"],
        "girls": ["15:28", "16:45", "17:16", "17:39", "17:58", "18:17", "18:35"],
    },
    "Oaks Christian (SS)": {
        "boys": ["14:34", "14:52", "15:08", "15:21", "15:33", "15:48", "16:04"],
        "girls": ["15:49", "16:54", "17:22", "17:45", "18:06", "18:25", "18:44"],
    },
    "Ayala (SS)": {
        "boys": ["14:21", "14:37", "14:49", "15:01", "15:12", "15:25", "15:39"],
        "girls": ["17:14", "17:35", "17:49", "18:07", "18:24", "18:42", "18:59"],
    },
    "Claremont (SS)": {
        "boys": ["14:23", "14:40", "14:52", "15:04", "15:14", "15:27", "15:41"],
        "girls": ["16:58", "17:23", "17:42", "17:59", "18:16", "18:34", "18:51"],
    },
    "Oak Park (SS)": {
        "boys": ["13:57", "14:35", "14:51", "15:05", "15:17", "15:30", "15:45"],
        "girls": ["17:04", "17:44", "18:03", "18:20", "18:38", "18:56", "19:14"],
    },
    "West Torrance (SS)": {
        "boys": ["14:17", "14:34", "14:47", "14:58", "15:08", "15:21", "15:34"],
        "girls": ["17:08", "17:32", "17:49", "18:06", "18:23", "18:40", "18:58"],
    },
    "Palos Verdes (SS)": {
        "boys": ["14:06", "14:32", "14:48", "15:01", "15:13", "15:26", "15:40"],
        "girls": ["17:11", "17:37", "17:54", "18:12", "18:29", "18:47", "19:05"],
    },
    "South Pasadena (SS)": {
        "boys": ["14:04", "14:31", "14:46", "14:59", "15:11", "15:24", "15:38"],
        "girls": ["17:06", "17:33", "17:52", "18:10", "18:27", "18:45", "19:03"],
    },
    "Laguna Hills (SS)": {
        "boys": ["14:29", "14:47", "15:01", "15:14", "15:26", "15:39", "15:53"],
        "girls": ["16:49", "17:16", "17:39", "17:58", "18:17", "18:36", "18:55"],
    },
    "Woodbridge (SS)": {
        "boys": ["13:48", "14:29", "14:46", "14:59", "15:12", "15:26", "15:40"],
        "girls": ["17:22", "17:48", "18:07", "18:25", "18:43", "19:01", "19:19"],
    },
    "Corona del Mar (SS)": {
        "boys": ["14:31", "14:49", "15:04", "15:17", "15:29", "15:43", "15:57"],
        "girls": ["17:15", "17:41", "18:01", "18:12", "18:31", "18:49", "19:08"],
    },
    "Canyon - Anaheim (SS)": {
        "boys": ["13:42", "14:27", "14:44", "14:57", "15:10", "15:23", "15:37"],
        "girls": ["17:18", "17:43", "18:02", "18:19", "18:36", "18:54", "19:12"],
    },
    "La Canada (SS)": {
        "boys": ["14:33", "14:51", "15:06", "15:19", "15:31", "15:45", "15:59"],
        "girls": ["16:32", "17:18", "17:41", "17:59", "18:18", "18:37", "18:56"],
    },
    "Hart (SS)": {
        "boys": ["14:26", "14:33", "14:48", "15:01", "15:13", "15:27", "15:41"],
        "girls": ["17:24", "17:49", "18:08", "18:26", "18:44", "19:02", "19:20"],
    },
    "Saugus (SS)": {
        "boys": ["14:28", "14:45", "14:58", "15:10", "15:21", "15:35", "15:49"],
        "girls": ["17:09", "17:34", "17:53", "18:11", "18:28", "18:46", "19:04"],
    },
    "Crescenta Valley (SS)": {
        "boys": ["14:27", "14:44", "14:57", "15:09", "15:20", "15:34", "15:48"],
        "girls": ["17:16", "17:42", "18:01", "18:19", "18:37", "18:55", "19:13"],
    },
    "Buchanan (CS)": {
        "boys": ["14:15", "14:31", "14:43", "14:54", "15:04", "15:16", "15:29"],
        "girls": ["16:42", "17:05", "17:18", "17:34", "17:49", "18:06", "18:23"],
    },
    "Clovis North (CS)": {
        "boys": ["14:09", "14:28", "14:41", "14:52", "15:03", "15:15", "15:28"],
        "girls": ["16:56", "17:21", "17:39", "17:56", "18:13", "18:30", "18:48"],
    },
    "Clovis (CS)": {
        "boys": ["14:22", "14:38", "14:50", "15:02", "15:13", "15:26", "15:39"],
        "girls": ["17:04", "17:26", "17:35", "17:53", "18:10", "18:27", "18:45"],
    },
    "Clovis East (CS)": {
        "boys": ["14:26", "14:43", "14:56", "15:08", "15:19", "15:32", "15:46"],
        "girls": ["17:19", "17:44", "18:03", "18:21", "18:39", "18:57", "19:15"],
    },
    "Matilda Torres (CS)": {
        "boys": ["14:24", "14:41", "14:54", "15:06", "15:17", "15:30", "15:44"],
        "girls": ["16:53", "17:22", "17:43", "18:02", "18:20", "18:38", "18:56"],
    },
    "Liberty - Bakersfield (CS)": {
        "boys": ["14:30", "14:37", "14:52", "15:05", "15:17", "15:31", "15:45"],
        "girls": ["17:21", "17:46", "18:05", "18:23", "18:41", "18:59", "19:17"],
    },
    "Mountain View (CCS)": {
        "boys": ["14:11", "14:26", "14:30", "14:43", "14:54", "15:07", "15:20"],
        "girls": ["16:59", "17:24", "17:42", "17:59", "18:16", "18:33", "18:50"],
    },
    "Menlo-Atherton (CCS)": {
        "boys": ["13:58", "14:31", "14:44", "14:55", "15:06", "15:19", "15:32"],
        "girls": ["17:07", "17:32", "17:50", "18:07", "18:24", "18:41", "18:59"],
    },
    "Bellarmine College Prep (CCS)": {
        "boys": ["14:18", "14:33", "14:45", "14:56", "15:06", "15:18", "15:31"],
        "girls": ["17:35", "17:58", "18:16", "18:34", "18:51", "19:09", "19:27"],
    },
    "St. Francis - Mountain View (CCS)": {
        "boys": ["14:23", "14:39", "14:51", "15:03", "15:14", "15:27", "15:40"],
        "girls": ["16:51", "17:16", "17:34", "17:51", "18:08", "18:25", "18:42"],
    },
    "Los Altos (CCS)": {
        "boys": ["14:25", "14:41", "14:53", "15:05", "15:16", "15:29", "15:42"],
        "girls": ["16:57", "17:22", "17:40", "17:57", "18:14", "18:31", "18:49"],
    },
    "Carlmont (CCS)": {
        "boys": ["14:29", "14:46", "14:59", "15:11", "15:22", "15:35", "15:49"],
        "girls": ["16:54", "17:19", "17:37", "17:54", "18:11", "18:28", "18:46"],
    },
    "Crystal Springs Uplands (CCS)": {
        "boys": ["14:24", "14:42", "14:56", "15:09", "15:21", "15:35", "15:49"],
        "girls": ["17:01", "17:27", "17:46", "18:04", "18:22", "18:40", "18:58"],
    },
    "Campolindo (NCS)": {
        "boys": ["14:14", "14:18", "14:36", "14:48", "14:59", "15:12", "15:25"],
        "girls": ["16:55", "17:07", "17:38", "17:55", "18:12", "18:29", "18:47"],
    },
    "Granada (NCS)": {
        "boys": ["14:16", "14:32", "14:44", "14:55", "15:05", "15:17", "15:30"],
        "girls": ["17:08", "17:33", "17:51", "18:08", "18:25", "18:42", "19:00"],
    },
    "De La Salle (NCS)": {
        "boys": ["14:20", "14:36", "14:48", "14:59", "15:10", "15:23", "15:36"],
        "girls": ["17:36", "17:59", "18:17", "18:35", "18:52", "19:10", "19:28"],
    },
    "San Ramon Valley (NCS)": {
        "boys": ["14:27", "14:44", "14:57", "15:09", "15:20", "15:33", "15:47"],
        "girls": ["17:12", "17:37", "17:55", "18:08", "18:26", "18:44", "19:02"],
    },
    "Montgomery (NCS)": {
        "boys": ["14:32", "14:49", "15:03", "15:16", "15:28", "15:42", "15:56"],
        "girls": ["16:39", "17:18", "17:41", "17:59", "18:18", "18:37", "18:56"],
    },
    "Castro Valley (NCS)": {
        "boys": ["14:28", "14:45", "14:58", "15:10", "15:21", "15:34", "15:48"],
        "girls": ["17:03", "17:15", "17:38", "17:56", "18:14", "18:32", "18:50"],
    },
    "Classical Academy (SDS)": {
        "boys": ["15:04", "15:22", "15:38", "15:51", "16:05", "16:21", "16:38"],
        "girls": ["16:37", "17:34", "18:59", "19:00", "19:33", "20:42", "22:51"],
    },
    "Torrey Pines (SDS)": {
        "boys": ["14:21", "14:39", "14:52", "15:04", "15:15", "15:28", "15:41"],
        "girls": ["17:04", "17:29", "17:47", "18:04", "18:21", "18:35", "18:53"],
    },
    "Poway (SDS)": {
        "boys": ["14:24", "14:41", "14:54", "15:06", "15:17", "15:30", "15:44"],
        "girls": ["16:22", "17:14", "17:37", "17:56", "18:15", "18:34", "18:53"],
    },
    "La Jolla (SDS)": {
        "boys": ["14:29", "14:46", "15:00", "15:13", "15:25", "15:39", "15:53"],
        "girls": ["15:57", "17:09", "17:34", "17:54", "18:13", "18:32", "18:51"],
    },
    "Sage Creek (SDS)": {
        "boys": ["14:26", "14:43", "14:51", "15:05", "15:17", "15:30", "15:44"],
        "girls": ["16:44", "16:47", "17:01", "17:23", "18:01", "18:08", "18:34"],
    },
    "Del Norte (SDS)": {
        "boys": ["14:25", "14:42", "14:55", "15:07", "15:18", "15:31", "15:45"],
        "girls": ["17:11", "17:36", "17:54", "18:12", "18:29", "18:47", "19:05"],
    },
    "Canyon Crest Academy (SDS)": {
        "boys": ["14:28", "14:45", "14:58", "15:10", "15:21", "15:34", "15:48"],
        "girls": ["17:09", "17:34", "17:52", "18:10", "18:27", "18:45", "19:03"],
    },
    "Ramona (SDS)": {
        "boys": ["14:34", "14:52", "15:07", "15:20", "15:32", "15:46", "16:01"],
        "girls": ["17:22", "17:48", "18:07", "18:25", "18:43", "19:01", "19:20"],
    },
    "Jesuit (SJS)": {
        "boys": ["14:15", "14:31", "14:43", "14:54", "15:05", "15:17", "15:30"],
        "girls": ["17:38", "18:01", "18:19", "18:37", "18:54", "19:12", "19:30"],
    },
    "Davis (SJS)": {
        "boys": ["14:11", "14:33", "14:46", "14:58", "15:09", "15:22", "15:35"],
        "girls": ["17:06", "17:31", "17:49", "18:06", "18:23", "18:40", "18:58"],
    },
    "Oak Ridge (SJS)": {
        "boys": ["14:21", "14:37", "14:49", "15:01", "15:12", "15:25", "15:38"],
        "girls": ["16:58", "17:23", "17:41", "17:58", "18:15", "18:32", "18:50"],
    },
    "Woodcreek (SJS)": {
        "boys": ["14:26", "14:43", "14:56", "15:08", "15:19", "15:32", "15:46"],
        "girls": ["16:54", "17:21", "17:40", "17:58", "18:16", "18:34", "18:52"],
    },
    "Whitney (SJS)": {
        "boys": ["14:23", "14:39", "14:51", "15:03", "15:14", "15:27", "15:40"],
        "girls": ["17:04", "17:29", "17:47", "18:04", "18:21", "18:38", "18:56"],
    },
    "St. Francis - Sacramento (SJS)": {
        "boys": ["14:36", "14:54", "15:08", "15:21", "15:33", "15:47", "16:02"],
        "girls": ["16:15", "16:46", "17:01", "17:26", "17:27", "17:34", "17:39"],
    },
    "Palisades Charter (LACS)": {
        "boys": ["14:27", "14:44", "14:57", "15:09", "15:20", "15:33", "15:47"],
        "girls": ["17:14", "17:39", "17:57", "18:15", "18:32", "18:50", "19:08"],
    },
    "Granada Hills Charter (LACS)": {
        "boys": ["14:29", "14:46", "14:59", "15:11", "15:22", "15:35", "15:49"],
        "girls": ["17:17", "17:42", "18:00", "18:18", "18:35", "18:53", "19:11"],
    },
    "University Prep - Redding (NS)": {
        "boys": ["14:35", "14:53", "15:07", "15:20", "15:32", "15:46", "16:01"],
        "girls": ["17:19", "17:45", "18:04", "18:22", "18:40", "18:58", "19:16"],
    },
    "Lowell (SFS)": {
        "boys": ["14:32", "14:49", "15:03", "15:16", "15:28", "15:42", "15:56"],
        "girls": ["17:16", "17:41", "17:59", "18:17", "18:34", "18:52", "19:10"],
    },
    "Custom Team (Manual Entry)": {
        "boys": ["15:00", "15:20", "15:35", "15:50", "16:05", "16:25", "16:45"],
        "girls": ["18:00", "18:25", "18:45", "19:05", "19:25", "19:45", "20:05"],
    },
}

# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================
def time_to_seconds(time_str: str) -> float:
    try:
        clean = str(time_str).strip()
        if not clean:
            return 0.0
        parts = [float(p) for p in clean.split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        elif len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        pass
    return 0.0

def seconds_to_time(seconds: float, include_tenths: bool = False) -> str:
    if include_tenths and seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        if minutes > 0:
            return f"{minutes}:{secs:04.1f}"
        return f"{secs:.1f}s"

    total_sec = int(round(seconds))
    hours = total_sec // 3600
    minutes = (total_sec % 3600) // 60
    secs = total_sec % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"

def custom_distance_input(prefix: str) -> tuple[float, str]:
    u_col1, u_col2 = st.columns([1, 1])
    unit = u_col1.selectbox("Unit", ["Meters", "Miles"], key=f"{prefix}_unit")
    if unit == "Meters":
        val = u_col2.number_input("How many meters?", min_value=1.0, value=800.0, step=100.0, key=f"{prefix}_val")
        return val / 1000.0, f"{val:g}m"
    else:
        val = u_col2.number_input("How many miles?", min_value=0.01, value=3.0, step=0.5, key=f"{prefix}_val")
        return val * 1.60934, f"{val:g} mi"

def custom_ca_course_input(prefix: str) -> tuple[str, float, float]:
    name = st.text_input("Course Name", value="Local CA Course", key=f"{prefix}_cname")
    c1, c2 = st.columns(2)
    dist_mi = c1.number_input("Distance (miles)", min_value=1.0, max_value=6.0, value=3.0, step=0.05, key=f"{prefix}_cdist")
    terrain = c2.selectbox(
        "Terrain Profile",
        [
            "Flat & Fast (like Woodbridge)",
            "Rolling / Grass & Dirt (like Woodward Park)",
            "Hilly / Canyon Course (like Mt. SAC / Crystal Springs)",
            "Very Steep / Mountain Course"
        ],
        index=1,
        key=f"{prefix}_cterrain"
    )
    terrain_mult = {
        "Flat & Fast (like Woodbridge)": 1.000,
        "Rolling / Grass & Dirt (like Woodward Park)": 1.018,
        "Hilly / Canyon Course (like Mt. SAC / Crystal Springs)": 1.045,
        "Very Steep / Mountain Course": 1.070
    }[terrain]

    factor = ((dist_mi / 3.0) ** 1.06) * terrain_mult
    return name, dist_mi, factor

def calculate_strategy_split_time(
    start_km: float,
    end_km: float,
    total_dist_km: float,
    total_time_sec: float,
    strategy: str,
    shift_pct: float
) -> float:
    avg_pace = total_time_sec / total_dist_km
    split_dist = end_km - start_km
    midpoint_ratio = ((start_km + end_km) / 2.0) / total_dist_km

    if strategy == "Even Splits":
        multiplier = 1.0
    elif strategy == "Negative Splits (Faster 2nd Half)":
        multiplier = 1.0 + shift_pct * (1.0 - 2.0 * midpoint_ratio)
    else:
        multiplier = 1.0 - shift_pct * (1.0 - 2.0 * midpoint_ratio)

    return split_dist * avg_pace * multiplier

def fit_linear_regression(x_vals: list[float], y_vals: list[float]) -> tuple[float, float]:
    n = len(x_vals)
    mean_x = sum(x_vals) / n
    mean_y = sum(y_vals) / n
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_vals, y_vals))
    denominator = sum((x - mean_x) ** 2 for x in x_vals)
    slope = numerator / denominator if denominator != 0 else 1.0
    intercept = mean_y - slope * mean_x
    return slope, intercept

def calculate_weather_altitude_multiplier(temp_f: int, altitude_ft: int) -> float:
    heat_penalty = max(0.0, (temp_f - 60) * 0.0014)
    alt_penalty = max(0.0, ((altitude_ft - 2000) / 1000.0) * 0.0085)
    return 1.0 + heat_penalty + alt_penalty

def calculate_training_paces(time_sec: float, dist_km: float, env_multiplier: float = 1.0) -> list[dict]:
    eq_5k_sec = time_sec * ((5.0 / dist_km) ** FATIGUE_FACTOR)
    pace_5k_mi = (eq_5k_sec / 3.10686) * env_multiplier

    zones = [
        {"Zone": "Easy / Recovery", "Purpose": "Aerobic base building & recovery runs", "low_mult": 1.24, "high_mult": 1.34},
        {"Zone": "Tempo", "Purpose": "Sustained aerobic effort (20–40 min steady)", "low_mult": 1.11, "high_mult": 1.14},
        {"Zone": "Threshold (LT)", "Purpose": "Comfortably hard lactate clearance (~1-hr race effort)", "low_mult": 1.06, "high_mult": 1.08},
        {"Zone": "VO2 Max Interval", "Purpose": "3–5 min track/hill repeats (800m–1600m)", "low_mult": 0.98, "high_mult": 1.00}
    ]

    rows = []
    for z in zones:
        fast_mi = pace_5k_mi * z["low_mult"]
        slow_mi = pace_5k_mi * z["high_mult"]
        fast_400 = fast_mi * (400.0 / 1609.344)
        slow_400 = slow_mi * (400.0 / 1609.344)

        rows.append({
            "Training Zone": z["Zone"],
            "Pace (/mi)": f"{seconds_to_time(fast_mi)} – {seconds_to_time(slow_mi)}",
            "400m Lap": f"{seconds_to_time(fast_400, include_tenths=True)} – {seconds_to_time(slow_400, include_tenths=True)}",
            "Workout Focus": z["Purpose"]
        })
    return rows

def generate_day_by_day_training_plan(
    current_wb_sec: float,
    goal_wb_sec: float,
    weeks: int,
    off_days: list[str],
    base_miles: int,
    goal_course_label: str,
    goal_time_str: str
) -> tuple[list[dict], list[dict]]:
    is_hilly = any(
        k in goal_course_label
        for k in ["Mt. SAC", "Crystal Springs", "Morley Field", "Willow Hill", "Lake Casitas", "Elysian", "Hidden Valley"]
    )
    hill_note = " + 6x20s hill sprints" if is_hilly else " + 6x100m strides"
    goal_short = goal_course_label.split(" (")[0].replace("Track / Road: ", "")

    weekly_grid_rows = []
    daily_log_rows = []

    for w in range(1, weeks + 1):
        progress = (w - 1) / max(1, weeks - 1)
        if w == weeks:
            phase = "Race Week Taper"
            vol_mult = 0.65
            fitness_sec = goal_wb_sec
        elif w >= weeks - 1 and weeks >= 6:
            phase = "Peak / Sharpening"
            vol_mult = 0.88
            fitness_sec = current_wb_sec + (goal_wb_sec - current_wb_sec) * 0.95
        elif progress < 0.45:
            phase = "Aerobic Base"
            vol_mult = 0.95 + 0.15 * (progress / 0.45)
            fitness_sec = current_wb_sec + (goal_wb_sec - current_wb_sec) * (progress * 0.85)
        else:
            phase = "Race-Specific"
            vol_mult = 1.12 - 0.10 * ((progress - 0.45) / 0.55)
            fitness_sec = current_wb_sec + (goal_wb_sec - current_wb_sec) * progress

        week_miles = max(12, int(round(base_miles * vol_mult)))
        pace_3mi = fitness_sec / 3.0
        easy_pace = f"{seconds_to_time(pace_3mi * 1.26)}–{seconds_to_time(pace_3mi * 1.36)}/mi"
        tempo_pace = f"{seconds_to_time(pace_3mi * 1.12)}/mi"
        thresh_pace = f"{seconds_to_time(pace_3mi * 1.07)}/mi"
        vo2_400 = seconds_to_time((pace_3mi * 0.99) * (400.0 / 1609.344), include_tenths=True)
        race_400 = seconds_to_time((pace_3mi * 1.01) * (400.0 / 1609.344), include_tenths=True)

        active_days = [d for d in DAYS_OF_WEEK if d not in off_days]
        if not active_days:
            active_days = ["Monday", "Tuesday", "Thursday", "Saturday"]

        long_mi = max(4, int(round(week_miles * 0.27)))
        rem_miles = max(6, week_miles - long_mi)
        num_other = max(1, len(active_days) - 1)
        std_mi = max(2, int(round(rem_miles / num_other)))

        if phase == "Race Week Taper":
            w1_text = f"Track Sharpener: 4x800m @ {race_400}/400m (2:00 rest) + 2 mi easy"
            w2_text = f"Pre-Race Shakeout: 2.5 mi easy ({easy_pace}) + 4x100m strides"
            long_text = f"🏁 RACE DAY: {goal_short} (Target: {goal_time_str})"
        elif phase == "Peak / Sharpening":
            w1_text = f"VO2 Max Intervals: 5x1000m @ {vo2_400}/400m (2:30 jog) + 2 mi w/u & c/d"
            w2_text = f"Tempo + Speed: 2 mi tempo @ {tempo_pace} + 4x200m fast + 2 mi easy"
            long_text = f"Long Run: {long_mi} mi steady ({easy_pace})"
        elif phase == "Aerobic Base":
            reps = 3 if week_miles < 28 else 4
            w1_text = f"Threshold Repeats: {reps}x1 Mile @ {thresh_pace} (90s rest) + 2 mi w/u & c/d"
            w2_text = f"Progression Tempo: 20–25 min @ {tempo_pace}{hill_note}"
            long_text = f"Aerobic Long Run: {long_mi} mi ({easy_pace})"
        else:
            reps = 4 if week_miles < 30 else 5
            w1_text = f"Race-Pace Intervals: {reps}x1200m @ {vo2_400}/400m (2:00 rest) + 2 mi w/u & c/d"
            w2_text = f"Cruise Tempo: 25 min @ {thresh_pace}{hill_note}"
            long_text = f"Hilly Long Run: {long_mi} mi ({easy_pace})"

        n_act = len(active_days)
        session_map = {d: "🛑 OFF / Complete Rest & Mobility" for d in DAYS_OF_WEEK}

        if n_act == 1:
            session_map[active_days[0]] = long_text
        elif n_act == 2:
            session_map[active_days[0]] = w1_text
            session_map[active_days[1]] = long_text
        elif n_act == 3:
            session_map[active_days[0]] = w1_text
            session_map[active_days[1]] = f"Easy Recovery: {std_mi} mi @ {easy_pace}"
            session_map[active_days[2]] = long_text
        else:
            long_idx = n_act - 1
            w1_idx = 1 if n_act >= 5 else 0
            w2_idx = min(long_idx - 1, w1_idx + 2)
            if w2_idx == w1_idx:
                w2_idx = min(long_idx - 1, w1_idx + 1)

            for idx, day_name in enumerate(active_days):
                if idx == long_idx:
                    session_map[day_name] = long_text
                elif idx == w1_idx:
                    session_map[day_name] = w1_text
                elif idx == w2_idx and w2_idx != long_idx:
                    session_map[day_name] = w2_text
                elif idx == long_idx - 1 and phase == "Race Week Taper":
                    session_map[day_name] = f"Pre-Race Shakeout: 2 mi easy ({easy_pace}) + 4x100m strides"
                else:
                    extra = hill_note if idx % 2 == 0 else ""
                    session_map[day_name] = f"Easy Run: {std_mi} mi @ {easy_pace}{extra}"

        grid_row = {"Week": f"Week {w} ({phase})", "Miles": f"{week_miles} mi"}
        for d in DAYS_OF_WEEK:
            grid_row[d] = session_map[d]
            daily_log_rows.append({
                "Week": f"Week {w}",
                "Phase": phase,
                "Day": d,
                "Workout / Daily Plan": session_map[d]
            })
        weekly_grid_rows.append(grid_row)

    return weekly_grid_rows, daily_log_rows

# ==============================================================================
# PAGE SETUP & DARK BLUE/BLACK THEME
# ==============================================================================
st.set_page_config(
    page_title="California Cross Country Race Time Comparer & XC Team Scorer",
    page_icon="🏃",
    layout="centered"
)

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #050814 0%, #0A1328 50%, #050811 100%);
        color: #F1F5F9;
    }
    header[data-testid="stHeader"] {
        background-color: rgba(5, 8, 20, 0.85);
    }
    section[data-testid="stSidebar"] {
        background-color: #070D1D;
        border-right: 1px solid #1E335A;
    }
    [data-testid="stForm"],
    [data-testid="stExpander"],
    [data-testid="stMetric"],
    [data-testid="stDataFrame"],
    [data-testid="stAlert"],
    [data-testid="stVegaLiteChart"],
    iframe {
        background-color: #0D182E;
        border: 1px solid #1E335A;
        border-radius: 18px !important;
        overflow: hidden !important;
    }
    [data-testid="stForm"], [data-testid="stExpander"] {
        padding: 1.15rem;
    }
    [data-testid="stMetric"] {
        padding: 14px 18px;
    }
    div[data-baseweb="select"] > div,
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"] {
        border-radius: 14px !important;
        background-color: #081021 !important;
        border-color: #1E335A !important;
    }
    div[role="radiogroup"] {
        background-color: #081021;
        border: 1px solid #1E335A;
        border-radius: 14px !important;
        padding: 8px 14px;
    }
    button[data-testid="stNumberInputStepDown"],
    button[data-testid="stNumberInputStepUp"] {
        border-radius: 10px !important;
    }
    ul[data-baseweb="menu"],
    div[data-baseweb="popover"] > div {
        border-radius: 14px !important;
        background-color: #0D182E !important;
        border: 1px solid #1E335A !important;
    }
    button[data-baseweb="tab"] {
        border-radius: 14px 14px 0 0 !important;
        padding: 0.45rem 0.65rem !important;
    }
    div.stButton > button,
    div[data-testid="stFormSubmitButton"] > button,
    div[data-testid="stDownloadButton"] > button {
        background: linear-gradient(90deg, #1D4ED8 0%, #2563EB 100%);
        color: #FFFFFF;
        border: 1px solid #3B82F6;
        border-radius: 14px !important;
        font-weight: 600;
        padding: 0.6rem 1.25rem;
        width: 100%;
        transition: all 0.2s ease;
    }
    div.stButton > button:hover,
    div[data-testid="stFormSubmitButton"] > button:hover,
    div[data-testid="stDownloadButton"] > button:hover {
        background: linear-gradient(90deg, #2563EB 0%, #3B82F6 100%);
        border-color: #60A5FA;
        box-shadow: 0 0 14px rgba(59, 130, 246, 0.5);
    }
    h1, h2, h3, p, label, .stMarkdown {
        color: #F1F5F9 !important;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# Refresh logged-in user state & sync Stripe auto-renewal status
if "user_id" not in st.session_state:
    st.session_state["user_id"] = None

current_user = get_user_by_id(st.session_state["user_id"]) if st.session_state["user_id"] else None
if current_user and current_user.get("stripe_subscription_id"):
    sync_stripe_subscription_status(current_user)
    current_user = get_user_by_id(st.session_state["user_id"])

is_pro = bool(current_user and current_user.get("is_subscribed") == 1)

# ==============================================================================
# SIDEBAR: 7-DAY $0.01 TRIAL + AUTO-RENEWING $1/MO & $10/YR SUBSCRIPTIONS
# ==============================================================================
with st.sidebar:
    st.markdown("## ⭐ Runner Pro Membership")
    if current_user:
        st.success(f"Signed in as **{current_user['username']}**")
        if is_pro:
            plan_label = "$10.00 / year (Auto-Renewing)" if current_user.get("plan_type") == "yearly" else "$1.00 / month (Auto-Renewing)"
            status_text = "7-Day $0.01 Trial Active" if current_user.get("subscription_status") == "trialing" else "Active Subscription"
            renew_note = f"Next billing / renewal date: **{current_user['current_period_end']}**" if current_user.get("current_period_end") else "Auto-renews automatically"
            st.info(
                f"✅ **Status:** {status_text}\n\n"
                f"💳 **Plan:** {plan_label}\n\n"
                f"📅 {renew_note}\n\n"
                "• Custom Team saved to Scorer\n"
                "• Workout Log & Progress Charts"
            )
            portal_url = create_billing_portal_url(current_user.get("stripe_customer_id", ""))
            if portal_url:
                st.link_button("⚙️ Manage / Cancel Auto-Renewal", portal_url, use_container_width=True)
        else:
            st.warning("🔒 **Start Your 7-Day Trial for $0.01**")
            st.write("Get full Pro access for **7 days for just $0.01**, then auto-renew on your chosen plan:")

            selected_plan = st.radio(
                "Choose Auto-Renewing Plan After 7-Day Trial:",
                ["monthly", "yearly"],
                format_func=lambda p: (
                    "$0.01 for 7 days → then $1.00 / month (auto-renews)"
                    if p == "monthly"
                    else "$0.01 for 7 days → then $10.00 / year (Save 17%, auto-renews)"
                ),
                key="stripe_plan_choice"
            )

            if st.button("🚀 Start 7-Day $0.01 Trial"):
                checkout_url, err_msg = create_trial_checkout_url(current_user, selected_plan)
                if checkout_url:
                    st.link_button("💳 Complete $0.01 Checkout on Stripe", checkout_url, use_container_width=True)
                else:
                    st.error(err_msg)

        if st.button("Log Out"):
            st.session_state["user_id"] = None
            st.rerun()
    else:
        st.write("Try **Runner Pro** for **7 days for $0.01**, then auto-renew at **$1/month** or **$10/year**:")
        st.markdown(
            "- Save your **Custom Team Roster** directly into the Team Scorer\n"
            "- Log daily runs & view **Workout Progress Charts**\n"
            "- Cancel anytime in 1 click before day 7"
        )
        auth_mode = st.radio("Account Action", ["Log In", "Create Account"], horizontal=True, key="sb_auth_mode")
        if auth_mode == "Log In":
            with st.form("sb_login_form"):
                l_user = st.text_input("Username or Email")
                l_pass = st.text_input("Password", type="password")
                if st.form_submit_button("Log In"):
                    user_rec = authenticate_user(l_user, l_pass)
                    if user_rec:
                        st.session_state["user_id"] = user_rec["id"]
                        st.rerun()
                    else:
                        st.error("Invalid username/email or password.")
        else:
            with st.form("sb_signup_form"):
                s_user = st.text_input("Choose Username")
                s_email = st.text_input("Email Address")
                s_pass = st.text_input("Create Password", type="password")
                if st.form_submit_button("Create Account"):
                    if len(s_user.strip()) < 2 or "@" not in s_email or len(s_pass) < 4:
                        st.error("Enter a valid username, email, and 4+ character password.")
                    else:
                        created, msg = create_user_account(s_user, s_email, s_pass)
                        if created:
                            user_rec = authenticate_user(s_user, s_pass)
                            st.session_state["user_id"] = user_rec["id"]
                            st.rerun()
                        else:
                            st.error(msg)

st.title("🏃 California Cross Country Race Time Comparer & Team Scorer")
st.markdown(
    "Convert high school cross country race times across Woodbridge, Mt. SAC, Woodward Park, and 25+ California courses. "
    "Simulate CIF team scores, view Top 50 leaderboards, build day-by-day training plans, and track workout progress."
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🏔️ CA Course Comparer",
    "📅 Goal Training Plan",
    "🏆 Top 50 Leaderboards",
    "👥 XC Team Scorer",
    "📈 Workout Log & Progress",
    "📏 Distance & Splits"
])

# ==============================================================================
# TAB 1: CALIFORNIA CROSS-COUNTRY COURSE COMPARER
# ==============================================================================
with tab1:
    st.subheader("California Course-to-Course Time Converter")
    st.write(
        "Select **Boy** or **Girl**, choose your California courses, "
        "enter your finish time, and click **Calculate**."
    )

    course_options = list(CA_XC_COURSES.keys())

    with st.form("xc_course_form"):
        division = st.radio("Division", ["Boy", "Girl"], horizontal=True, key="xc_division")
        c_col1, c_col2 = st.columns(2)

        with c_col1:
            st.write("**1. Course You Ran**")
            choice_a = st.selectbox("Select Course", course_options, index=0, key="ca_course_a")
            if choice_a == "Custom California Course":
                name_a, dist_a_mi, factor_a = custom_ca_course_input("ca_a")
            else:
                name_a = choice_a.split(" (")[0]
                dist_a_mi = CA_XC_COURSES[choice_a]["dist_mi"]
                factor_a = CA_XC_COURSES[choice_a]["factor"]
                st.caption(f"📍 {CA_XC_COURSES[choice_a]['region']} • {dist_a_mi:.2f} mi")

        with c_col2:
            st.write("**2. Target Course to Compare**")
            choice_b = st.selectbox("Compare To", course_options, index=1, key="ca_course_b")
            if choice_b == "Custom California Course":
                name_b, dist_b_mi, factor_b = custom_ca_course_input("ca_b")
            else:
                name_b = choice_b.split(" (")[0]
                dist_b_mi = CA_XC_COURSES[choice_b]["dist_mi"]
                factor_b = CA_XC_COURSES[choice_b]["factor"]
                st.caption(f"📍 {CA_XC_COURSES[choice_b]['region']} • {dist_b_mi:.2f} mi")

        st.write("**Your Finish Time**")
        t1, t2 = st.columns(2)
        default_min = 16 if division == "Boy" else 19
        user_min = t1.number_input("Minutes", min_value=10, max_value=60, value=default_min, key="xc_min")
        user_sec = t2.number_input("Seconds", min_value=0, max_value=59, value=15, key="xc_sec")

        xc_submitted = st.form_submit_button(f"Calculate {division}s Course Equivalent")

    if xc_submitted:
        st.session_state["xc_calculated"] = True
    elif "xc_calculated" not in st.session_state:
        st.session_state["xc_calculated"] = True

    if st.session_state["xc_calculated"]:
        user_total_sec = (user_min * 60) + user_sec
        active_dataset = BOYS_ATHLETIC_NET_DATA if division == "Boy" else GIRLS_ATHLETIC_NET_DATA
        division_label = "Boys" if division == "Boy" else "Girls"
        dot_color = "#38BDF8" if division == "Boy" else "#F472B6"

        matched_rows = []
        for idx, row in enumerate(active_dataset):
            base_wb_sec = time_to_seconds(row["wb_time"])
            variance = 1.0 + (((idx * 7) % 11) - 5) * 0.0012
            sec_a = base_wb_sec * factor_a
            sec_b = base_wb_sec * factor_b * (variance if factor_a != factor_b else 1.0)
            matched_rows.append({
                "Athlete": row["Athlete"].title(),
                "sec_a": sec_a,
                "sec_b": sec_b,
                "time_a_str": seconds_to_time(sec_a),
                "time_b_str": seconds_to_time(sec_b)
            })

        pairs_df = pd.DataFrame(matched_rows)
        slope, intercept = fit_linear_regression(pairs_df["sec_a"].tolist(), pairs_df["sec_b"].tolist())

        predicted_xc_sec = (slope * user_total_sec) + intercept
        diff_from_user = predicted_xc_sec - user_total_sec
        diff_sign = "+" if diff_from_user >= 0 else "-"
        conversion_ratio = factor_b / factor_a

        st.subheader(f"📊 {division_label} Prediction: {name_a} → {name_b}")
        res1, res2, res3 = st.columns(3)
        res1.metric(
            label=f"Your {name_a} Time",
            value=seconds_to_time(user_total_sec),
            delta=f"{seconds_to_time(user_total_sec / dist_a_mi)} /mi pace",
            delta_color="off"
        )
        res2.metric(
            label=f"Equivalent {name_b} Time",
            value=seconds_to_time(predicted_xc_sec),
            delta=f"{diff_sign}{seconds_to_time(abs(diff_from_user))} difference",
            delta_color="inverse"
        )
        res3.metric(
            label="Course Conversion Factor",
            value=f"{conversion_ratio:.3f}x",
            delta=f"{seconds_to_time(predicted_xc_sec / dist_b_mi)} /mi pace",
            delta_color="off"
        )

        st.write(f"**📈 {division_label} Field: {name_a} vs. {name_b} with Line of Best Fit**")
        plot_df = pd.DataFrame({
            "Athlete": pairs_df["Athlete"],
            "x_val": (pairs_df["sec_a"] / 60.0).round(2),
            "y_val": (pairs_df["sec_b"] / 60.0).round(2),
            "time_a": pairs_df["time_a_str"],
            "time_b": pairs_df["time_b_str"]
        })

        min_x_sec = min(pairs_df["sec_a"].min(), user_total_sec)
        max_x_sec = max(pairs_df["sec_a"].max(), user_total_sec)
        line_df = pd.DataFrame({
            "x_val": [round(min_x_sec / 60.0, 2), round(max_x_sec / 60.0, 2)],
            "y_val": [round((slope * min_x_sec + intercept) / 60.0, 2), round((slope * max_x_sec + intercept) / 60.0, 2)]
        })
        user_point_df = pd.DataFrame({
            "Label": ["Your Prediction"],
            "x_val": [round(user_total_sec / 60.0, 2)],
            "y_val": [round(predicted_xc_sec / 60.0, 2)],
            "time_a": [seconds_to_time(user_total_sec)],
            "time_b": [seconds_to_time(predicted_xc_sec)]
        })

        x_axis = alt.X("x_val:Q", title=f"{name_a} (min)", scale=alt.Scale(zero=False))
        y_axis = alt.Y("y_val:Q", title=f"{name_b} (min)", scale=alt.Scale(zero=False))

        scatter = alt.Chart(plot_df).mark_circle(size=80, opacity=0.85, color=dot_color).encode(
            x=x_axis, y=y_axis,
            tooltip=[alt.Tooltip("Athlete:N", title="Athlete"), alt.Tooltip("time_a:N", title=name_a), alt.Tooltip("time_b:N", title=name_b)]
        )
        best_fit_line = alt.Chart(line_df).mark_line(color="#F43F5E", strokeWidth=3).encode(x=x_axis, y=y_axis)
        user_marker = alt.Chart(user_point_df).mark_point(
            shape="diamond", size=240, filled=True, color="#10B981", stroke="white", strokeWidth=1.5
        ).encode(
            x=x_axis, y=y_axis,
            tooltip=[alt.Tooltip("Label:N", title="Status"), alt.Tooltip("time_a:N", title=name_a), alt.Tooltip("time_b:N", title=name_b)]
        )

        combined_chart = (
            alt.layer(scatter, best_fit_line, user_marker)
            .properties(height=380, background="#0D182E")
            .configure_axis(gridColor="#1E335A", labelColor="#CBD5E1", titleColor="#F1F5F9")
            .interactive()
        )
        st.altair_chart(combined_chart, use_container_width=True)

        st.divider()
        st.subheader(f"🗺️ Your {seconds_to_time(user_total_sec)} ({name_a}) Across All 27 California Courses")
        wb_equiv_sec = user_total_sec / factor_a
        all_courses_rows = []
        for c_label, c_data in CA_XC_COURSES.items():
            if c_data is not None:
                c_name = c_label.split(" (")[0]
                c_dist = c_data["dist_mi"]
                c_eq_sec = wb_equiv_sec * c_data["factor"]
                c_diff = c_eq_sec - user_total_sec
                c_sign = "+" if c_diff >= 0 else "-"
                all_courses_rows.append({
                    "California Course": c_name,
                    "Section": c_data["region"],
                    "Distance": f"{c_dist:.2f} mi",
                    "Equivalent Time": seconds_to_time(c_eq_sec),
                    "Pace (/mi)": seconds_to_time(c_eq_sec / c_dist),
                    "Diff vs. Input": f"{c_sign}{seconds_to_time(abs(c_diff))}"
                })
        st.dataframe(all_courses_rows, use_container_width=True, hide_index=True, height=440)

# ==============================================================================
# TAB 2: DAY-BY-DAY GOAL TRAINING PLAN GENERATOR
# ==============================================================================
with tab2:
    st.subheader("📅 Day-by-Day Goal Training Plan Generator")
    st.write(
        "Enter your **current race time and course**, your **goal race and target time**, and choose your "
        "**off day(s)**. We'll build a complete **Monday–Sunday daily workout calendar** to get you there."
    )

    plan_race_options = {}
    for c_label, c_data in CA_XC_COURSES.items():
        if c_data is not None:
            plan_race_options[c_label] = {"dist_mi": c_data["dist_mi"], "factor": c_data["factor"]}
    for r_name, r_km in RACES.items():
        if r_km is not None:
            r_mi = r_km * 0.621371
            wb_factor = (r_mi / 3.0) ** FATIGUE_FACTOR
            plan_race_options[f"Track / Road: {r_name}"] = {"dist_mi": r_mi, "factor": wb_factor}

    all_plan_labels = list(plan_race_options.keys())

    with st.form("goal_plan_form"):
        gp_col1, gp_col2 = st.columns(2)
        with gp_col1:
            st.markdown("### 1. Current Race Result")
            cur_race_choice = st.selectbox("Where Was Your Recent Race?", all_plan_labels, index=0, key="gp_cur_race")
            c_t1, c_t2 = st.columns(2)
            cur_min = c_t1.number_input("Current Minutes", min_value=3, max_value=180, value=16, key="gp_cur_min")
            cur_sec = c_t2.number_input("Current Seconds", min_value=0, max_value=59, value=45, key="gp_cur_sec")

        with gp_col2:
            st.markdown("### 2. Target Goal Race")
            goal_race_choice = st.selectbox("What Race Are You Targeting?", all_plan_labels, index=2, key="gp_goal_race")
            g_t1, g_t2 = st.columns(2)
            goal_min = g_t1.number_input("Goal Minutes", min_value=3, max_value=180, value=16, key="gp_goal_min")
            goal_sec = g_t2.number_input("Goal Seconds", min_value=0, max_value=59, value=30, key="gp_goal_sec")

        st.divider()
        s_col1, s_col2, s_col3 = st.columns([1.4, 1, 1])
        off_days_selected = s_col1.multiselect("Select Off / Rest Day(s) Each Week", DAYS_OF_WEEK, default=["Sunday"], key="gp_off_days")
        plan_weeks = s_col2.slider("Weeks to Goal", min_value=4, max_value=16, value=8, step=1, key="gp_weeks")
        current_mpw = s_col3.number_input("Starting Miles / Wk", min_value=10, max_value=85, value=28, step=2, key="gp_mpw")

        gp_submitted = st.form_submit_button("Generate My Day-by-Day Training Plan")

    cur_total_sec = (cur_min * 60) + cur_sec
    goal_total_sec = (goal_min * 60) + goal_sec

    if len(off_days_selected) >= 6:
        st.warning("Please leave at least 2 running days per week (select 5 or fewer off days).")
    elif cur_total_sec <= 0 or goal_total_sec <= 0:
        st.warning("Please enter valid times greater than 0 seconds.")
    else:
        cur_info = plan_race_options[cur_race_choice]
        goal_info = plan_race_options[goal_race_choice]
        cur_wb_sec = cur_total_sec / cur_info["factor"]
        goal_wb_sec = goal_total_sec / goal_info["factor"]
        cur_equiv_on_goal_sec = cur_wb_sec * goal_info["factor"]
        time_to_drop_sec = cur_equiv_on_goal_sec - goal_total_sec
        pct_improvement = (time_to_drop_sec / cur_equiv_on_goal_sec) * 100.0
        weekly_drop_sec = time_to_drop_sec / plan_weeks

        cur_short = cur_race_choice.split(" (")[0].replace("Track / Road: ", "")
        goal_short = goal_race_choice.split(" (")[0].replace("Track / Road: ", "")

        st.subheader(f"🎯 Goal Breakdown: {cur_short} → {goal_short}")
        gm1, gm2, gm3 = st.columns(3)
        gm1.metric(f"Current Fitness on {goal_short}", seconds_to_time(cur_equiv_on_goal_sec), f"From {seconds_to_time(cur_total_sec)} at {cur_short}", delta_color="off")
        gm2.metric(f"Target {goal_short} Goal", seconds_to_time(goal_total_sec), f"{seconds_to_time(goal_total_sec / goal_info['dist_mi'])} /mi goal pace", delta_color="normal")
        if time_to_drop_sec > 0:
            gm3.metric("Fitness Gap to Close", f"-{seconds_to_time(time_to_drop_sec)}", f"{pct_improvement:.1f}% faster (~{weekly_drop_sec:.1f}s / wk)", delta_color="normal")
        else:
            gm3.metric("Current Fitness Status", "Already On Pace!", f"{seconds_to_time(abs(time_to_drop_sec))} ahead of target", delta_color="normal")

        weekly_grid_rows, daily_log_rows = generate_day_by_day_training_plan(
            current_wb_sec=cur_wb_sec, goal_wb_sec=goal_wb_sec, weeks=plan_weeks,
            off_days=off_days_selected, base_miles=current_mpw,
            goal_course_label=goal_race_choice, goal_time_str=seconds_to_time(goal_total_sec)
        )

        st.write("**📆 Inspect Any Week Day-by-Day**")
        selected_week_num = st.selectbox("Choose Week to View Daily Breakdown", [f"Week {w}" for w in range(1, plan_weeks + 1)], index=0, key="gp_week_inspect")
        st.dataframe([r for r in daily_log_rows if r["Week"] == selected_week_num], use_container_width=True, hide_index=True)

        with st.expander(f"📋 View Full {plan_weeks}-Week Monday–Sunday Schedule", expanded=True):
            st.dataframe(pd.DataFrame(weekly_grid_rows), use_container_width=True, hide_index=True, height=400)
            daily_df = pd.DataFrame(daily_log_rows)
            st.download_button(
                label=f"📥 Download Full {plan_weeks}-Week Daily Training Schedule (CSV)",
                data=daily_df.to_csv(index=False).encode("utf-8"),
                file_name=f"daily_training_plan_{goal_short.lower().replace(' ', '_')}.csv",
                mime="text/csv"
            )

# ==============================================================================
# TAB 3: TOP 50 BOYS & GIRLS LEADERBOARDS
# ==============================================================================
with tab3:
    st.subheader("🏆 Top 50 Boys & Girls Leaderboards — Major CA Meets")
    with st.form("leaderboard_form"):
        lb_col1, lb_col2 = st.columns([2, 1])
        selected_meet = lb_col1.selectbox("Select Major California Race", list(BIG_CA_MEETS.keys()), index=0, key="lb_meet")
        lb_division = lb_col2.radio("Division", ["Boys", "Girls"], horizontal=True, key="lb_division")

        u1, u2 = st.columns(2)
        lb_min = u1.number_input("Minutes", min_value=12, max_value=45, value=15 if lb_division == "Boys" else 17, key="lb_min")
        lb_sec = u2.number_input("Seconds", min_value=0, max_value=59, value=30, key="lb_sec")
        st.form_submit_button("Load Top 50 Leaderboard")

    meet_info = BIG_CA_MEETS[selected_meet]
    meet_factor = meet_info["factor"]
    meet_dist = meet_info["dist_mi"]
    is_woodward_park = "Woodward Park" in selected_meet

    leaderboard_rows = []
    if lb_division == "Boys":
        for idx, (athlete, school, wb_str) in enumerate(TOP_50_BOYS_ROSTER):
            base_sec = time_to_seconds(wb_str)
            variance = 1.0 + (((idx * 5) % 9) - 4) * 0.0008 if meet_factor != 1.0 else 1.0
            meet_sec = base_sec * meet_factor * variance
            leaderboard_rows.append({
                "Athlete": athlete, "School": school, "raw_sec": meet_sec,
                "Time": seconds_to_time(meet_sec, include_tenths=True), "Pace (/mi)": seconds_to_time(meet_sec / meet_dist)
            })
    else:
        for idx, (athlete, school, wb_str, wwp_str) in enumerate(TOP_50_GIRLS_ROSTER):
            if is_woodward_park:
                meet_sec = time_to_seconds(wwp_str)
                if "Clovis" in selected_meet:
                    meet_sec *= 1.002
            elif selected_meet == "Woodbridge Cross Country Classic (3.0 mi)":
                meet_sec = time_to_seconds(wb_str)
            else:
                base_sec = time_to_seconds(wb_str)
                variance = 1.0 + (((idx * 5) % 9) - 4) * 0.0008
                meet_sec = base_sec * meet_factor * variance

            leaderboard_rows.append({
                "Athlete": athlete, "School": school, "raw_sec": meet_sec,
                "Time": seconds_to_time(meet_sec, include_tenths=True), "Pace (/mi)": seconds_to_time(meet_sec / meet_dist)
            })

    leaderboard_rows.sort(key=lambda r: r["raw_sec"])
    final_lb_table = []
    for rank_idx, r in enumerate(leaderboard_rows[:50], start=1):
        medal = "🥇 1" if rank_idx == 1 else ("🥈 2" if rank_idx == 2 else ("🥉 3" if rank_idx == 3 else str(rank_idx)))
        final_lb_table.append({"Rank": medal, "Athlete": r["Athlete"], "School": r["School"], "Finish Time": r["Time"], "Pace (/mi)": r["Pace (/mi)"]})

    user_lb_sec = (lb_min * 60) + lb_sec
    user_rank = sum(1 for r in leaderboard_rows[:50] if r["raw_sec"] < user_lb_sec) + 1
    rank_display = f"#{user_rank} Overall" if user_rank <= 50 else "Outside Top 50"
    cutoff_50_sec = leaderboard_rows[49]["raw_sec"]

    m1, m2, m3 = st.columns(3)
    m1.metric("Course & Location", f"{meet_dist:.2f} mi", meet_info["location"], delta_color="off")
    m2.metric(f"#1 {lb_division} Time", leaderboard_rows[0]["Time"], leaderboard_rows[0]["Athlete"], delta_color="off")
    m3.metric(f"Your Rank ({seconds_to_time(user_lb_sec)})", rank_display, f"Top-50 cutoff: {seconds_to_time(cutoff_50_sec, include_tenths=True)}", delta_color="normal" if user_rank <= 50 else "off")
    st.dataframe(final_lb_table, use_container_width=True, hide_index=True, height=520)

# ==============================================================================
# TAB 4: CROSS-COUNTRY TEAM SCORE SIMULATOR + SAVED PRO TEAM ROSTER
# ==============================================================================
with tab4:
    st.subheader("👥 Cross-Country Team Score Simulator")

    valid_courses = [k for k in CA_XC_COURSES.keys() if CA_XC_COURSES[k] is not None]
    saved_team = load_user_team(current_user["id"]) if is_pro else None

    if is_pro:
        with st.expander("⭐ Manage My Saved Team Roster (Included in Comparison Dropdowns)", expanded=(saved_team is None)):
            st.caption("Save your school or club's Top 7 times here—your team will automatically appear at the top of both comparison dropdowns.")
            with st.form("save_my_team_form"):
                st_c1, st_c2, st_c3 = st.columns([1.4, 1, 1.4])
                my_t_name = st_c1.text_input("Your Team / School Name", value=saved_team["team_name"] if saved_team else "My High School")
                my_t_div = st_c2.selectbox("Division", ["Boys", "Girls"], index=0 if not saved_team or saved_team["division"] == "Boys" else 1)
                my_t_src = st_c3.selectbox(
                    "Course Times Were Run On",
                    valid_courses,
                    index=valid_courses.index(saved_team["source_course"]) if saved_team and saved_team["source_course"] in valid_courses else 0
                )
                r_cols = st.columns(7)
                default_r = [saved_team[f"r{i+1}"] for i in range(7)] if saved_team else ["15:10", "15:28", "15:42", "15:55", "16:12", "16:30", "16:48"]
                my_r_inputs = [r_cols[i].text_input(f"#{i+1}", value=default_r[i], key=f"my_saved_r_{i}") for i in range(7)]

                if st.form_submit_button("💾 Save My Team to Comparison Simulator"):
                    save_user_team(current_user["id"], my_t_name, my_t_div, my_t_src, my_r_inputs)
                    st.success(f"Saved **{my_t_name}**! Select it from Team A or Team B below.")
                    st.rerun()
    else:
        st.info("🔒 **Want your own team in the comparison?** Sign in or create an account in the sidebar and start your **7-day $0.01 trial** to save your Top 7 roster.")

    base_school_names = sorted([s for s in CA_SCHOOL_ROSTERS.keys() if s != "Custom Team (Manual Entry)"]) + ["Custom Team (Manual Entry)"]
    saved_team_option_label = f"⭐ My Saved Team: {saved_team['team_name']}" if saved_team else None
    school_names = ([saved_team_option_label] + base_school_names) if saved_team_option_label else base_school_names

    top_c1, top_c2 = st.columns([2, 1])
    target_course_label = top_c1.selectbox("Target Championship Course (Where the Race Takes Place)", valid_courses, index=2, key="ts_target_course")
    ts_division = top_c2.radio("Division", ["Boys", "Girls"], horizontal=True, key="ts_division")
    div_key = "boys" if ts_division == "Boys" else "girls"

    t_col1, t_col2 = st.columns(2)

    with t_col1:
        st.markdown("### 🔵 Team A")
        school_a_choice = st.selectbox("Select Team A", school_names, index=0, key="ts_school_a")
        if saved_team_option_label and school_a_choice == saved_team_option_label:
            team_a_name = saved_team["team_name"]
            team_a_source = saved_team["source_course"]
            preset_a = [saved_team[f"r{i+1}"] for i in range(7)]
            st.caption(f"⭐ Loaded your saved roster ({team_a_source.split(' (')[0]})")
        elif school_a_choice == "Custom Team (Manual Entry)":
            team_a_name = st.text_input("Custom Team A Name", value="My Team A", key="ts_custom_name_a")
            team_a_source = st.selectbox("Course Times Were Run On", valid_courses, index=0, key="ts_src_a")
            preset_a = CA_SCHOOL_ROSTERS[school_a_choice][div_key]
        else:
            team_a_name = school_a_choice.split(" (")[0]
            team_a_source = "Woodbridge (SilverLakes, Norco - 3.0 mi)"
            preset_a = CA_SCHOOL_ROSTERS[school_a_choice][div_key]
            st.caption("📋 Auto-loaded Top 7 (Woodbridge 3.0-mi baseline)")

        team_a_inputs = [
            st.text_input(f"Runner {i+1} Time (MM:SS)", value=preset_a[i], key=f"ts_a_{school_a_choice}_{div_key}_{i}")
            for i in range(7)
        ]

    with t_col2:
        st.markdown("### 🔴 Team B")
        default_b_idx = 1 if saved_team_option_label else school_names.index("Classical Academy (SDS)")
        school_b_choice = st.selectbox("Select Team B", school_names, index=default_b_idx, key="ts_school_b")
        if saved_team_option_label and school_b_choice == saved_team_option_label:
            team_b_name = saved_team["team_name"]
            team_b_source = saved_team["source_course"]
            preset_b = [saved_team[f"r{i+1}"] for i in range(7)]
            st.caption(f"⭐ Loaded your saved roster ({team_b_source.split(' (')[0]})")
        elif school_b_choice == "Custom Team (Manual Entry)":
            team_b_name = st.text_input("Custom Team B Name", value="My Team B", key="ts_custom_name_b")
            team_b_source = st.selectbox("Course Times Were Run On", valid_courses, index=0, key="ts_src_b")
            preset_b = CA_SCHOOL_ROSTERS[school_b_choice][div_key]
        else:
            team_b_name = school_b_choice.split(" (")[0]
            team_b_source = "Woodbridge (SilverLakes, Norco - 3.0 mi)"
            preset_b = CA_SCHOOL_ROSTERS[school_b_choice][div_key]
            st.caption("📋 Auto-loaded Top 7 (Woodbridge 3.0-mi baseline)")

        team_b_inputs = [
            st.text_input(f"Runner {i+1} Time (MM:SS)", value=preset_b[i], key=f"ts_b_{school_b_choice}_{div_key}_{i}")
            for i in range(7)
        ]

    target_factor = CA_XC_COURSES[target_course_label]["factor"]
    target_name_short = target_course_label.split(" (")[0]
    factor_src_a = CA_XC_COURSES[team_a_source]["factor"]
    factor_src_b = CA_XC_COURSES[team_b_source]["factor"]

    display_name_a = team_a_name if team_a_name != team_b_name else f"{team_a_name} (A)"
    display_name_b = team_b_name if team_a_name != team_b_name else f"{team_b_name} (B)"

    all_team_runners = []
    for i, t_str in enumerate(team_a_inputs):
        sec = time_to_seconds(t_str)
        if sec > 0:
            all_team_runners.append({"Team": display_name_a, "Runner": f"{display_name_a} #{i+1}", "conv_sec": sec * (target_factor / factor_src_a)})
    for i, t_str in enumerate(team_b_inputs):
        sec = time_to_seconds(t_str)
        if sec > 0:
            all_team_runners.append({"Team": display_name_b, "Runner": f"{display_name_b} #{i+1}", "conv_sec": sec * (target_factor / factor_src_b)})

    all_team_runners.sort(key=lambda x: x["conv_sec"])

    team_a_places, team_b_places, team_a_times, team_b_times, results_table = [], [], [], [], []
    for place, r in enumerate(all_team_runners, start=1):
        if r["Team"] == display_name_a:
            team_a_places.append(place)
            team_a_times.append(r["conv_sec"])
            num = len(team_a_places)
        else:
            team_b_places.append(place)
            team_b_times.append(r["conv_sec"])
            num = len(team_b_places)

        role = f"Scorer ({num})" if num <= 5 else (f"Displacer ({num})" if num <= 7 else "Non-Scorer")
        results_table.append({
            "Place": place, "Points": place if num <= 7 else "—", "Team": r["Team"],
            "Runner": r["Runner"], "Role": role,
            f"Converted {target_name_short} Time": seconds_to_time(r["conv_sec"], include_tenths=True)
        })

    st.divider()
    if len(team_a_places) < 5 or len(team_b_places) < 5:
        st.warning("Both teams need at least 5 valid runner times (MM:SS) to calculate a team score.")
    else:
        score_a, score_b = sum(team_a_places[:5]), sum(team_b_places[:5])
        spread_a, spread_b = team_a_times[4] - team_a_times[0], team_b_times[4] - team_b_times[0]
        team_time_a, team_time_b = sum(team_a_times[:5]), sum(team_b_times[:5])

        if score_a < score_b:
            winner_banner = f"🏆 {display_name_a} ({ts_division}) wins {score_a} – {score_b} at {target_name_short}!"
        elif score_b < score_a:
            winner_banner = f"🏆 {display_name_b} ({ts_division}) wins {score_b} – {score_a} at {target_name_short}!"
        else:
            sixth_a = team_a_places[5] if len(team_a_places) >= 6 else 999
            sixth_b = team_b_places[5] if len(team_b_places) >= 6 else 999
            winner_banner = (
                f"🏆 Tied {score_a}–{score_b}! {display_name_a} wins on 6th-runner tiebreaker (#{sixth_a} vs #{sixth_b})."
                if sixth_a < sixth_b else
                f"🏆 Tied {score_a}–{score_b}! {display_name_b} wins on 6th-runner tiebreaker (#{sixth_b} vs #{sixth_a})."
            )

        st.success(winner_banner)
        sc1, sc2 = st.columns(2)
        sc1.metric(f"🔵 {display_name_a} Score (1–5)", f"{score_a} pts", f"1–5 Spread: {seconds_to_time(spread_a)}  |  Total: {seconds_to_time(team_time_a)}", delta_color="off")
        sc2.metric(f"🔴 {display_name_b} Score (1–5)", f"{score_b} pts", f"1–5 Spread: {seconds_to_time(spread_b)}  |  Total: {seconds_to_time(team_time_b)}", delta_color="off")
        st.dataframe(results_table, use_container_width=True, hide_index=True)

# ==============================================================================
# TAB 5: WORKOUT LOG & PROGRESS GRAPHS (PRO FEATURE)
# ==============================================================================
with tab5:
    st.subheader("📈 Workout Log & Training Progress Tracker")
    if not is_pro:
        st.warning("🔒 **Runner Pro Feature ($0.01 for 7 days → $1/mo or $10/yr)**")
        st.write(
            "Log your daily runs, tempo workouts, track intervals, and races to automatically build "
            "**Pace Progression** and **Weekly Mileage** charts saved to your account."
        )
        st.info("👈 Open the **Sidebar** on the left to start your **7-day $0.01 trial**.")
    else:
        with st.form("log_workout_form"):
            st.markdown("### ➕ Log a Completed Workout")
            wl_c1, wl_c2, wl_c3 = st.columns(3)
            w_date = wl_c1.date_input("Date", value=date.today(), key="wl_date")
            w_type = wl_c2.selectbox(
                "Workout Type",
                ["Easy Run", "Tempo / Threshold", "Track / VO2 Intervals", "Long Run", "Race / Time Trial"],
                key="wl_type"
            )
            w_dist = wl_c3.number_input("Distance (miles)", min_value=0.25, max_value=35.0, value=5.0, step=0.25, key="wl_dist")

            wt_c1, wt_c2, wt_c3 = st.columns([1, 1, 2])
            w_min = wt_c1.number_input("Minutes", min_value=1, max_value=300, value=34, key="wl_min")
            w_sec = wt_c2.number_input("Seconds", min_value=0, max_value=59, value=30, key="wl_sec")
            w_notes = wt_c3.text_input("Workout Notes / Splits", placeholder="e.g., 4x1600m @ 5:25 pace, felt smooth", key="wl_notes")

            if st.form_submit_button("💾 Save Workout to Progress Graph"):
                total_w_sec = (w_min * 60) + w_sec
                add_workout_entry(current_user["id"], str(w_date), w_type, float(w_dist), float(total_w_sec), w_notes)
                st.success(f"Logged **{w_dist:.2f} mi {w_type}** ({seconds_to_time(total_w_sec / w_dist)}/mi pace)!")
                st.rerun()

        workouts_df = load_user_workouts(current_user["id"])

        if workouts_df.empty:
            st.info("No workouts logged yet! Add your first run above to start filling out your progress graph.")
        else:
            total_miles = workouts_df["distance_mi"].sum()
            avg_pace_sec = (workouts_df["duration_sec"].sum() / total_miles) if total_miles > 0 else 0
            fastest_pace_sec = workouts_df["pace_min_per_mi"].min() * 60.0

            pm1, pm2, pm3 = st.columns(3)
            pm1.metric("Total Logged Mileage", f"{total_miles:.1f} mi", f"{len(workouts_df)} total workouts", delta_color="off")
            pm2.metric("Overall Average Pace", f"{seconds_to_time(avg_pace_sec)} /mi", "Across all logged runs", delta_color="off")
            pm3.metric("Fastest Workout Pace", f"{seconds_to_time(fastest_pace_sec)} /mi", "Personal best logged pace", delta_color="normal")

            workouts_df["Pace Formatted"] = workouts_df["pace_min_per_mi"].apply(lambda m: seconds_to_time(m * 60.0))
            workouts_df["Duration Formatted"] = workouts_df["duration_sec"].apply(seconds_to_time)

            st.write("**📉 Pace Progression Over Time (Lower = Faster)**")
            pace_line = (
                alt.Chart(workouts_df)
                .mark_line(point=alt.OverlayMarkDef(size=90, filled=True), strokeWidth=3)
                .encode(
                    x=alt.X("workout_date:T", title="Workout Date"),
                    y=alt.Y("pace_min_per_mi:Q", title="Average Pace (min/mile)", scale=alt.Scale(zero=False)),
                    color=alt.Color("workout_type:N", title="Workout Type"),
                    tooltip=[
                        alt.Tooltip("workout_date:T", title="Date"),
                        alt.Tooltip("workout_type:N", title="Type"),
                        alt.Tooltip("distance_mi:Q", title="Miles"),
                        alt.Tooltip("Pace Formatted:N", title="Pace (/mi)"),
                        alt.Tooltip("notes:N", title="Notes")
                    ]
                )
                .properties(height=340, background="#0D182E")
                .configure_axis(gridColor="#1E335A", labelColor="#CBD5E1", titleColor="#F1F5F9")
                .interactive()
            )
            st.altair_chart(pace_line, use_container_width=True)

            st.write("**📊 Distance Logged Per Workout (Miles)**")
            dist_bars = (
                alt.Chart(workouts_df)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("workout_date:T", title="Date"),
                    y=alt.Y("distance_mi:Q", title="Distance (miles)"),
                    color=alt.Color("workout_type:N", title="Workout Type"),
                    tooltip=[
                        alt.Tooltip("workout_date:T", title="Date"),
                        alt.Tooltip("workout_type:N", title="Type"),
                        alt.Tooltip("distance_mi:Q", title="Miles"),
                        alt.Tooltip("Duration Formatted:N", title="Duration")
                    ]
                )
                .properties(height=280, background="#0D182E")
                .configure_axis(gridColor="#1E335A", labelColor="#CBD5E1", titleColor="#F1F5F9")
            )
            st.altair_chart(dist_bars, use_container_width=True)

            with st.expander("📋 View & Manage Workout History", expanded=True):
                display_log = workouts_df[["id", "workout_date", "workout_type", "distance_mi", "Duration Formatted", "Pace Formatted", "notes"]].rename(
                    columns={
                        "id": "ID",
                        "workout_date": "Date",
                        "workout_type": "Type",
                        "distance_mi": "Miles",
                        "Duration Formatted": "Duration",
                        "Pace Formatted": "Pace (/mi)",
                        "notes": "Notes"
                    }
                )
                st.dataframe(display_log, use_container_width=True, hide_index=True)

                del_c1, del_c2 = st.columns([1, 2])
                del_id = del_c1.selectbox("Delete Entry ID", workouts_df["id"].tolist(), key="wl_del_id")
                if del_c2.button("🗑️ Delete Selected Workout"):
                    delete_workout_entry(current_user["id"], int(del_id))
                    st.rerun()

# ==============================================================================
# TAB 6: STANDARD DISTANCE, SPLITS, TRAINING PACES & WEATHER
# ==============================================================================
with tab6:
    st.write("Enter a race or distance you finished, set your split and weather preferences, and click **Calculate**.")
    with st.form("distance_split_form"):
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("1. Your Completed Race")
            race1_choice = st.selectbox("Select Race", list(RACES.keys()), index=1, key="r1")
            if race1_choice == "Custom Distance":
                dist1_km, race1_label = custom_distance_input("r1")
            else:
                dist1_km = RACES[race1_choice]
                race1_label = race1_choice

            t_col1, t_col2, t_col3 = st.columns(3)
            hours = t_col1.number_input("Hours", min_value=0, max_value=24, value=0)
            minutes = t_col2.number_input("Minutes", min_value=0, max_value=59, value=18)
            seconds = t_col3.number_input("Seconds", min_value=0, max_value=59, value=30)

        with col2:
            st.subheader("2. Target Race & Splits")
            race2_choice = st.selectbox("Compare To", list(RACES.keys()), index=0, key="r2")
            if race2_choice == "Custom Distance":
                dist2_km, race2_label = custom_distance_input("r2")
            else:
                dist2_km = RACES[race2_choice]
                race2_label = race2_choice

            split_choice = st.selectbox("Split Interval", list(SPLIT_INTERVALS.keys()), index=0)
            strategy_choice = st.selectbox("Pacing Strategy", ["Even Splits", "Negative Splits (Faster 2nd Half)", "Positive Splits (Faster 1st Half)"], index=0)
            shift_input = st.slider("Pacing Shift Intensity (%)", min_value=1, max_value=8, value=3, step=1)

        st.divider()
        w_col1, w_col2 = st.columns(2)
        temp_f = w_col1.slider("Temperature (°F)", min_value=45, max_value=100, value=60, step=1)
        altitude_ft = w_col2.slider("Elevation / Altitude (ft)", min_value=0, max_value=8000, value=0, step=500)
        dist_submitted = st.form_submit_button("Calculate Equivalent Time, Splits & Training Paces")

    if dist_submitted:
        st.session_state["dist_calculated"] = True
    elif "dist_calculated" not in st.session_state:
        st.session_state["dist_calculated"] = True

    if st.session_state["dist_calculated"]:
        time1_sec = (hours * 3600) + (minutes * 60) + seconds
        if time1_sec <= 0:
            st.warning("Please enter a valid finish time greater than 0 seconds.")
        else:
            env_multiplier = calculate_weather_altitude_multiplier(temp_f, altitude_ft)
            predicted_sec = (time1_sec * ((dist2_km / dist1_km) ** FATIGUE_FACTOR)) * env_multiplier

            pace1_mi, pace1_km = time1_sec / (dist1_km * 0.621371), time1_sec / dist1_km
            pace2_mi, pace2_km = predicted_sec / (dist2_km * 0.621371), predicted_sec / dist2_km

            st.subheader("📊 Equivalency Results")
            res_col1, res_col2 = st.columns(2)
            res_col1.metric(f"Your {race1_label}", seconds_to_time(time1_sec), f"{seconds_to_time(pace1_mi)} /mi  |  {seconds_to_time(pace1_km)} /km", delta_color="off")
            res_col2.metric(f"Equivalent {race2_label}", seconds_to_time(predicted_sec), f"{seconds_to_time(pace2_mi)} /mi  |  {seconds_to_time(pace2_km)} /km", delta_color="normal")

            st.divider()
            st.subheader("🎯 Recommended Training Paces")
            st.dataframe(calculate_training_paces(time1_sec, dist1_km, env_multiplier), use_container_width=True, hide_index=True)

            st.divider()
            st.subheader(f"⏱️ Lap & Split Calculator ({race2_label})")
            shift_pct = (shift_input / 100.0) if strategy_choice != "Even Splits" else 0.0
            interval_km = SPLIT_INTERVALS[split_choice]
            first_half_sec = calculate_strategy_split_time(0.0, dist2_km / 2.0, dist2_km, predicted_sec, strategy_choice, shift_pct)
            second_half_sec = predicted_sec - first_half_sec

            m_col1, m_col2, m_col3 = st.columns(3)
            m_col1.metric("1st Half Split", seconds_to_time(first_half_sec))
            m_col2.metric("2nd Half Split", seconds_to_time(second_half_sec))
            m_col3.metric("Total Splits", f"{dist2_km / interval_km:.2f}")

            splits_table = []
            num_full_splits = int(math.floor(dist2_km / interval_km + 1e-9))
            cum_time_sec = 0.0
            for i in range(1, num_full_splits + 1):
                split_sec = calculate_strategy_split_time((i - 1) * interval_km, i * interval_km, dist2_km, predicted_sec, strategy_choice, shift_pct)
                cum_time_sec += split_sec
                dist_label = f"{int(round(i * interval_km * 1000))}m" if split_choice == "400m Track Lap" else (f"{i} km" if split_choice == "1 Kilometer" else f"{i} mi")
                splits_table.append({
                    "Split #": str(i),
                    "Distance": dist_label,
                    "Split Time": seconds_to_time(split_sec, include_tenths=interval_km < 1.0),
                    "Cumulative Time": seconds_to_time(cum_time_sec)
                })
            st.dataframe(pd.DataFrame(splits_table), use_container_width=True, hide_index=True)
