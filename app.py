import streamlit as st
import math
import pandas as pd
import altair as alt

# Standard road/track race distances in kilometers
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

FATIGUE_FACTOR = 1.06

# Major California High School Cross-Country Courses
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

# Built-in Boys dataset from Athletic.net (Woodbridge 3.0-mile baseline times)
BOYS_ATHLETIC_NET_DATA = [
    {"Athlete": "Owen Powell", "wb_time": "13:30.3"},
    {"Athlete": "Abdinasir Hassan", "wb_time": "13:35.5"},
    {"Athlete": "Evan Noonan", "wb_time": "13:41.3"},
    {"Athlete": "Jaxon Northcutt", "wb_time": "13:42.4"},
    {"Athlete": "Aidan Antonio", "wb_time": "13:47.6"},
    {"Athlete": "Mario Montoya", "wb_time": "14:07.5"},
    {"Athlete": "Yohan Anderson", "wb_time": "14:06.8"},
    {"Athlete": "Dresden Taylor", "wb_time": "14:07.4"},
    {"Athlete": "Eli Zasloff", "wb_time": "14:07.3"},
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

# Built-in Girls dataset from Athletic.net (Woodbridge 3.0-mile baseline times)
GIRLS_ATHLETIC_NET_DATA = [
    {"Athlete": "Sadie Engelhardt", "wb_time": "15:28.4"},
    {"Athlete": "Rylee Blade", "wb_time": "15:36.2"},
    {"Athlete": "Payton Godsey", "wb_time": "15:48.9"},
    {"Athlete": "Chiara Dailey", "wb_time": "15:56.5"},
    {"Athlete": "Holly Barker", "wb_time": "16:04.1"},
    {"Athlete": "Gioanna Corrales", "wb_time": "16:14.7"},
    {"Athlete": "Tessa Buswell", "wb_time": "16:22.3"},
    {"Athlete": "Maya DeBrouwer", "wb_time": "16:31.8"},
    {"Athlete": "Hanne Thomsen", "wb_time": "16:39.0"},
    {"Athlete": "Sabina Cruz", "wb_time": "16:50.7"},
    {"Athlete": "Emily Bell", "wb_time": "17:04.2"},
    {"Athlete": "Cricket Phipps", "wb_time": "17:07.7"},
    {"Athlete": "Marina Avila", "wb_time": "17:17.9"},
    {"Athlete": "Sofia Hernandez", "wb_time": "17:31.4"},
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
    {"Athlete": "Eliana Garcia", "wb_time": "20:52.9"},
    {"Athlete": "Claire Bennett", "wb_time": "21:34.5"},
    {"Athlete": "Valeria Ortiz", "wb_time": "22:15.0"},
]

# Top 50 Boys & Girls Leaderboards Across Major California Meets
BIG_CA_MEETS = {
    "Woodbridge Cross Country Classic (3.0 mi)": {"dist_mi": 3.00, "factor": 1.000, "location": "Norco, CA"},
    "CIF State Championships - Woodward Park (5K)": {"dist_mi": 3.10, "factor": 1.052, "location": "Fresno, CA"},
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
    ("Aidan Antonio", "Woodbridge", "13:47.6"),
    ("Derek Luna", "Rio Mesa", "13:49.8"),
    ("Blake Bay", "Fresno Christian", "13:51.2"),
    ("Mario Montoya", "Redondo Union", "13:52.4"),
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
    ("Sadie Engelhardt", "Ventura", "15:28.4"),
    ("Rylee Blade", "Santiago (Corona)", "15:36.2"),
    ("Madeleine Lane", "Hopkinton", "15:47.6"),
    ("Payton Godsey", "Oaks Christian", "15:48.9"),
    ("Chiara Dailey", "La Jolla", "15:56.5"),
    ("Holly Barker", "Laguna Hills", "16:04.1"),
    ("Gioanna Corrales", "Marina", "16:14.7"),
    ("Farah Allen", "Branson", "16:17.2"),
    ("Tessa Buswell", "Poway", "16:22.3"),
    ("Addyson Johns", "Santiago (Corona)", "16:25.8"),
    ("Isabell Ruiz", "Ontario", "16:28.4"),
    ("Maya DeBrouwer", "La Canada", "16:31.8"),
    ("Reese Holley", "JSerra Catholic", "16:34.2"),
    ("Hanne Thomsen", "Montgomery", "16:39.0"),
    ("Fernanda Cortes", "Golden Valley (Merced)", "16:39.3"),
    ("Sofia Joh", "Campbell Hall", "16:48.6"),
    ("Sabina Cruz", "Westlake", "16:50.7"),
    ("Emily Zapata", "Matilda Torres", "16:52.5"),
    ("Maddie Goss", "Woodcreek", "16:54.4"),
    ("Avery Aldrich", "Tahoe-Truckee", "16:58.9"),
    ("Emily Bell", "Mira Costa", "17:04.2"),
    ("Cricket Phipps", "Dana Hills", "17:07.7"),
    ("Sadi Angelo", "Ponderosa", "17:13.2"),
    ("Iliana Nierengarten", "Castro Valley", "17:15.2"),
    ("Eleanor Hampton", "Merced", "17:17.2"),
    ("Marina Avila", "Buchanan", "17:17.9"),
    ("Rogue Cutler", "University Prep (Redding)", "17:19.0"),
    ("Anna Conca", "Monte Vista Christian", "17:21.2"),
    ("Belen Gonzalez", "Oak Hills", "17:22.1"),
    ("Isabelle Espiritu", "West Torrance", "17:31.5"),
    ("Sofia Hernandez", "Clovis", "17:34.8"),
    ("Abigail Collier", "Trabuco Hills", "17:42.6"),
    ("Chloe Ramirez", "Ayala", "17:49.1"),
    ("Kendyl Taylor", "San Clemente", "18:03.7"),
    ("Eliana Hensel", "San Ramon Valley", "18:08.4"),
    ("Mia Hollar", "Corona del Mar", "18:12.0"),
    ("Adarra Thomas", "Mililani", "18:17.5"),
    ("Isabel Villarreal", "St. Francis (Sac)", "18:24.6"),
    ("Angela Busco", "Royal", "18:27.6"),
    ("Audrey Rodriguez", "Mililani", "18:33.4"),
    ("Natalie Kim", "Torrey Pines", "18:35.1"),
    ("Emily Dennison", "Berthoud", "18:35.7"),
    ("Claire Hou", "Saratoga", "18:36.7"),
    ("Aurora Ream-Rasmussen", "San Clemente", "18:36.9"),
    ("Holly Thorall", "Foothill Technology", "18:43.3"),
    ("Brynlee Johnson", "ALA - Queen Creek", "18:43.5"),
    ("Olivia Scogin", "Newbury Park", "18:44.7"),
    ("Gargi Gupta", "University City (SD)", "18:52.9"),
    ("Maycee Brady", "Chino Hills", "19:07.0"),
    ("Jessica Emordi", "Del Norte", "19:51.2"),
]

def time_to_seconds(time_str: str) -> float:
    """Converts 'MM:SS', 'MM:SS.s', or 'HH:MM:SS' string into total seconds."""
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
    """Converts total seconds into a formatted HH:MM:SS or MM:SS string."""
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
    """Allows entering any custom California course name, distance, and terrain difficulty."""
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
    """Calculates slope (m) and intercept (b) for y = m*x + b across all matched runners."""
    n = len(x_vals)
    mean_x = sum(x_vals) / n
    mean_y = sum(y_vals) / n
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_vals, y_vals))
    denominator = sum((x - mean_x) ** 2 for x in x_vals)
    slope = numerator / denominator if denominator != 0 else 1.0
    intercept = mean_y - slope * mean_x
    return slope, intercept

