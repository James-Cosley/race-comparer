import streamlit as st
import math
import pandas as pd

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
        st.metric(
            label=f"Equivalent {race2_label}",
            value=seconds_to_time(predicted_sec),
            delta=f"{seconds_to_time(pace2_mi)} /mi  |  {seconds_to_time(pace2_km)} /km",
            delta_color="normal"
        )

    # --- Lap & Split Calculator ---
    st.divider()
    st.subheader(f"⏱️ Lap & Split Calculator ({race2_label})")

    s_col1, s_col2 = st.columns(2)
    split_choice = s_col1.selectbox(
        "Split Interval",
        list(SPLIT_INTERVALS.keys()),
        index=0
    )
    strategy_choice = s_col2.selectbox(
        "Pacing Strategy",
        [
            "Even Splits",
            "Negative Splits (Faster 2nd Half)",
            "Positive Splits (Faster 1st Half)"
        ],
        index=0
    )

    if strategy_choice != "Even Splits":
        shift_input = st.slider(
            "Pacing Shift Intensity (%)",
            min_value=1,
            max_value=8,
            value=3,
            step=1,
            help="Controls how aggressive the speed change is from start to finish (2–4% is typical for race day)."
        )
        shift_pct = shift_input / 100.0
    else:
        shift_pct = 0.0

    interval_km = SPLIT_INTERVALS[split_choice]
    total_laps = dist2_km / interval_km

    # Halfway split comparison metrics
    first_half_sec = calculate_strategy_split_time(0.0, dist2_km / 2.0, dist2_km, predicted_sec, strategy_choice, shift_pct)
    second_half_sec = predicted_sec - first_half_sec

    m_col1, m_col2, m_col3 = st.columns(3)
    m_col1.metric("1st Half Split", seconds_to_time(first_half_sec))
    m_col2.metric("2nd Half Split", seconds_to_time(second_half_sec))
    m_col3.metric("Total Splits", f"{total_laps:.2f}")

    # Generate cumulative split breakdown table & chart data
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

        chart_rows.append({
            "Split": short_label,
            "Split Duration (sec)": round(split_sec, 1)
        })

    # Add remainder split if the race doesn't divide evenly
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

    # --- Visual Split Bar Chart ---
    if chart_rows:
        st.write(f"**📈 Split Time Progression ({strategy_choice})**")
        chart_df = pd.DataFrame(chart_rows)
        st.bar_chart(
            chart_df,
            x="Split",
            y="Split Duration (sec)",
            color="#FF4B4B"
        )
        if remainder_km > 0.005:
            st.caption("Note: The chart displays full laps/miles so the pace curve stays to scale; see the table below for the final partial split.")

    with st.expander("View Full Lap-by-Lap Pacing Chart", expanded=True):
        st.dataframe(splits_table, use_container_width=True, hide_index=True)

    # --- Full Equivalency Table & Pace Comparison Chart ---
    st.divider()
    st.subheader("📋 Full Distance Breakdown")
    st.caption("Your equivalent times and paces across all standard race distances:")

    table_data = []
    pace_chart_rows = []

    for name, dist in RACES.items():
        if dist is not None:
            eq_sec = time1_sec * ((dist / dist1_km) ** fatigue_factor)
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

    st.write("**📊 Equivalent Pace Comparison (Decimal Minutes)**")
    pace_chart_df = pd.DataFrame(pace_chart_rows)
    st.bar_chart(
        pace_chart_df,
        x="Race",
        y=["Pace (min/mi)", "Pace (min/km)"],
        stack=False
    )

    st.dataframe(table_data, use_container_width=True, hide_index=True)
