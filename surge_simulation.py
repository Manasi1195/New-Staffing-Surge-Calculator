# surge_simulation.py
#
# Question: the Erlang C plan works on a normal day, but what happens on a
# storm day when calls suddenly jump far above the forecast?
#
# How it works:
#   1. Build the normal Erlang C staffing plan (from staffing_calculator.py).
#   2. Simulate a day of calls one by one: random arrival times, random handle
#      times, and each call goes to the first agent who becomes free.
#   3. Measure the real service level and wait times.
#   4. Compare four scenarios:
#        A. Normal day          - calls match the forecast
#        B. Storm day           - calls jump in the afternoon, staffing unchanged
#        C. Storm + buffer      - same storm, but 15% extra agents planned all day
#        D. Storm + late fix    - managers re-staff for the storm, but one hour late
#
# Only uses Python's built-in modules. Charts are made only if matplotlib is installed.
#
# Run it with:   python surge_simulation.py

import random
import math
import csv
import os

from staffing_calculator import (
    AHT, SL_TARGET, TARGET_TIME, DAILY_CALLS, OPEN_HOUR, CLOSE_HOUR,
    hourly_forecast, build_staffing_plan, traffic_erlangs, agents_needed, hour_label
)


# ---------------------------------------------------------------
# SIMULATION SETTINGS
# ---------------------------------------------------------------
STORM_HOURS = [13, 14, 15]   # storm hits from 1 PM to 4 PM
STORM_MULTIPLIER = 1.8       # calls during the storm are 1.8x the forecast
BUFFER_PCT = 15              # scenario C: plan 15% more agents every hour
NUM_RUNS = 200               # repeat each day 200 times and average (randomness evens out)
RANDOM_SEED = 42             # fixed seed so results are the same every time you run it


# ---------------------------------------------------------------
# Simulate one day of calls
#
# calls_by_hour  : how many calls ACTUALLY arrive in each hour
# agents_by_hour : how many agents are on the phones in each hour
#
# Returns a list of (hour the call arrived, seconds the caller waited)
# ---------------------------------------------------------------
def simulate_one_day(calls_by_hour, agents_by_hour):
    max_agents = max(agents_by_hour.values())

    # agent_free_at[i] = the time (in seconds since midnight) agent i finishes their current call
    agent_free_at = [0.0] * max_agents

    results = []
    for hour in sorted(calls_by_hour):
        hour_start = hour * 3600
        hour_end = hour_start + 3600
        arrival_rate = calls_by_hour[hour] / 3600     # calls per second in this hour
        agents_on_shift = agents_by_hour[hour]

        if arrival_rate == 0:
            continue

        # first call of the hour
        t = hour_start + random.expovariate(arrival_rate)

        while t < hour_end:
            # find the agent (among those on shift) who is free the earliest
            on_shift = agent_free_at[:agents_on_shift]
            earliest_free = min(on_shift)
            agent = on_shift.index(earliest_free)

            # the call starts when it arrives, or when that agent becomes free if later
            start_time = max(t, earliest_free)
            wait = start_time - t

            # random handle time, averaging AHT seconds
            handle_time = random.expovariate(1 / AHT)
            agent_free_at[agent] = start_time + handle_time

            results.append((hour, wait))

            # time until the next call arrives
            t = t + random.expovariate(arrival_rate)

    return results


# ---------------------------------------------------------------
# Run the day many times and calculate service level and ASA per hour
# ---------------------------------------------------------------
def run_scenario(calls_by_hour, agents_by_hour):
    answered_in_time = {h: 0 for h in calls_by_hour}
    total_calls = {h: 0 for h in calls_by_hour}
    total_wait = {h: 0.0 for h in calls_by_hour}

    for run in range(NUM_RUNS):
        for hour, wait in simulate_one_day(calls_by_hour, agents_by_hour):
            total_calls[hour] += 1
            total_wait[hour] += wait
            if wait <= TARGET_TIME:
                answered_in_time[hour] += 1

    by_hour = {}
    for h in calls_by_hour:
        if total_calls[h] > 0:
            sl = answered_in_time[h] / total_calls[h] * 100
            asa = total_wait[h] / total_calls[h]
        else:
            sl, asa = 100.0, 0.0
        by_hour[h] = {"sl": round(sl, 1), "asa": round(asa, 1)}

    whole_day_sl = sum(answered_in_time.values()) / sum(total_calls.values()) * 100
    whole_day_asa = sum(total_wait.values()) / sum(total_calls.values())
    return by_hour, round(whole_day_sl, 1), round(whole_day_asa, 1)


