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

# Built-in baseline sample of matched runners who ran both Woodbridge & Mt. SAC
BUILTIN_ATHLETIC_NET_DATA = [
    {"Athlete": "Owen Powell", "Woodbridge": "13:30.3", "Mt. SAC": "14:12.0"},
    {"Athlete": "Abdinasir Hassan", "Woodbridge": "13:35.5", "Mt. SAC": "14:18.0"},
    {"Athlete": "Evan Noonan", "Woodbridge": "13:41.3", "Mt. SAC": "14:24.0"},
    {"Athlete": "Jaxon Northcutt", "Woodbridge": "13:42.4", "Mt. SAC": "14:26.0"},
    {"Athlete": "Aidan Antonio", "Woodbridge": "13:47.6", "Mt. SAC": "14:32.0"},
    {"Athlete": "Mario Montoya", "Woodbridge": "14:07.5", "Mt. SAC": "14:50.0"},
    {"Athlete": "Yohan Anderson", "Woodbridge": "14:06.8", "Mt. SAC": "14:51.0"},
    {"Athlete": "Dresden Taylor", "Woodbridge": "14:07.4", "Mt. SAC": "14:53.0"},
    {"Athlete": "Eli Zasloff", "Woodbridge": "14:07.3", "Mt. SAC": "14:52.0"},
    {"Athlete": "Matteo Sanchez", "Woodbridge": "14:19.9", "Mt. SAC": "15:06.0"},
    {"Athlete": "Joaquim Sandoval", "Woodbridge": "14:28.6", "Mt. SAC": "15:16.0"},
    {"Athlete": "Samuel Aina", "Woodbridge": "14:33.1", "Mt. SAC": "15:21.0"},
    {"Athlete": "Oren Hill", "Woodbridge": "14:51.0", "Mt. SAC": "15:40.0"},
    {"Athlete": "Gabriel Zamora", "Woodbridge": "15:12.2", "Mt. SAC": "16:04.0"},
    {"Athlete": "Xavier Garcia", "Woodbridge": "15:26.3", "Mt. SAC": "16:19.0"},
    {"Athlete": "Finn Lukkarila", "Woodbridge": "15:40.6", "Mt. SAC": "16:35.0"},
    {"Athlete": "Javan Pelascini", "Woodbridge": "15:47.3", "Mt. SAC": "16:43.0"},
    {"Athlete": "Ben Schaenzer", "Woodbridge": "15:52.5", "Mt. SAC": "16:49.0"},
    {"Athlete": "Dominic de Vicente", "Woodbridge": "16:00.2", "Mt. SAC": "16:58.0"},
    {"Athlete": "Dylan Carollo", "Woodbridge": "16:03.4", "Mt. SAC": "17:02.0"},
    {"Athlete": "Ryan Bader", "Woodbridge": "16:18.5", "Mt. SAC": "17:19.0"},
    {"Athlete": "Aiden Christensen", "Woodbridge": "16:26.8", "Mt. SAC": "17:28.0"},
    {"Athlete": "Isaac Ortiz", "Woodbridge": "16:31.4", "Mt. SAC": "17:34.0"},
    {"Athlete": "Sabina Cruz", "Woodbridge": "16:50.7", "Mt. SAC": "17:55.0"},
    {"Athlete": "Emily Bell", "Woodbridge": "17:04.2", "Mt. SAC": "18:10.0"},
    {"Athlete": "Cricket Phipps", "Woodbridge": "17:07.7", "Mt. SAC": "18:14.0"},
    {"Athlete": "Marina Avila", "Woodbridge": "17:17.9", "Mt. SAC": "18:26.0"},
    {"Athlete": "Abigail Collier", "Woodbridge": "17:42.6", "Mt. SAC": "18:53.0"},
    {"Athlete": "Kendyl Taylor", "Woodbridge": "18:03.7", "Mt. SAC": "19:16.0"},
    {"Athlete": "Mia Hollar", "Woodbridge": "18:12.0", "Mt. SAC": "19:25.0"},
    {"Athlete": "Isabel Villarreal", "Woodbridge": "18:24.6", "Mt. SAC": "19:39.0"},
    {"Athlete": "Holly Thorall", "Woodbridge": "18:43.3", "Mt. SAC": "19:59.0"},
    {"Athlete": "Olivia Scogin", "Woodbridge": "18:44.7", "Mt. SAC": "20:01.0"},
    {"Athlete": "Maycee Brady", "Woodbridge": "19:07.0", "Mt. SAC": "20:26.0"},
    {"Athlete": "Jessica Emordi", "Woodbridge": "19:51.2", "Mt. SAC": "21:14.0"},
    {"Athlete": "Eliana Garcia", "Woodbridge": "20:52.9", "Mt. SAC": "22:21.0"},
]

def time_to_seconds(time_str: str) -> float:
    """Converts 'MM:SS', 'MM:SS.s', or 'HH:MM:SS' string into total seconds."""
    try:
        clean = str(time_str).strip()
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

