"""
Builds data_raw.csv: an hourly passport-control log for INTERNATIONAL ARRIVALS at
Almaty International Airport (Terminal 2), 1 Jan - 30 Jun 2026.

Real base (see data_note.pdf / sources.md):
  * flight schedule shape  - official arrivals board alaport.com (API publicgateway.trevaworld.com),
                              international arrivals of 09.12.2026, 53 physical flights after codeshare dedup
                              -> raw_source/alaport_arrivals_board_2026-12-08.csv
  * arrival delays          - same board, scheduled vs actual landing times of 08.12.2026
  * 32 passport booths in the arrival hall, 4 automated gates for citizens (Astana Times, 25.06.2024)
  * manual passport check up to ~3 min, automated 15-50 s (TAV / ALA management, 2026)
  * traffic level            - 11.9 mln pax in 2025, Jan-Sep 2026 9.47 mln, international +11% (TAV / AA)
Everything else is an explicit assumption listed in ASSUMPTIONS below. Random seed is fixed.

Run:  python3 simulate_data.py      (needs numpy, pandas; ~20 s)
"""
import numpy as np
import pandas as pd
from pathlib import Path

SEED = 42
rng = np.random.default_rng(SEED)
HERE = Path(__file__).parent

ASSUMPTIONS = dict(
    period=("2026-01-01", "2026-06-30"),
    month_factor={1: 0.95, 2: 0.85, 3: 0.95, 4: 1.00, 5: 1.05, 6: 1.15},  # vs the December base day
    weekday_factor={0: 0.97, 1: 0.93, 2: 0.95, 3: 1.00, 4: 1.05, 5: 1.05, 6: 1.05},
    time_jitter_min=20,          # schedules shift between days; sd of the shift around real slot times
    seats=([150, 180, 186, 212, 260, 290], [0.10, 0.40, 0.20, 0.17, 0.08, 0.05]),
    load_factor_beta=(16, 4),    # mean 0.80
    # arrival delay mixture (minutes): on time / moderately late / very late
    delay_mix=dict(p=[0.72, 0.22, 0.06], ontime=(-2, 8), late_exp=45, late_shift=15, vlate_exp=150, vlate_shift=60),
    walk_min=(8, 20),            # on-block -> passport hall
    deplane_spread_min=15,       # first to last passenger of a flight reaches the hall
    share_foreign=(0.30, 0.60),  # uniform per flight
    egate_use_citizens=0.30,     # share of citizens who use automated gates
    service_mean_s=dict(citizen=55, foreign=110, egate=30),
    # booths staffed by the clock (roster), NOT by the flight schedule
    roster={h: (10 if h < 6 else 12) for h in range(24)},
    absent_p=0.10,               # each rostered booth closed with this probability in an hour
    egates=4, egate_up_p=0.85,
)
A = ASSUMPTIONS


def load_base_schedule():
    b = pd.read_csv(HERE / "raw_source" / "alaport_arrivals_board_2026-12-08.csv")
    b["stad"] = pd.to_datetime(b["stad"], format="%d.%m.%Y %H:%M")
    day = b[(b["stad"].dt.date == pd.Timestamp("2026-12-09").date()) & (b["remark"] != "CANCELLED")]
    day = day.drop_duplicates(["stad", "origin_iata"])           # codeshares = one aircraft
    return (day["stad"].dt.hour * 60 + day["stad"].dt.minute).to_numpy()


def sample_delay(n):
    d = A["delay_mix"]
    k = rng.choice(3, size=n, p=d["p"])
    out = rng.normal(*d["ontime"], n)
    out[k == 1] = d["late_shift"] + rng.exponential(d["late_exp"], (k == 1).sum())
    out[k == 2] = d["vlate_shift"] + rng.exponential(d["vlate_exp"], (k == 2).sum())
    return out


def build_flights(base_min):
    days = pd.date_range(*A["period"], freq="D")
    rows = []
    for day in days:
        factor = A["month_factor"][day.month] * A["weekday_factor"][day.weekday()]
        # each real slot operates with prob. min(factor, 0.97); extra flights above that are added
        # around randomly chosen real slots (wider time spread)
        keep = base_min[rng.random(len(base_min)) < min(factor, 0.97)]
        n_extra = rng.poisson(max(factor - 0.97, 0) * len(base_min))
        extra = rng.choice(base_min, n_extra) + rng.normal(0, 45, n_extra)
        slots = np.concatenate([keep, extra])
        n = len(slots)
        sched = np.round((slots + rng.normal(0, A["time_jitter_min"], n)) / 5) * 5
        sched = np.clip(sched, 0, 24 * 60 - 5)
        seats = rng.choice(A["seats"][0], size=n, p=A["seats"][1])
        lf = rng.beta(*A["load_factor_beta"], n)
        rows.append(pd.DataFrame({
            "sched": day + pd.to_timedelta(sched, "min"),
            "pax": np.round(seats * lf).astype(int),
            "delay_min": sample_delay(n),
            "share_foreign": rng.uniform(*A["share_foreign"], n),
        }))
    f = pd.concat(rows, ignore_index=True)
    f["onblock"] = f["sched"] + pd.to_timedelta(f["delay_min"], "min")
    return f.sort_values("onblock").reset_index(drop=True)


def passengers(f, t0):
    """one row per passenger: minute they reach the passport hall, lane, flight index"""
    walk = rng.uniform(*A["walk_min"], len(f))
    rep = np.repeat(np.arange(len(f)), f["pax"].to_numpy())
    on_min = ((f["onblock"] - t0).dt.total_seconds() / 60).to_numpy()
    t = on_min[rep] + walk[rep] + rng.uniform(0, A["deplane_spread_min"], len(rep))
    foreign = rng.random(len(rep)) < f["share_foreign"].to_numpy()[rep]
    egate = (~foreign) & (rng.random(len(rep)) < A["egate_use_citizens"])
    return pd.DataFrame({"t": t, "foreign": foreign, "egate": egate, "flight": rep})


def queue_waits(arr_t, servers_per_min, mean_service_s):
    """FIFO single serpentine queue, minute steps. Returns wait (min) per passenger, in input order."""
    T = len(servers_per_min)
    order = np.argsort(arr_t, kind="stable")
    a_sorted = arr_t[order]
    arrivals = np.bincount(np.clip(a_sorted.astype(int), 0, T - 1), minlength=T)
    cap = rng.poisson(servers_per_min * 60.0 / mean_service_s)
    served = np.zeros(T, int); q = 0
    for i in range(T):
        q += arrivals[i]
        s = min(q, cap[i]); served[i] = s; q -= s
    cum_served = np.cumsum(served)
    idx = np.arange(1, len(a_sorted) + 1)
    done_min = np.searchsorted(cum_served, idx)          # minute in which passenger k is served
    w = np.maximum(done_min + rng.uniform(0, 1, len(idx)) - a_sorted, 0)
    out = np.empty_like(w); out[order] = w
    return out


def simulate(policy="clock"):
    """policy='clock'   : booths staffed by the roster (status quo)
       policy='eta'     : the SAME daily booth-hours re-allocated across hours in proportion to the
                          passengers expected from the flight ETAs (what-if; common random numbers)"""
    base = load_base_schedule()
    f = build_flights(base)
    t0 = pd.Timestamp(A["period"][0])
    hours = pd.date_range(t0, pd.Timestamp(A["period"][1]) + pd.Timedelta(hours=23), freq="h")
    H = len(hours)
    roster = np.array([A["roster"][h.hour] for h in hours])
    absent = rng.binomial(roster, A["absent_p"])
    desks = roster - absent
    egates = rng.binomial(A["egates"], A["egate_up_p"], H)
    p = passengers(f, t0)
    p = p[p["t"] < H * 60].reset_index(drop=True)
    if policy == "eta":
        demand = np.bincount((p["t"] // 60).astype(int), minlength=H)[:H].astype(float)
        new = desks.astype(float).copy()
        for d0 in range(0, H, 24):
            sl = slice(d0, d0 + 24)
            budget = desks[sl].sum()
            w = demand[sl] + 1e-9
            alloc = np.clip(budget * w / w.sum(), 4, 32)
            alloc = alloc * budget / alloc.sum()            # keep the daily booth-hours equal
            new[sl] = np.clip(np.round(alloc), 4, 32)
        desks = new.astype(int)
    T = H * 60
    desk_min = np.repeat(desks, 60).astype(float); gate_min = np.repeat(egates, 60).astype(float)
    m = A["service_mean_s"]
    dk = ~p["egate"].to_numpy()
    mean_desk = (m["foreign"] * p["foreign"][dk].mean() + m["citizen"] * (1 - p["foreign"][dk].mean()))
    w = np.zeros(len(p))
    w[dk] = queue_waits(p["t"].to_numpy()[dk], desk_min, mean_desk)
    w[~dk] = queue_waits(p["t"].to_numpy()[~dk], gate_min, m["egate"])
    p["wait"] = w
    # waits are attributed to the hour in which the passenger's flight landed (on-block hour),
    # the way an airport links queue data to the flight schedule
    on_min = ((f["onblock"] - t0).dt.total_seconds() // 60).to_numpy()
    p["hour_idx"] = (on_min[p["flight"].to_numpy()] // 60).astype(int)
    p = p[(p["hour_idx"] >= 0) & (p["hour_idx"] < H)]
    return f, p, hours, desks, egates, roster


def hourly_table(f, p, hours, desks, egates, roster):
    t0 = hours[0]; H = len(hours)
    sched_h = ((f["sched"] - t0).dt.total_seconds() // 3600).astype(int)
    on_h = ((f["onblock"] - t0).dt.total_seconds() // 3600).astype(int)
    ok = (on_h >= 0) & (on_h < H)
    flights_arr = np.bincount(on_h[ok], minlength=H)[:H]
    flights_sch = np.bincount(sched_h[(sched_h >= 0) & (sched_h < H)], minlength=H)[:H]
    offslot = np.bincount(on_h[ok & (f["delay_min"].abs() >= 15)], minlength=H)[:H]
    g = p.groupby("hour_idx")
    df = pd.DataFrame({"hour_start": hours})
    df["flights_scheduled"] = flights_sch
    df["flights_arrived"] = flights_arr
    df["offslot_flights"] = offslot
    agg = pd.DataFrame({
        "pax_to_passport": g.size(),
        "share_foreign_pct": g["foreign"].mean() * 100,
        "avg_wait_min": g["wait"].mean(),
        "p90_wait_min": g["wait"].quantile(0.9),
    })
    df = df.join(agg, how="left")
    df["pax_to_passport"] = df["pax_to_passport"].fillna(0).astype(int)
    df["desks_rostered"] = roster
    df["desks_open"] = desks
    df["egates_open"] = egates
    return df


def make_raw(df):
    """Turn the clean simulated log into what a real sensor/BI export looks like."""
    r = df.copy()
    r["hour_start"] = r["hour_start"].dt.strftime("%Y-%m-%d %H:%M")
    # 1) timestamp formats differ after a system update in April
    m = pd.to_datetime(r["hour_start"]) >= "2026-04-01"
    r.loc[m, "hour_start"] = pd.to_datetime(r.loc[m, "hour_start"]).dt.strftime("%d.%m.%Y %H:%M")
    # 2) weekday label written by hand in two languages
    wd = pd.to_datetime(df["hour_start"]).dt.weekday
    en = np.array(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]); ru = np.array(["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"])
    r.insert(1, "weekday", np.where(rng.random(len(r)) < 0.3, ru[wd], en[wd]))
    # 3) a sensor firmware bug: 6-15 Mar waits logged in SECONDS
    sec = (pd.to_datetime(df["hour_start"]) >= "2026-03-06") & (pd.to_datetime(df["hour_start"]) < "2026-03-16")
    for c in ["avg_wait_min", "p90_wait_min"]:
        r.loc[sec, c] = r.loc[sec, c] * 60
    r["wait_unit"] = np.where(sec, "s", "min")
    # 4) sensor outages -> missing (-1 code) and a 999 sentinel
    out = rng.random(len(r)) < 0.02
    r.loc[out, ["avg_wait_min", "p90_wait_min"]] = -1
    s999 = rng.random(len(r)) < 0.003
    r.loc[s999, "avg_wait_min"] = 999
    miss_desk = rng.random(len(r)) < 0.01
    r["desks_open"] = r["desks_open"].astype(object); r.loc[miss_desk, "desks_open"] = ""
    # 5) a few negative passenger counts from a counter reset
    neg = rng.random(len(r)) < 0.002
    r.loc[neg, "pax_to_passport"] = -r.loc[neg, "pax_to_passport"]
    # 6) duplicated rows from a double export
    dup = r.sample(frac=0.015, random_state=SEED)
    r = pd.concat([r, dup]).sort_index(kind="stable").reset_index(drop=True)
    for c in ["avg_wait_min", "p90_wait_min", "share_foreign_pct"]:
        r[c] = pd.to_numeric(r[c]).round(2)
    return r


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    f, p, hours, desks, egates, roster = simulate("clock")
    clean_truth = hourly_table(f, p, hours, desks, egates, roster)
    raw = make_raw(clean_truth)
    raw.to_csv(HERE / "data_raw.csv", index=False)
    print("flights", len(f), "passengers", len(p), "raw rows", len(raw))
    print(clean_truth.describe().T[["mean", "50%", "max"]].round(1))