# ---------------------------------------------------------------
# Main program
# ---------------------------------------------------------------
if __name__ == "__main__":
    random.seed(RANDOM_SEED)
    os.makedirs("results", exist_ok=True)

    # 1. Forecast and normal Erlang C plan
    forecast = hourly_forecast(DAILY_CALLS, OPEN_HOUR, CLOSE_HOUR)
    plan = build_staffing_plan(forecast)
    planned_agents = {r["hour"]: r["agents"] for r in plan}
    erlang_sl = {r["hour"]: r["service_level_pct"] for r in plan}

    # 2. Storm day volumes: same forecast, but storm hours are multiplied
    storm_calls = {}
    for h in forecast:
        if h in STORM_HOURS:
            storm_calls[h] = round(forecast[h] * STORM_MULTIPLIER)
        else:
            storm_calls[h] = forecast[h]

    # 3. Scenario C staffing: add a buffer to every hour
    buffer_agents = {}
    for h in planned_agents:
        buffer_agents[h] = math.ceil(planned_agents[h] * (1 + BUFFER_PCT / 100))

    # 4. Scenario D staffing: re-plan with Erlang C for the real storm volume,
    #    but only from the SECOND storm hour (it takes an hour to call people in)
    late_agents = dict(planned_agents)
    for h in STORM_HOURS[1:]:
        A = traffic_erlangs(storm_calls[h], AHT)
        late_agents[h] = agents_needed(A, SL_TARGET, TARGET_TIME, AHT)

    scenarios = [
        ("A. Normal day", forecast, planned_agents),
        ("B. Storm day", storm_calls, planned_agents),
        ("C. Storm + " + str(BUFFER_PCT) + "% buffer", storm_calls, buffer_agents),
        ("D. Storm + late re-staff", storm_calls, late_agents),
    ]

    results = {}
    for name, calls, agents in scenarios:
        print("Simulating", name, "...")
        results[name] = run_scenario(calls, agents)

    # 5. Print the hour-by-hour comparison
    print()
    print("Service level (% of calls answered within", TARGET_TIME, "sec) by hour")
    print()
    header = "{:<7} {:>6} {:>7} {:>8}".format("Hour", "Fcst", "Storm", "ErlangC")
    for name, _, _ in scenarios:
        header += " {:>9}".format(name[:2].strip())
    print(header)
    print("-" * len(header))

    rows_for_csv = []
    for h in sorted(forecast):
        line = "{:<7} {:>6} {:>7} {:>7}%".format(hour_label(h), forecast[h], storm_calls[h], erlang_sl[h])
        row = {"hour": h, "forecast_calls": forecast[h], "storm_calls": storm_calls[h],
               "erlang_c_planned_sl": erlang_sl[h]}
        for name, _, _ in scenarios:
            sl = results[name][0][h]["sl"]
            line += " {:>8}%".format(sl)
            row[name] = sl
        print(line)
        rows_for_csv.append(row)

    # 6. Print the whole-day summary
    print()
    print("Whole-day summary")
    print("-" * 66)
    print("{:<28} {:>10} {:>12} {:>12}".format("Scenario", "Day SL%", "Avg wait(s)", "Agent-hours"))
    for name, calls, agents in scenarios:
        _, day_sl, day_asa = results[name]
        print("{:<28} {:>9}% {:>12} {:>12}".format(name, day_sl, day_asa, sum(agents.values())))
    print("-" * 66)
    print("Agent-hours = total staffing cost of the plan (agents x hours).")

    with open("results/scenario_results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows_for_csv[0].keys()))
        writer.writeheader()
        writer.writerows(rows_for_csv)
    print()
    print("Saved: results/scenario_results.csv")

    # 7. Chart (optional - only if matplotlib is installed)
    try:
        import matplotlib
        matplotlib.use("Agg")       # save to a file instead of opening a window
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed - skipping the chart. (pip install matplotlib)")
    else:
        hours = sorted(forecast)
        labels = [hour_label(h) for h in hours]
        plt.figure(figsize=(10, 5))
        plt.axvspan(hours.index(STORM_HOURS[0]) - 0.5, hours.index(STORM_HOURS[-1]) + 0.5,
                    color="lightgray", alpha=0.5, label="Storm hours")
        for name, _, _ in scenarios:
            plt.plot(range(len(hours)), [results[name][0][h]["sl"] for h in hours],
                     marker="o", label=name)
        plt.axhline(SL_TARGET, color="black", linestyle="--", linewidth=1, label="SL target")
        plt.xticks(range(len(hours)), labels, rotation=45)
        plt.ylabel("Service level (%)")
        plt.ylim(0, 105)
        plt.title("Erlang C staffing on a normal day vs a storm day (simulated)")
        plt.legend(loc="lower left", fontsize=9)
        plt.tight_layout()
        plt.savefig("results/service_level_chart.png", dpi=150)
        print("Saved: results/service_level_chart.png")