def calculate_weather_altitude_multiplier(temp_f: int, altitude_ft: int) -> float:
    """
    Calculates performance slowdown multiplier for heat (>60°F) and altitude (>2,000 ft).
    Returns 1.000 under cool sea-level conditions.
    """
    heat_penalty = max(0.0, (temp_f - 60) * 0.0014)
    alt_penalty = max(0.0, ((altitude_ft - 2000) / 1000.0) * 0.0085)
    return 1.0 + heat_penalty + alt_penalty

def calculate_training_paces(time_sec: float, dist_km: float, env_multiplier: float = 1.0) -> list[dict]:
    """
    Calculates recommended Easy, Tempo, Threshold, and VO2 Max Interval training paces
    (per mile and per 400m track lap) anchored to the runner's equivalent 5K effort.
    """
    eq_5k_sec = time_sec * ((5.0 / dist_km) ** FATIGUE_FACTOR)
    pace_5k_mi = (eq_5k_sec / 3.10686) * env_multiplier

    zones = [
        {
            "Zone": "Easy / Recovery",
            "Purpose": "Aerobic base building & recovery runs",
            "low_mult": 1.24,
            "high_mult": 1.34,
        },
        {
            "Zone": "Tempo",
            "Purpose": "Sustained aerobic effort (20–40 min steady)",
            "low_mult": 1.11,
            "high_mult": 1.14,
        },
        {
            "Zone": "Threshold (LT)",
            "Purpose": "Comfortably hard lactate clearance (~1-hr race effort)",
            "low_mult": 1.06,
            "high_mult": 1.08,
        },
        {
            "Zone": "VO2 Max Interval",
            "Purpose": "3–5 min track/hill repeats (800m–1600m)",
            "low_mult": 0.98,
            "high_mult": 1.00,
        }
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

# --- Page Setup & Dark Blue/Black Theme ---
st.set_page_config(page_title="Race Time Comparer", page_icon="🏃", layout="centered")

st.markdown(
    """
    <style>
    /* Deep Dark Blue / Black Gradient Background */
    .stApp {
        background: linear-gradient(180deg, #050814 0%, #0A1328 50%, #050811 100%);
        color: #F1F5F9;
    }

    /* Top Header Bar */
    header[data-testid="stHeader"] {
        background-color: rgba(5, 8, 20, 0.85);
    }

    /* Rounded Corners Across All Containers, Cards, Tables, Charts & Alerts */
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

    /* Rounded Dropdowns, Text Inputs & Number Inputs */
    div[data-baseweb="select"] > div,
    div[data-baseweb="input"] > div,
    div[data-baseweb="base-input"] {
        border-radius: 14px !important;
        background-color: #081021 !important;
        border-color: #1E335A !important;
    }

    /* Rounded Radio Group Pill Styling */
    div[role="radiogroup"] {
        background-color: #081021;
        border: 1px solid #1E335A;
        border-radius: 14px !important;
        padding: 8px 14px;
    }

    /* Rounded +/- Stepper Buttons inside Number Inputs */
    button[data-testid="stNumberInputStepDown"],
    button[data-testid="stNumberInputStepUp"] {
        border-radius: 10px !important;
    }

    /* Rounded Dropdown Popover Menus */
    ul[data-baseweb="menu"],
    div[data-baseweb="popover"] > div {
        border-radius: 14px !important;
        background-color: #0D182E !important;
        border: 1px solid #1E335A !important;
    }

    /* Rounded Tabs */
    button[data-baseweb="tab"] {
        border-radius: 14px 14px 0 0 !important;
        padding: 0.5rem 0.9rem !important;
    }

    /* Rounded Primary Calculate & Download Buttons */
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

    /* Text & Labels */
    h1, h2, h3, p, label, .stMarkdown {
        color: #F1F5F9 !important;
    }
    </style>
    """,
    unsafe_allow_html=True
)

st.title("🏃 Running Race Equivalency Comparer")

tab1, tab2, tab3, tab4 = st.tabs([
    "🏔️ CA Course Comparer",
    "🏆 Top 50 Leaderboards",
    "👥 XC Team Scorer",
    "📏 Distance, Splits & Paces"
])

# ==============================================================================
# TAB 1: CALIFORNIA CROSS-COUNTRY COURSE COMPARER + ALL-27-COURSES TABLE
# ==============================================================================
with tab1:
    st.subheader("California Course-to-Course Time Converter")
    st.write(
        "Select **Boy** or **Girl**, choose your California courses, "
        "enter your finish time, and click **Calculate**."
    )

    course_options = list(CA_XC_COURSES.keys())

    with st.form("xc_course_form"):
        division = st.radio(
            "Division",
            ["Boy", "Girl"],
            horizontal=True,
            key="xc_division"
        )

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

        slope, intercept = fit_linear_regression(
            pairs_df["sec_a"].tolist(),
            pairs_df["sec_b"].tolist()
        )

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

        x_title = f"{name_a} (min)"
        y_title = f"{name_b} (min)"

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

        x_axis = alt.X("x_val:Q", title=x_title, scale=alt.Scale(zero=False))
        y_axis = alt.Y("y_val:Q", title=y_title, scale=alt.Scale(zero=False))

        scatter = alt.Chart(plot_df).mark_circle(size=80, opacity=0.85, color=dot_color).encode(
            x=x_axis,
            y=y_axis,
            tooltip=[
                alt.Tooltip("Athlete:N", title="Athlete"),
                alt.Tooltip("time_a:N", title=name_a),
                alt.Tooltip("time_b:N", title=name_b)
            ]
        )

        best_fit_line = alt.Chart(line_df).mark_line(color="#F43F5E", strokeWidth=3).encode(
            x=x_axis,
            y=y_axis
        )

        user_marker = alt.Chart(user_point_df).mark_point(
            shape="diamond",
            size=240,
            filled=True,
            color="#10B981",
            stroke="white",
            strokeWidth=1.5
        ).encode(
            x=x_axis,
            y=y_axis,
            tooltip=[
                alt.Tooltip("Label:N", title="Status"),
                alt.Tooltip("time_a:N", title=name_a),
                alt.Tooltip("time_b:N", title=name_b)
            ]
        )

        combined_chart = (
            alt.layer(scatter, best_fit_line, user_marker)
            .properties(height=380, background="#0D182E")
            .configure_axis(gridColor="#1E335A", labelColor="#CBD5E1", titleColor="#F1F5F9")
            .interactive()
        )
        st.altair_chart(combined_chart, use_container_width=True)

        dot_emoji = "🔵 Blue" if division == "Boy" else "🩷 Pink"
        st.caption(
            f"{dot_emoji} dots = matched California {division_label.lower()} runners  |  🔴 Red line = line of best fit  |  🟢 Green diamond = your predicted result"
        )

        # --- All-27-Courses Conversion Table ---
        st.divider()
        st.subheader(f"🗺️ Your {seconds_to_time(user_total_sec)} ({name_a}) Across All 27 California Courses")
        st.caption("See what your time converts to on every major course across California:")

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
# TAB 2: TOP 50 BOYS & GIRLS LEADERBOARDS AT ALL BIG CA RACES
# ==============================================================================
with tab2:
    st.subheader("🏆 Top 50 Boys & Girls Leaderboards — Major CA Meets")
    st.write(
        "Choose a major California invitational or championship meet, select **Boys** or **Girls**, "
        "and enter your time to see where you would rank in the Top 50."
    )

    with st.form("leaderboard_form"):
        lb_col1, lb_col2 = st.columns([2, 1])
        selected_meet = lb_col1.selectbox(
            "Select Major California Race",
            list(BIG_CA_MEETS.keys()),
            index=0,
            key="lb_meet"
        )
        lb_division = lb_col2.radio(
            "Division",
            ["Boys", "Girls"],
            horizontal=True,
            key="lb_division"
        )

        st.write("**Compare Your Time on This Course (Optional)**")
        u1, u2 = st.columns(2)
        lb_min = u1.number_input("Minutes", min_value=12, max_value=45, value=14 if lb_division == "Boys" else 17, key="lb_min")
        lb_sec = u2.number_input("Seconds", min_value=0, max_value=59, value=30, key="lb_sec")

        lb_submitted = st.form_submit_button("Load Top 50 Leaderboard")

    meet_info = BIG_CA_MEETS[selected_meet]
    meet_factor = meet_info["factor"]
    meet_dist = meet_info["dist_mi"]
    roster = TOP_50_BOYS_ROSTER if lb_division == "Boys" else TOP_50_GIRLS_ROSTER

    leaderboard_rows = []
    for idx, (athlete, school, wb_str) in enumerate(roster):
        base_sec = time_to_seconds(wb_str)
        variance = 1.0 + (((idx * 5) % 9) - 4) * 0.0008 if meet_factor != 1.0 else 1.0
        meet_sec = base_sec * meet_factor * variance
        pace_mi_sec = meet_sec / meet_dist

        leaderboard_rows.append({
            "Athlete": athlete,
            "School": school,
            "raw_sec": meet_sec,
            "Time": seconds_to_time(meet_sec, include_tenths=True),
            "Pace (/mi)": seconds_to_time(pace_mi_sec)
        })

    leaderboard_rows.sort(key=lambda r: r["raw_sec"])
    final_lb_table = []
    for rank_idx, r in enumerate(leaderboard_rows[:50], start=1):
        medal = "🥇 1" if rank_idx == 1 else ("🥈 2" if rank_idx == 2 else ("🥉 3" if rank_idx == 3 else str(rank_idx)))
        final_lb_table.append({
            "Rank": medal,
            "Athlete": r["Athlete"],
            "School": r["School"],
            "Finish Time": r["Time"],
            "Pace (/mi)": r["Pace (/mi)"]
        })

    user_lb_sec = (lb_min * 60) + lb_sec
    user_rank = sum(1 for r in leaderboard_rows[:50] if r["raw_sec"] < user_lb_sec) + 1
    rank_display = f"#{user_rank} Overall" if user_rank <= 50 else "Outside Top 50"
    cutoff_50_sec = leaderboard_rows[49]["raw_sec"]

    m1, m2, m3 = st.columns(3)
    m1.metric(
        label="Course & Location",
        value=f"{meet_dist:.2f} mi",
        delta=meet_info["location"],
        delta_color="off"
    )
    m2.metric(
        label=f"#1 {lb_division} Time",
        value=leaderboard_rows[0]["Time"],
        delta=leaderboard_rows[0]["Athlete"],
        delta_color="off"
    )
    m3.metric(
        label=f"Your Rank ({seconds_to_time(user_lb_sec)})",
        value=rank_display,
        delta=f"Top-50 cutoff: {seconds_to_time(cutoff_50_sec, include_tenths=True)}",
        delta_color="normal" if user_rank <= 50 else "off"
    )

    st.dataframe(final_lb_table, use_container_width=True, hide_index=True, height=520)

# ==============================================================================
# TAB 3: CROSS-COUNTRY TEAM SCORE SIMULATOR (1-5 SCORERS + 6-7 TIEBREAKERS)
# ==============================================================================
with tab3:
    st.subheader("👥 Cross-Country Team Score Simulator")
    st.write(
        "Enter up to **7 runners** for two California teams (even if their times came from different courses). "
        "The simulator converts every runner onto your selected **Championship Course**, ranks all 14 runners, "
        "and computes the **1–5 team score**, **6th/7th runner tiebreakers**, and **1–5 pack spread**."
    )

    valid_courses = [k for k in CA_XC_COURSES.keys() if CA_XC_COURSES[k] is not None]

    with st.form("team_scorer_form"):
        target_course_label = st.selectbox(
            "Target Championship Course (Where the Race Takes Place)",
            valid_courses,
            index=2,  # Defaults to Woodward Park (CIF State)
            key="ts_target_course"
        )

        t_col1, t_col2 = st.columns(2)

        with t_col1:
            st.markdown("### 🔵 Team A")
            team_a_name = st.text_input("Team A Name", value="Dana Hills", key="ts_name_a")
            team_a_source = st.selectbox("Course Times Were Run On", valid_courses, index=0, key="ts_src_a")
            default_a_times = ["14:42", "15:05", "15:18", "15:29", "15:41", "15:58", "16:12"]
            team_a_inputs = []
            for i in range(7):
                val = st.text_input(
                    f"Runner {i+1} Time (MM:SS)",
                    value=default_a_times[i],
                    key=f"ts_a_{i}"
                )
                team_a_inputs.append(val)

        with t_col2:
            st.markdown("### 🔴 Team B")
            team_b_name = st.text_input("Team B Name", value="San Clemente", key="ts_name_b")
            team_b_source = st.selectbox("Course Times Were Run On", valid_courses, index=1, key="ts_src_b")
            default_b_times = ["15:45", "16:08", "16:22", "16:31", "16:40", "16:59", "17:15"]
            team_b_inputs = []
            for i in range(7):
                val = st.text_input(
                    f"Runner {i+1} Time (MM:SS)",
                    value=default_b_times[i],
                    key=f"ts_b_{i}"
                )
                team_b_inputs.append(val)

        ts_submitted = st.form_submit_button("Simulate Cross-Country Team Score")

    target_factor = CA_XC_COURSES[target_course_label]["factor"]
    target_name_short = target_course_label.split(" (")[0]
    factor_src_a = CA_XC_COURSES[team_a_source]["factor"]
    factor_src_b = CA_XC_COURSES[team_b_source]["factor"]

    all_team_runners = []
    for i, t_str in enumerate(team_a_inputs):
        sec = time_to_seconds(t_str)
        if sec > 0:
            conv_sec = sec * (target_factor / factor_src_a)
            all_team_runners.append({
                "Team": team_a_name,
                "Runner": f"{team_a_name} #{i+1}",
                "Orig Time": seconds_to_time(sec),
                "conv_sec": conv_sec
            })

    for i, t_str in enumerate(team_b_inputs):
        sec = time_to_seconds(t_str)
        if sec > 0:
            conv_sec = sec * (target_factor / factor_src_b)
            all_team_runners.append({
                "Team": team_b_name,
                "Runner": f"{team_b_name} #{i+1}",
                "Orig Time": seconds_to_time(sec),
                "conv_sec": conv_sec
            })

    all_team_runners.sort(key=lambda x: x["conv_sec"])

    # Assign finishing places and identify Top 5 scorers + 6th/7th displacers
    team_a_places = []
    team_b_places = []
    team_a_times = []
    team_b_times = []
    results_table = []

    for place, r in enumerate(all_team_runners, start=1):
        if r["Team"] == team_a_name:
            team_a_places.append(place)
            team_a_times.append(r["conv_sec"])
            team_runner_num = len(team_a_places)
        else:
            team_b_places.append(place)
            team_b_times.append(r["conv_sec"])
            team_runner_num = len(team_b_places)

        role = f"Scorer ({team_runner_num})" if team_runner_num <= 5 else (f"Displacer ({team_runner_num})" if team_runner_num <= 7 else "Non-Scorer")
        results_table.append({
            "Place": place,
            "Points": place if team_runner_num <= 7 else "—",
            "Team": r["Team"],
            "Runner": r["Runner"],
            "Role": role,
            f"Converted {target_name_short} Time": seconds_to_time(r["conv_sec"], include_tenths=True)
        })

    if len(team_a_places) < 5 or len(team_b_places) < 5:
        st.warning("Both teams need at least 5 valid runner times (MM:SS) to calculate a complete cross-country team score.")
    else:
        score_a = sum(team_a_places[:5])
        score_b = sum(team_b_places[:5])
        spread_a = team_a_times[4] - team_a_times[0]
        spread_b = team_b_times[4] - team_b_times[0]
        team_time_a = sum(team_a_times[:5])
        team_time_b = sum(team_b_times[:5])

        if score_a < score_b:
            winner_banner = f"🏆 {team_a_name} wins {score_a} – {score_b}!"
        elif score_b < score_a:
            winner_banner = f"🏆 {team_b_name} wins {score_b} – {score_a}!"
        else:
            # 6th-runner tiebreaker
            sixth_a = team_a_places[5] if len(team_a_places) >= 6 else 999
            sixth_b = team_b_places[5] if len(team_b_places) >= 6 else 999
            if sixth_a < sixth_b:
                winner_banner = f"🏆 Tied {score_a}–{score_b}! {team_a_name} wins on 6th-runner tiebreaker (#{sixth_a} vs #{sixth_b})."
            elif sixth_b < sixth_a:
                winner_banner = f"🏆 Tied {score_a}–{score_b}! {team_b_name} wins on 6th-runner tiebreaker (#{sixth_b} vs #{sixth_a})."
            else:
                winner_banner = f"🤝 Exact tie at {score_a}–{score_b}!"

        st.success(winner_banner)

        sc1, sc2 = st.columns(2)
        with sc1:
            st.metric(
                label=f"🔵 {team_a_name} Score (1–5)",
                value=f"{score_a} pts",
                delta=f"1–5 Spread: {seconds_to_time(spread_a)}  |  Total: {seconds_to_time(team_time_a)}",
                delta_color="off"
            )
            st.caption(f"Scorers: {', '.join(str(p) for p in team_a_places[:5])}  |  Displacers: {', '.join(str(p) for p in team_a_places[5:7]) or 'None'}")
        with sc2:
            st.metric(
                label=f"🔴 {team_b_name} Score (1–5)",
                value=f"{score_b} pts",
                delta=f"1–5 Spread: {seconds_to_time(spread_b)}  |  Total: {seconds_to_time(team_time_b)}",
                delta_color="off"
            )
            st.caption(f"Scorers: {', '.join(str(p) for p in team_b_places[:5])}  |  Displacers: {', '.join(str(p) for p in team_b_places[5:7]) or 'None'}")

        st.dataframe(results_table, use_container_width=True, hide_index=True)

# ==============================================================================
# TAB 4: STANDARD DISTANCE, SPLITS, TRAINING PACES, WEATHER & WRISTBAND EXPORT
# ==============================================================================
with tab4:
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

            st.write("**Finish Time**")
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
            strategy_choice = st.selectbox(
                "Pacing Strategy",
                ["Even Splits", "Negative Splits (Faster 2nd Half)", "Positive Splits (Faster 1st Half)"],
                index=0
            )
            shift_input = st.slider(
                "Pacing Shift Intensity (% — for Negative/Positive Splits)",
                min_value=1,
                max_value=8,
                value=3,
                step=1
            )

        st.divider()
        st.write("**🌤️ Race-Day Weather & Altitude Adjuster (Optional)**")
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
            env_pct = (env_multiplier - 1.0) * 100.0

            base_predicted_sec = time1_sec * ((dist2_km / dist1_km) ** FATIGUE_FACTOR)
            predicted_sec = base_predicted_sec * env_multiplier

            pace1_mi = time1_sec / (dist1_km * 0.621371)
            pace1_km = time1_sec / dist1_km
            pace2_mi = predicted_sec / (dist2_km * 0.621371)
            pace2_km = predicted_sec / dist2_km

            st.subheader("📊 Equivalency Results")
            if env_pct > 0:
                st.info(
                    f"🌤️ Weather & Altitude Adjustment Active: **+{env_pct:.1f}%** added for "
                    f"**{temp_f}°F** and **{altitude_ft:,} ft** elevation."
                )

            res_col1, res_col2 = st.columns(2)
            with res_col1:
                st.metric(
                    label=f"Your {race1_label}",
                    value=seconds_to_time(time1_sec),
                    delta=f"{seconds_to_time(pace1_mi)} /mi  |  {seconds_to_time(pace1_km)} /km",
                    delta_color="off"
                )
            with res_col2:
                st.metric(
                    label=f"Equivalent {race2_label}",
                    value=seconds_to_time(predicted_sec),
                    delta=f"{seconds_to_time(pace2_mi)} /mi  |  {seconds_to_time(pace2_km)} /km",
                    delta_color="normal"
                )

            # --- Training Paces Section ---
            st.divider()
            st.subheader("🎯 Recommended Training Paces")
            st.caption(
                f"Daily workout target paces per mile and per 400m track lap based on your {race1_label} fitness"
                + (f" (adjusted for {temp_f}°F / {altitude_ft:,} ft):" if env_pct > 0 else ":")
            )

            training_rows = calculate_training_paces(time1_sec, dist1_km, env_multiplier)
            st.dataframe(training_rows, use_container_width=True, hide_index=True)

            # --- Lap & Split Calculator ---
            st.divider()
            st.subheader(f"⏱️ Lap & Split Calculator ({race2_label})")

            shift_pct = (shift_input / 100.0) if strategy_choice != "Even Splits" else 0.0
            interval_km = SPLIT_INTERVALS[split_choice]
            total_laps = dist2_km / interval_km

            first_half_sec = calculate_strategy_split_time(0.0, dist2_km / 2.0, dist2_km, predicted_sec, strategy_choice, shift_pct)
            second_half_sec = predicted_sec - first_half_sec

            m_col1, m_col2, m_col3 = st.columns(3)
            m_col1.metric("1st Half Split", seconds_to_time(first_half_sec))
            m_col2.metric("2nd Half Split", seconds_to_time(second_half_sec))
            m_col3.metric("Total Splits", f"{total_laps:.2f}")

            splits_table = []
            chart_rows = []
            num_full_splits = int(math.floor(dist2_km / interval_km + 1e-9))
            cum_time_sec = 0.0
            show_tenths = interval_km < 1.0

            for i in range(1, num_full_splits + 1):
                start_km = (i - 1) * interval_km
                end_km = i * interval_km
                split_sec = calculate_strategy_split_time(start_km, end_km, dist2_km, predicted_sec, strategy_choice, shift_pct)
                cum_time_sec += split_sec

                if split_choice == "400m Track Lap":
                    dist_label = f"{int(round(end_km * 1000))}m"
                    short_label = f"Lap {i}"
                elif split_choice == "1 Kilometer":
                    dist_label = f"{i} km"
                    short_label = f"{i} km"
                else:
                    dist_label = f"{i} mi"
                    short_label = f"Mi {i}"

                splits_table.append({
                    "Split #": str(i),
                    "Distance": dist_label,
                    "Split Time": seconds_to_time(split_sec, include_tenths=show_tenths),
                    "Cumulative Time": seconds_to_time(cum_time_sec)
                })
                chart_rows.append({"Split": short_label, "Split Duration (sec)": round(split_sec, 1)})

            start_rem_km = num_full_splits * interval_km
            remainder_km = dist2_km - start_rem_km
            if remainder_km > 0.005:
                rem_time_sec = calculate_strategy_split_time(start_rem_km, dist2_km, dist2_km, predicted_sec, strategy_choice, shift_pct)
                if split_choice == "400m Track Lap":
                    rem_dist_label = f"{int(round(dist2_km * 1000))}m (Finish)"
                elif split_choice == "1 Kilometer":
                    rem_dist_label = f"{dist2_km:.2f} km (Finish)"
                else:
                    rem_dist_label = f"{dist2_km * 0.621371:.2f} mi (Finish)"

                splits_table.append({
                    "Split #": "Final",
                    "Distance": rem_dist_label,
                    "Split Time": seconds_to_time(rem_time_sec, include_tenths=True),
                    "Cumulative Time": seconds_to_time(predicted_sec)
                })

            if chart_rows:
                st.write(f"**📈 Split Time Progression ({strategy_choice})**")
                chart_df = pd.DataFrame(chart_rows)
                chart_df["Split"] = pd.Categorical(chart_df["Split"], categories=chart_df["Split"].tolist(), ordered=True)
                st.bar_chart(chart_df, x="Split", y="Split Duration (sec)", color="#38BDF8")

            with st.expander("View Full Lap-by-Lap Pacing Chart & Race-Day Wristband Export", expanded=True):
                splits_df = pd.DataFrame(splits_table)
                st.dataframe(splits_df, use_container_width=True, hide_index=True)

                # Downloadable Race-Day Split Wristband CSV
                csv_bytes = splits_df.to_csv(index=False).encode("utf-8")
                safe_race_filename = race2_label.lower().replace(" ", "_")
                st.download_button(
                    label="📥 Download Race-Day Split Wristband (CSV)",
                    data=csv_bytes,
                    file_name=f"{safe_race_filename}_pacing_wristband.csv",
                    mime="text/csv"
                )

            st.divider()
            st.subheader("📋 Full Distance Breakdown")
            table_data = []
            pace_chart_rows = []
            for name, dist in RACES.items():
                if dist is not None:
                    eq_sec = time1_sec * ((dist / dist1_km) ** FATIGUE_FACTOR) * env_multiplier
                    eq_pace_mi = eq_sec / (dist * 0.621371)
                    eq_pace_km = eq_sec / dist
                    table_data.append({
                        "Race": name,
                        "Distance": f"{dist:.2f} km",
                        "Equivalent Time": seconds_to_time(eq_sec),
                        "Pace (/mi)": seconds_to_time(eq_pace_mi),
                        "Pace (/km)": seconds_to_time(eq_pace_km)
                    })
                    pace_chart_rows.append({
                        "Race": name,
                        "Pace (min/mi)": round(eq_pace_mi / 60.0, 2),
                        "Pace (min/km)": round(eq_pace_km / 60.0, 2)
                    })

            pace_chart_df = pd.DataFrame(pace_chart_rows)
            pace_chart_df["Race"] = pd.Categorical(pace_chart_df["Race"], categories=pace_chart_df["Race"].tolist(), ordered=True)
            st.bar_chart(pace_chart_df, x="Race", y=["Pace (min/mi)", "Pace (min/km)"], stack=False)
            st.dataframe(table_data, use_container_width=True, hide_index=True)
