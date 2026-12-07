# staffing_calculator.py
#
# Contact center staffing calculator using the Erlang C formula.
# For each hour of the day it works out how many agents are needed
# to hit a service level target (for example 80% of calls answered in 20 seconds).
#
# Only uses Python's built-in modules (math, csv, os), so nothing needs installing.
#
# Run it with:   python staffing_calculator.py

import math
import csv
import os


# ---------------------------------------------------------------
# INPUT SETTINGS (change these to try different scenarios)
# ---------------------------------------------------------------
AHT = 240              # average handle time per call, in seconds
SL_TARGET = 80         # service level target, in percent
TARGET_TIME = 20       # answer target, in seconds (80% of calls answered within 20 sec)
SHRINKAGE = 20         # percent of paid time agents are not on the phones (breaks, training, absence)
DAILY_CALLS = 1200     # total calls forecast for the day
OPEN_HOUR = 6          # contact center opens at 6 AM
CLOSE_HOUR = 18        # and closes at 6 PM (12 operating hours)

# How the daily calls are spread across the day: a bell curve that peaks around midday.
# One weight per hour of a 24 hour day (index 0 = midnight, 12 = noon). Bigger weight = busier hour.
HOUR_WEIGHTS = [0.1, 0.1, 0.1, 0.1, 0.1, 0.2,     # 12 AM - 5 AM
                0.4, 0.6, 0.8, 1.0, 1.1, 1.2,     # 6 AM - 11 AM
                1.2, 1.1, 1.0, 0.9, 0.8, 0.6,     # 12 PM - 5 PM
                0.4, 0.3, 0.2, 0.2, 0.1, 0.1]     # 6 PM - 11 PM


# ---------------------------------------------------------------
# STEP 1: Spread the daily forecast across the operating hours
# ---------------------------------------------------------------
def hourly_forecast(daily_calls, open_hour, close_hour):
    # take only the weights for the hours we are open
    weights = HOUR_WEIGHTS[open_hour:close_hour]
    total_weight = sum(weights)

    forecast = {}
    for i in range(len(weights)):
        hour = open_hour + i
        # each hour gets its share of the daily calls
        forecast[hour] = round(daily_calls * weights[i] / total_weight)
    return forecast


# ---------------------------------------------------------------
# STEP 2: Traffic intensity in Erlangs
#   arrival rate (calls per second)  = calls in hour / 3600
#   traffic A (Erlangs)              = arrival rate x AHT
# 1 Erlang means one agent busy for the whole hour.
# ---------------------------------------------------------------
def traffic_erlangs(calls_in_hour, aht):
    arrival_rate = calls_in_hour / 3600
    return arrival_rate * aht


# ---------------------------------------------------------------
# STEP 3: Erlang C = probability that a caller has to wait
#
#              (A^N / N!) x N / (N - A)
#   C(N,A) = -------------------------------------------------
#             sum(A^k / k!, k = 0..N-1) + (A^N / N!) x N / (N - A)
#
#   N = number of agents, A = traffic in Erlangs. N must be bigger than A,
#   otherwise calls arrive faster than agents can handle them and everyone waits.
# ---------------------------------------------------------------
def erlang_c(agents, traffic):
    if agents <= traffic:
        return 1.0      # not enough agents: every caller waits

    top = (traffic ** agents / math.factorial(agents)) * (agents / (agents - traffic))

    bottom_sum = 0
    for k in range(agents):
        bottom_sum = bottom_sum + traffic ** k / math.factorial(k)

    return top / (bottom_sum + top)


# ---------------------------------------------------------------
# STEP 4: Service level, average speed of answer (ASA) and occupancy
#   SL        = 1 - C(N,A) x e^( -(N - A) x target_time / AHT )
#   ASA       = C(N,A) x AHT / (N - A)
#   Occupancy = A / N
# ---------------------------------------------------------------
def service_level(agents, traffic, target_time, aht):
    if agents <= traffic:
        return 0.0
    wait_prob = erlang_c(agents, traffic)
    return 1 - wait_prob * math.exp(-(agents - traffic) * target_time / aht)


def average_speed_of_answer(agents, traffic, aht):
    if agents <= traffic:
        return float("inf")
    return erlang_c(agents, traffic) * aht / (agents - traffic)


def occupancy(agents, traffic):
    return traffic / agents


# ---------------------------------------------------------------
# STEP 5: Find the smallest number of agents that meets the SL target.
# Start just above the traffic and add one agent at a time.
# ---------------------------------------------------------------
def agents_needed(traffic, sl_target, target_time, aht):
    agents = math.ceil(traffic) + 1
    while service_level(agents, traffic, target_time, aht) < sl_target / 100:
        agents = agents + 1
    return agents


# ---------------------------------------------------------------
# STEP 6: Add shrinkage to get scheduled headcount
#   headcount = agents / (1 - shrinkage%)
# ---------------------------------------------------------------
def headcount_with_shrinkage(agents, shrinkage):
    return math.ceil(agents / (1 - shrinkage / 100))


# ---------------------------------------------------------------
# Build the full hour-by-hour staffing plan
# ---------------------------------------------------------------
def build_staffing_plan(forecast):
    plan = []
    for hour in sorted(forecast):
        calls = forecast[hour]
        A = traffic_erlangs(calls, AHT)
        N = agents_needed(A, SL_TARGET, TARGET_TIME, AHT)
        row = {
            "hour": hour,
            "calls": calls,
            "traffic": round(A, 2),
            "agents": N,
            "headcount": headcount_with_shrinkage(N, SHRINKAGE),
            "occupancy_pct": round(occupancy(N, A) * 100, 1),
            "asa_sec": round(average_speed_of_answer(N, A, AHT), 1),
            "service_level_pct": round(service_level(N, A, TARGET_TIME, AHT) * 100, 1),
        }
        plan.append(row)
    return plan


def hour_label(hour):
    # turns 14 into "2 PM"
    if hour == 0:
        return "12 AM"
    if hour < 12:
        return str(hour) + " AM"
    if hour == 12:
        return "12 PM"
    return str(hour - 12) + " PM"


def print_plan(plan):
    print()
    print("Hour     Calls  Traffic  Agents  Headcount  Occupancy  ASA(s)  SL%")
    print("-" * 68)
    for r in plan:
        print("{:<8} {:>5}  {:>7}  {:>6}  {:>9}  {:>8}%  {:>6}  {:>5}".format(
            hour_label(r["hour"]), r["calls"], r["traffic"], r["agents"],
            r["headcount"], r["occupancy_pct"], r["asa_sec"], r["service_level_pct"]))
    print("-" * 68)
    print("Peak headcount needed:", max(r["headcount"] for r in plan))
    print()


def save_plan_csv(plan, filename):
    with open(filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(plan[0].keys()))
        writer.writeheader()
        writer.writerows(plan)


# This part only runs when you run this file directly
# (not when surge_simulation.py imports the functions above).
if __name__ == "__main__":
    forecast = hourly_forecast(DAILY_CALLS, OPEN_HOUR, CLOSE_HOUR)
    plan = build_staffing_plan(forecast)

    print("Erlang C staffing plan")
    print("AHT =", AHT, "sec | Target =", SL_TARGET, "% in", TARGET_TIME,
          "sec | Shrinkage =", SHRINKAGE, "% | Daily calls =", DAILY_CALLS)
    print_plan(plan)

    os.makedirs("results", exist_ok=True)   # create the results folder if it is missing
    save_plan_csv(plan, "results/staffing_plan.csv")
    print("Saved: results/staffing_plan.csv")
