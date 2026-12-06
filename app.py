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

SPLIT_INTERVALS = {
    "400m Track Lap": 0.4,
    "1 Kilometer": 1.0,
    "1 Mile": 1.60934
}

FATIGUE_FACTOR = 1.06

# Starter dataset of 15 paired runners (Woodbridge 3.0 mi vs. Mt. SAC 2.93 mi)
DEFAULT_PAIRED_RUNNERS = [
    {"Runner": "Runner 1", "Woodbridge": "14:42", "Mt. SAC": "15:24"},
    {"Runner": "Runner 2", "Woodbridge": "14:58", "Mt. SAC": "15:41"},
    {"Runner": "Runner 3", "Woodbridge": "15:12", "Mt. SAC": "15:57"},
    {"Runner": "Runner 4", "Woodbridge": "15:25", "Mt. SAC": "16:12"},
    {"Runner": "Runner 5", "Woodbridge": "15:40", "Mt. SAC": "16:28"},
    {"Runner": "Runner 6", "Woodbridge": "15:55", "Mt. SAC": "16:45"},
    {"Runner": "Runner 7", "Woodbridge": "16:10", "Mt. SAC": "17:02"},
    {"Runner": "Runner 8", "Woodbridge": "16:28", "Mt. SAC": "17:21"},
    {"Runner": "Runner 9", "Woodbridge": "16:45", "Mt. SAC": "17:40"},
    {"Runner": "Runner 10", "Woodbridge": "17:05", "Mt. SAC": "18:02"},
    {"Runner": "Runner 11", "Woodbridge": "17:24", "Mt. SAC": "18:24"},
    {"Runner": "Runner 12", "Woodbridge": "17:50", "Mt. SAC": "18:52"},
    {"Runner": "Runner 13", "Woodbridge": "18:15", "Mt. SAC": "19:20"},
    {"Runner": "Runner 14", "Woodbridge": "18:45", "Mt. SAC": "19:53"},
    {"Runner": "Runner 15", "Woodbridge": "19:20", "Mt. SAC": "20:32"},
]

def time_to_seconds(time_str: str) -> float:
    """Converts 'MM:SS' or 'HH:MM:SS' string into total seconds."""
    try:
        parts = [float(p) for p in str(time_str).strip().split(":")]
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

# --- Page Setup ---
st.set_page_config(page_title="Race Time Comparer", page_icon="🏃", layout="centered")
st.title("🏃 Running Race Equivalency Comparer")

tab1, tab2 = st.tabs([
    "🏔️ XC Course Comparer (Woodbridge vs. Mt. SAC)",
    "📏 Distance & Split Calculator"
])

