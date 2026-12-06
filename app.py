import streamlit as st
import math

# Standard race distances in kilometers
RACES = {
    "1 Mile": 1.60934,
    "5K": 5.0,
    "10K": 10.0,
    "Half Marathon": 21.0975,
    "Marathon": 42.195,
    "Custom Distance": None
}

# Split interval options in kilometers
SPLIT_INTERVALS = {
    "400m Track Lap": 0.4,
    "1 Kilometer": 1.0,
    "1 Mile": 1.60934
}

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
    """Displays unit selector (Meters/Miles) and distance input, returning (dist_km, label)."""
    u_col1, u_col2 = st.columns([1, 1])
    unit = u_col1.selectbox("Unit", ["Meters", "Miles"], key=f"{prefix}_unit")
    
    if unit == "Meters":
        val = u_col2.number_input("How many meters?", min_value=1.0, value=800.0, step=100.0, key=f"{prefix}_val")
        dist_km = val / 1000.0
        label = f"{val:g}m"
    else:
        val = u_col2.number_input("How many miles?", min_value=0.01, value=3.0, step=0.5, key=f"{prefix}_val")
        dist_km = val * 1.60934
        label = f"{val:g} mi"
        
    return dist_km, label

def calculate_strategy_split_time(
    start_km: float,
    end_km: float,
    total_dist_km: float,
    total_time_sec: float,
    strategy: str,
    shift_pct: float
) -> float:
    """
    Calculates exact split time using a linear pace ramp so all splits
    sum precisely to total_time_sec.
    """
    avg_pace = total_time_sec / total_dist_km
    split_dist = end_km - start_km
    midpoint_ratio = ((start_km + end_km) / 2.0) / total_dist_km

    if strategy == "Even Splits":
        multiplier = 1.0
    elif strategy == "Negative Splits (Faster 2nd Half)":
        # Starts slower (+shift_pct) and finishes faster (-shift_pct)
        multiplier = 1.0 + shift_pct * (1.0 - 2.0 * midpoint_ratio)
    else:  # Positive Splits (Faster 1st Half)
        # Starts faster (-shift_pct) and fades slightly (+shift_pct)
        multiplier = 1.0 - shift_pct * (1.0 - 2.0 * midpoint_ratio)

    return split_dist * avg_pace * multiplier

# --- Page Setup ---
st.set_page_config(page_title="Race Time Comparer", page_icon="🏃", layout="centered")
st.title("🏃 Running Race Equivalency Comparer")
st.write("Enter a race or distance you finished and your time to see your equivalent performance across other distances.")

st.divider()

# --- Two-Column Input Layout ---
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
    minutes = t_col2.number_input("Minutes", min_value=0, max_value=59, value=22)
    seconds = t_col3.number_input("Seconds", min_value=0, max_value=59, value=30)

with col2:
    st.subheader("2. Target Race")
    race2_choice = st.selectbox("Compare To", list(RACES.keys()), index=3, key="r2")
    
    if race2_choice == "Custom Distance":
        dist2_km, race2_label = custom_distance_input("r2")
    else:
        dist2_km = RACES[race2_choice]
        race2_label = race2_choice

    fatigue_factor = st.slider(
        "Endurance Fatigue Factor",
        min_value=1.03,
        max_value=1.09,
        value=1.06,
        step=0.01,
        help="Standard is 1.06. Lower (1.04) suits endurance runners; higher (1.08) suits speed-focused runners."
    )

st.divider()

# --- Calculation & Results ---
time1_sec = (hours * 3600) + (minutes * 60) + seconds

if time1_sec <= 0:
    st.warning("Please enter a valid finish time greater than 0 seconds.")
else:
    # Riegel's Formula: T2 = T1 * (D2 / D1)^fatigue_factor
    predicted_sec = time1_sec * ((dist2_km / dist1_km) ** fatigue_factor)

    # Calculate per-mile and per-kilometer paces
    pace1_mi = time1_sec / (dist1_km * 0.621371)
    pace1_km = time1_sec / dist1_km

    pace2_mi = predicted_sec / (dist2_km * 0.621371)
    pace2_km = predicted_sec / dist2_km

    st.subheader("📊 Equivalency Results")
    res_col1, res_col2 = st.columns(2)

    with res_col1:
        st.metric(
            label=f"Your {race1_label}",
            value=seconds_to_time(time1_sec),
            delta=f"{seconds_to_time(pace1_mi)} /mi  |  {seconds_to_time(pace1_km)} /km",
            delta_color="off"
        )

    with res_col2:
