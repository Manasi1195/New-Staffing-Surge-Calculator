# New-Staffing-Surge-Calculator
# Staffing Calculator + Storm Day Simulation

A contact center staffing tool built in Python. It has two parts:

1. **Staffing calculator** - uses the Erlang C formula to work out how many agents are needed every hour.
2. **Storm day simulation** - tests what happens to that staffing plan when calls suddenly jump above the forecast, like during a power outage.

---

## Why I built this

I work in workforce management. Our staffing plans are built days in advance from a call forecast. On a normal day they work well. But when something unexpected happens, like a storm knocking out power, calls jump far above the forecast and the plan stops working right when customers need us most.

I wanted to answer two simple questions:
- **How badly does a normal staffing plan fail on a storm day?**
- **What is the best way to respond: add extra staff all day, or react once the storm hits?**

---

## Part 1: Staffing calculator (`staffing_calculator.py`)

| Input | Output |
|---|---|
| Average handle time (AHT) | Agents needed each hour |
| Service level target (80% of calls answered in 20 sec) | Headcount to schedule (after shrinkage) |
| Daily call volume | Service level, average wait (ASA) and occupancy for each hour |
| Shrinkage % (breaks, training, absence) | Peak headcount for the day |

The daily calls are spread across the day using a bell curve, so the busiest hours are around midday.

### Settings (at the top of the file)
```python
AHT = 240              # average handle time per call, in seconds
SL_TARGET = 80         # answer 80% of calls...
TARGET_TIME = 20       # ...within 20 seconds
SHRINKAGE = 20         # % of time agents are off the phones
DAILY_CALLS = 1200     # total calls forecast for the day
OPEN_HOUR = 6          # opens at 6 AM
CLOSE_HOUR = 18        # closes at 6 PM
```

### Formulas used

| What it calculates | Formula |
|---|---|
| Traffic (how many agents' worth of work) | A = calls per hour × AHT / 3600 |
| Chance a caller has to wait (Erlang C) | C(N, A) |
| Service level | SL = 1 − C(N, A) × e^(−(N − A) × T / AHT) |
| Average speed of answer | ASA = C(N, A) × AHT / (N − A) |
| Occupancy (how busy agents are) | A / N |
| Headcount to schedule | N / (1 − shrinkage) |

N = number of agents, T = answer target (20 seconds).
The calculator starts with just enough agents and adds one at a time until the service level target is met.

---

## Part 2: Storm day simulation (`surge_simulation.py`)

The simulation creates a day of calls one by one. Each call arrives at a random time, takes a random amount of time to handle, and goes to the first agent who is free. It then measures how long each caller actually waited.

I compared four scenarios:

| Scenario | What happens |
|---|---|
| A. Normal day | Calls match the forecast. Staffing follows the Erlang C plan. |
| B. Storm day | Calls are 1.8x higher from 1 PM to 4 PM. Staffing does not change. |
| C. Storm + 15% buffer | Same storm, but 15% extra agents are scheduled all day "just in case". |
| D. Storm + late re-staff | Same storm. Extra agents are called in, but only from the second storm hour (one hour late). |

Each day is simulated 200 times and averaged, so the results are not just luck.

---

## Results

![Service level chart](results/service_level_chart.png)

| Scenario | Service level for the day | Average wait | Staffing cost (agent-hours) |
|---|---|---|---|
| A. Normal day | 86.8% | 13 sec | 119 |
| B. Storm day | 45.0% | 672 sec (11 min) | 119 |
| C. Storm + 15% buffer | 60.9% | 169 sec | 142 |
| D. Storm + late re-staff | 68.8% | 98 sec | 132 |

### What I learned

1. **The simulation matches the formula on a normal day.** That tells me the simulation is working correctly.
2. **The problem lasts longer than the storm.** The storm ends at 4 PM, but service is still close to 0% at 4 PM because of all the callers still waiting in the queue. The Erlang C formula looks at each hour on its own, so it cannot show this.
3. **Extra staff all day is expensive and still not enough.** The 15% buffer costs 23 more agent-hours but only fixes part of the problem.
4. **Reacting quickly works better than over-staffing.** Even reacting one hour late gave better service at a lower cost than the buffer. Being able to change the plan fast matters more than having extra people sitting around.

---

## How to run it

The code only uses tools that come with Python, so it works on any Python 3 version. `matplotlib` is only needed for the chart.

**In GitHub Codespaces (no setup):**
Click the green **Code** button → **Codespaces** → **Create codespace**, then in the terminal type:
```
python staffing_calculator.py
python surge_simulation.py
```

**On your own computer:**
```
python staffing_calculator.py
python surge_simulation.py
```
For the chart, run `pip install matplotlib` first.

### Output files (saved in the `results` folder)
- `staffing_plan.csv` - the hour-by-hour staffing plan
- `scenario_results.csv` - service level for every hour in each scenario
- `service_level_chart.png` - the chart above

---

## Limitations

- The call volumes and the storm are made up, not real data.
- Callers never hang up in the simulation. In real life some would, so the storm queues look worse here than they would be.
- Handle time has the same average all day.

## Next steps

- Test it with real call data from actual storm days
- Add callers hanging up (abandonment)
- Use weather forecasts to predict a surge before it happens, so staffing can change earlier

---

## Tools used
- Python 3
- `math`, `random`, `csv`, `os` - built into Python
- `matplotlib` - chart (optional)