# ==============================================================================
# TAB 1: PAIRED-RUNNER COURSE COMPARER (WOODBRIDGE VS MT. SAC)
# ==============================================================================
with tab1:
    st.subheader("Course-to-Course Time Converter")
    st.write(
        "Compare times between two different cross-country courses by analyzing **paired runners** "
        "who raced both courses."
    )

    c_col1, c_col2 = st.columns(2)
    course_a_name = c_col1.text_input("Course 1 Name", value="Woodbridge")
    course_b_name = c_col2.text_input("Course 2 Name", value="Mt. SAC")

    st.divider()

    # Step 1: User enters their time and picks direction
    in_col1, in_col2 = st.columns(2)
    direction = in_col1.selectbox(
        "Which race did you run?",
        [f"Ran {course_a_name} → Predict {course_b_name}", f"Ran {course_b_name} → Predict {course_a_name}"]
    )

    st.write("**Your Finish Time**")
    t1, t2 = st.columns(2)
    user_min = t1.number_input("Minutes", min_value=10, max_value=60, value=16, key="xc_min")
    user_sec = t2.number_input("Seconds", min_value=0, max_value=59, value=15, key="xc_sec")
    user_total_sec = (user_min * 60) + user_sec

    st.divider()

    # Step 2: Editable 15-Runner Reference Table
    st.subheader("👥 Paired Runners Reference Sample (15 Runners)")
    st.caption(
        "Edit any time directly in the table below (MM:SS format) to use actual teammates or "
        "athletes from Athletic.net who ran both meets:"
    )

    # Rename default columns dynamically if user changes course names
    starter_df = pd.DataFrame(DEFAULT_PAIRED_RUNNERS).rename(
        columns={"Woodbridge": course_a_name, "Mt. SAC": course_b_name}
    )
    edited_df = st.data_editor(
        starter_df,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True
    )

    # Parse times and compute ratios from valid paired rows
    valid_pairs = []
    for _, row in edited_df.iterrows():
        sec_a = time_to_seconds(row.get(course_a_name, ""))
        sec_b = time_to_seconds(row.get(course_b_name, ""))
        if sec_a > 0 and sec_b > 0:
            valid_pairs.append({
                "Runner": row.get("Runner", ""),
                "sec_a": sec_a,
                "sec_b": sec_b,
                "diff_sec": sec_b - sec_a,
                "ratio_b_over_a": sec_b / sec_a
            })

    if len(valid_pairs) < 2:
        st.error("Please ensure at least 2 runners in the table have valid MM:SS times for both courses.")
    else:
        pairs_df = pd.DataFrame(valid_pairs)

        # Calculate average conversion multiplier and average time difference across the sample
        avg_ratio = pairs_df["ratio_b_over_a"].mean()
        avg_diff_sec = pairs_df["diff_sec"].mean()

        if direction.startswith(f"Ran {course_a_name}"):
            predicted_xc_sec = user_total_sec * avg_ratio
            source_course, target_course = course_a_name, course_b_name
        else:
            predicted_xc_sec = user_total_sec / avg_ratio
            source_course, target_course = course_b_name, course_a_name

        diff_from_user = predicted_xc_sec - user_total_sec
        diff_sign = "+" if diff_from_user >= 0 else "-"

        st.divider()
        st.subheader(f"📊 Prediction Based on {len(pairs_df)} Paired Runners")

        res1, res2, res3 = st.columns(3)
        res1.metric(
            label=f"Your {source_course} Time",
            value=seconds_to_time(user_total_sec)
        )
        res2.metric(
            label=f"Equivalent {target_course} Time",
            value=seconds_to_time(predicted_xc_sec),
            delta=f"{diff_sign}{seconds_to_time(abs(diff_from_user))} difference",
            delta_color="inverse"
        )
        res3.metric(
            label="Course Difficulty Factor",
            value=f"{avg_ratio:.3f}x",
            delta=f"Avg +{seconds_to_time(abs(avg_diff_sec))} slower on {course_b_name}",
            delta_color="off"
        )

        # Scatter plot comparing the 15 paired runners
        st.write(f"**📈 {course_a_name} vs. {course_b_name} Sample Comparison (Minutes)**")
        plot_df = pd.DataFrame({
            f"{course_a_name} (min)": (pairs_df["sec_a"] / 60.0).round(2),
            f"{course_b_name} (min)": (pairs_df["sec_b"] / 60.0).round(2),
        })
        st.scatter_chart(
            plot_df,
            x=f"{course_a_name} (min)",
            y=f"{course_b_name} (min)",
            color="#FF4B4B"
        )

# ==============================================================================
# TAB 2: STANDARD DISTANCE & SPLIT CALCULATOR
# ==============================================================================
with tab2:
    st.write("Enter a race or distance you finished and your time to see your equivalent performance across standard distances.")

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

    st.divider()
    time1_sec = (hours * 3600) + (minutes * 60) + seconds

    if time1_sec <= 0:
        st.warning("Please enter a valid finish time greater than 0 seconds.")
    else:
        predicted_sec = time1_sec * ((dist2_km / dist1_km) ** FATIGUE_FACTOR)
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

        st.divider()
        st.subheader(f"⏱️ Lap & Split Calculator ({race2_label})")

        s_col1, s_col2 = st.columns(2)
        split_choice = s_col1.selectbox("Split Interval", list(SPLIT_INTERVALS.keys()), index=0)
        strategy_choice = s_col2.selectbox(
            "Pacing Strategy",
            ["Even Splits", "Negative Splits (Faster 2nd Half)", "Positive Splits (Faster 1st Half)"],
            index=0
        )

        if strategy_choice != "Even Splits":
            shift_input = st.slider("Pacing Shift Intensity (%)", min_value=1, max_value=8, value=3, step=1)
            shift_pct = shift_input / 100.0
        else:
            shift_pct = 0.0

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
            st.bar_chart(chart_df, x="Split", y="Split Duration (sec)", color="#FF4B4B")

        with st.expander("View Full Lap-by-Lap Pacing Chart", expanded=True):
            st.dataframe(splits_table, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("📋 Full Distance Breakdown")
        table_data = []
        pace_chart_rows = []
        for name, dist in RACES.items():
            if dist is not None:
                eq_sec = time1_sec * ((dist / dist1_km) ** FATIGUE_FACTOR)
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