# --- Page Setup ---
st.set_page_config(page_title="Race Time Comparer", page_icon="🏃", layout="centered")
st.title("🏃 Running Race Equivalency Comparer")

tab1, tab2 = st.tabs([
    "🏔️ XC Course Comparer (Athletic.net Match)",
    "📏 Distance & Split Calculator"
])

# ==============================================================================
# TAB 1: FULL-FIELD PAIRED-RUNNER COURSE COMPARER
# ==============================================================================
with tab1:
    st.subheader("Course-to-Course Time Converter")
    st.write(
        "Enter your time from one course to predict what you would run on another course based on "
        "**every runner who raced both**."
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

    with in_col2:
        st.write("**Your Finish Time**")
        t1, t2 = st.columns(2)
        user_min = t1.number_input("Minutes", min_value=10, max_value=60, value=16, key="xc_min")
        user_sec = t2.number_input("Seconds", min_value=0, max_value=59, value=15, key="xc_sec")
    user_total_sec = (user_min * 60) + user_sec

    st.divider()

    # Step 2: Optional Athletic.net CSV Uploader (matches every runner automatically)
    with st.expander("📂 Upload Full Meet Results from Athletic.net (CSV)", expanded=False):
        st.write(
            "Upload two exported CSV result sheets from Athletic.net (one for each meet) containing "
            "`Athlete` and `Time` columns. The app will automatically match **every runner** who ran both meets."
        )
        u_col1, u_col2 = st.columns(2)
        file_a = u_col1.file_uploader(f"Upload {course_a_name} Results (.csv)", type=["csv"], key="csv_a")
        file_b = u_col2.file_uploader(f"Upload {course_b_name} Results (.csv)", type=["csv"], key="csv_b")

    matched_rows = []

    if file_a is not None and file_b is not None:
        df_a = pd.read_csv(file_a)
        df_b = pd.read_csv(file_b)

        # Normalize column names
        df_a.columns = [c.strip() for c in df_a.columns]
        df_b.columns = [c.strip() for c in df_b.columns]

        if "Athlete" in df_a.columns and "Time" in df_a.columns and "Athlete" in df_b.columns and "Time" in df_b.columns:
            df_a["clean_name"] = df_a["Athlete"].astype(str).str.strip().str.lower()
            df_b["clean_name"] = df_b["Athlete"].astype(str).str.strip().str.lower()

            # Keep each athlete's fastest time per meet
            df_a["sec_a"] = df_a["Time"].apply(time_to_seconds)
            df_b["sec_b"] = df_b["Time"].apply(time_to_seconds)
            df_a = df_a[df_a["sec_a"] > 0].sort_values("sec_a").drop_duplicates("clean_name")
            df_b = df_b[df_b["sec_b"] > 0].sort_values("sec_b").drop_duplicates("clean_name")

            merged = pd.merge(df_a, df_b, on="clean_name", suffixes=("_a", "_b"))
            for _, r in merged.iterrows():
                matched_rows.append({
                    "Athlete": r["Athlete_a"],
                    "sec_a": r["sec_a"],
                    "sec_b": r["sec_b"]
                })
        else:
            st.error("Both CSV files must include 'Athlete' and 'Time' columns.")
    else:
        # Use built-in Athletic.net dataset
        for row in BUILTIN_ATHLETIC_NET_DATA:
            matched_rows.append({
                "Athlete": row["Athlete"],
                "sec_a": time_to_seconds(row["Woodbridge"]),
                "sec_b": time_to_seconds(row["Mt. SAC"])
            })

    if len(matched_rows) < 2:
        st.warning("Not enough matched runners found across both files. Make sure both CSVs contain matching athlete names.")
    else:
        pairs_df = pd.DataFrame(matched_rows)

        # Fit linear regression across ALL matched runners
        slope, intercept = fit_linear_regression(
            pairs_df["sec_a"].tolist(),
            pairs_df["sec_b"].tolist()
        )

        if direction.startswith(f"Ran {course_a_name}"):
            predicted_xc_sec = (slope * user_total_sec) + intercept
            source_course, target_course = course_a_name, course_b_name
        else:
            predicted_xc_sec = (user_total_sec - intercept) / slope if slope != 0 else user_total_sec
            source_course, target_course = course_b_name, course_a_name

        diff_from_user = predicted_xc_sec - user_total_sec
        diff_sign = "+" if diff_from_user >= 0 else "-"
        avg_ratio = (pairs_df["sec_b"] / pairs_df["sec_a"]).mean()

        st.subheader(f"📊 Prediction Based on All {len(pairs_df)} Matched Runners")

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
            label="Matched Sample Size",
            value=f"{len(pairs_df)} Runners",
            delta=f"Avg ratio: {avg_ratio:.3f}x",
            delta_color="off"
        )

        # Full-field scatter plot for every runner who ran both
        st.write(f"**📈 Every Matched Runner: {course_a_name} vs. {course_b_name} (Minutes)**")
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
        st.caption(
            f"Each dot represents a runner from Athletic.net who completed both {course_a_name} and {course_b_name}."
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
