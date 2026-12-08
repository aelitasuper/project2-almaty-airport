# Almaty International Airport: passport-control queues on international arrivals

**Project 2, Task 2 (Data Analytics).** One-page answer: [`memo.pdf`](memo.pdf). Data sources and limits: [`data_note.pdf`](data_note.pdf).

| Step | This project |
|---|---|
| **Problem** | Arriving international passengers wait a long time at passport control in Almaty: the akim raised multi-hour queues (2023), passengers reported 1+ hour with only two booths open (March 2024), queues formed in the new Terminal 2 as well (Oct 2024). International traffic keeps growing (+11% in Jan–Sep 2026, 9.47 mln pax), toward the 14 mln capacity of T2. |
| **What we want to find** | Whether average passport-control waiting in T2 is longer in hours with 4+ international arrivals than in hours with 1–2 arrivals (Jan–Jun 2026, minutes per passenger), whether flights landing off their slot raise the share of hours above 30 minutes, and how much of the gap a booth plan based on flight ETA (same staff hours) could remove. |
| **Bottleneck** | Passport-control booths in the T2 arrival hall in hours when several international flights land together. |
| **H1** | Waiting is longer in hours with 4+ international arrivals because booths are staffed by a fixed clock roster, not by the flight schedule. |
| **H0** | Average waiting time is the same in hours with 1–2 arrivals and in hours with 4+ arrivals. |
| **Data** | 4,344 hourly rows (1 Jan – 30 Jun 2026), 21 columns, simulated on a real base: the official arrivals board of alaport.com (real schedule and real delays), 32 booths / 4 e-gates, published traffic. |
| **Result** | **H0 rejected.** 4+ arrival hours: 19.7 min average wait vs 8.5 min in 1–2 hours (+11.2 min, ×2.3; Welch t = 19.1, p < 0.001). Booths open differ by only +0.35 (+3%) while passengers grow +198%. |
| **Advice** | Plan booth staffing daily from the flight schedule and live ETA (already on the airport board), pre-open booths before a bank lands. Simulated: the same booth-hours cut the average wait per passenger from 14.6 to 5.8 min. |

## The process and why this step is the bottleneck
```
aircraft on-block → walk to hall (8–20 min) → [PASSPORT CONTROL: 32 booths (10–12 staffed: our assumption) + 4 e-gates for citizens]  <- queue piles up here → baggage claim → customs → exit
```
Every arriving international passenger must pass passport control; it is the only step with a single queue for all flights at once. Baggage belts and customs serve flights in parallel. When 4+ flights land in one hour, 700+ passengers reach the hall within ~40 minutes, while a clock roster keeps the same booths open (in our data 10–12; the real roster is not public).

## Is it still a problem after the new terminal (June 2024)?
Honest answer: **less visible, not gone.** The new T2 has 32 arrival booths instead of 24, and some 2024–2026 passenger reviews say passport control was quick. But queues were reported in T2 in October 2024, travel guides still warn about passport-control queues at peak hours (2026), and international traffic is growing +11% a year toward the 14 mln capacity. The cause the airport itself named (several flights landing within 10–15 minutes) does not depend on the size of the building, so it is worth testing. There is no public data on current waiting times; this is a limit of the case (see Bias check).

## Possible reasons (not overlapping, together covering the cause) and which ones are tested
1. **Staffing does not follow demand**: booths opened by clock roster, not by flight bank → **tested** (pair 1 + supporting check).
2. **Arrivals off their slot pile up** (delays/early arrivals move flights into the same hour; the airport's own explanation) → **tested** (pair 2).
3. **Slow processing per passenger**: manual check up to ~3 min, e-gates only for citizens → not tested here (needs per-passenger timestamps); next project step.
4. **Disruptions**: system failures (Oct 2024), flooding of the hall (Orda.kz) → excluded from the hourly data; separate incident analysis.

## Hypotheses tested (written before testing, α = 0.05)
| Pair | H0 | Test | Result |
|---|---|---|---|
| 1 | Average wait is the same in hours with 1–2 and with 4+ international arrivals | Welch t-test (+ Mann-Whitney) | 8.5 vs 19.7 min, p = 3.5e-71 → **H0 rejected** |
| 2 | Share of hours with average wait > 30 min is the same in hours with a flight 15+ min off slot and in hours where all flights are on slot | Chi-square | 10.0% vs 7.0%, χ² = 9.70, p = 0.0018 → **H0 rejected** |
| check | Booths open are the same in 1–2 and 4+ hours | Welch t-test | 10.26 vs 10.61 (p < 0.001, but only +3% while passengers +198%) → staffing barely reacts |

## Files
```
project2-almaty-airport/
├── README.md                    # this page
├── memo.pdf                     # 1 page: problem, bottleneck, H1, H0, result, advice
├── data_note.pdf                # 1 page: sources, what is in the data, what is missing, bias check, misuse
├── data_raw.csv                 # hourly log as exported (duplicates, 2 date formats, seconds vs minutes, -1/999 codes...)
├── data_clean.csv               # final clean data (4,344 rows × 21 columns)
├── data_dictionary.csv          # every column: meaning, type, unit, allowed range, missing-value code
├── analysis.ipynb               # cleaning steps + hypothesis tests + what-if (executed, outputs saved)
├── simulate_data.py             # how data_raw.csv was generated (seed 42, all assumptions in one dict)
└── raw_source/alaport_arrivals_board_2026-12-08.csv   # real board data from alaport.com (international arrivals)
```

## Reproduce
```
pip install numpy pandas scipy matplotlib
python simulate_data.py          # -> data_raw.csv (same file every time, seed 42)
jupyter notebook analysis.ipynb  # Run All -> data_clean.csv, tests, figures
```

## Bias check
The queue log is **simulated**: the airport does not publish booth or wait timestamps. The flight schedule shape and delays are real but come from **one winter day** (8–9 Dec 2026) scaled by month; the summer peak (July–August, the worst months in the news) is **not covered**, so real waits in summer are likely higher, and the gap between quiet and busy hours could be larger. Transfer passengers, crews, VIP/CIP lanes and domestic flights are not in the data. The roster (10 booths at night, 12 by day) is an assumption based on complaints that few booths were open; if the border service already adjusts booths to flights, the effect here is overstated. Per-passenger service times are assumptions (manual up to ~3 min per TAV). The real one-day board sample had only 42% of international flights within ±15 min of schedule (median +11 min); the model uses a milder 72% on time, so bunching, and the effect, are if anything understated. All of this pushes the size of the result, not the method: the airport can re-run the same notebook on its own booth/e-gate timestamps.

No personal data: the dataset has no names, passport numbers or individual passengers; flights are aggregated per hour.

## Sources (accessed 8 December 2026)

### A. Evidence that the problem exists (3+ public sources)
| # | Source | Date | What it says |
|---|---|---|---|
| 1 | Kazinform via Forbes Kazakhstan: "В аэропорту Алматы введут систему e-gate…" https://www.inform.kz/ru/v-aeroportu-almaty-vvedut-sistemu-e-gate-dlya-bystrogo-prohozhdeniya-na-reys_a3516662 , https://forbes.kz/news/2019/04/13/newsid_197087 | 13.04.2019 | Airport press service: a 10–15 min deviation from the schedule puts passengers of several flights in the passport queue at once. **Names the cause we test.** |
| 2 | NUR.KZ: "Многочасовые очереди в аэропорту Алматы объяснили акиму" https://www.nur.kz/society/2032733-mnogochasovye-ocheredi-v-aeroportu-almaty-obyasnili-akimu/ | 2023 | Akim Yerbolat Dosayev raised multi-hour queues and long baggage waits with TAV. |
| 3 | Tengrinews: "Колоссальный коллапс: аэропорт Алматы снова раскритиковали" https://tengrinews.kz/my-country/kolossalnyiy-kollaps-aeroport-almatyi-snova-raskritikovali-529688/ | 19.03.2024 | Video: more than an hour at passport control, passengers say only two booths were open. **Staffing, not hall size.** |
| 4 | NUR.KZ: "Сбой в системе на паспортном контроле произошел в аэропорту Алматы" https://www.nur.kz/society/2176638-sboy-v-sisteme-na-pasportnom-kontrole-proizoshel-v-aeroportu-almaty/ ; BES.media same event | Oct 2024 | Large queues at passport control in the **new** terminal (system failure); akim listed shortcomings of the new terminal. |
| 5 | BES.media: "Хаос в аэропорту Алматы: аким Досаев обсудил жалобы пассажиров…" https://bes.media/news/haos-v-aeroportu-almaty-akim-dosaev-obsudil-zhaloby-passazhirov-s-tureckim-vladelcem-2179/ | 2023 | Passengers stand for hours at passport control. |
| 6 | Kupi.com airport guide https://www.kupi.com/en-ae/explore/kazakhstan/almaty/almaty-airport | 2026 | Even in the new terminal queues at passport control may occur at peak hours. |
| 7 | Yandex Maps reviews of ALA (counter-evidence) https://yandex.ee/navi/org/mezhdunarodny_aeroport_almaty/1038712422/reviews/?page=4 | 2024–2026 | Several passengers say passport control in T2 was quick; others say arrival queues are "like everywhere". Shows the problem is smaller after T2, which is why it needs testing. |

### B. Real numbers used to build the dataset
| Number | Source |
|---|---|
| International arrivals schedule (53 physical flights on 09.12.2026, codeshares merged), scheduled vs actual landing times on 08.12.2026 | Official board https://alaport.com/en/arrival-flights (data endpoint `publicgateway.trevaworld.com/api/flightmanager/flights`), downloaded 08.12.2026 → `raw_source/alaport_arrivals_board_2026-12-08.csv` |
| 32 passport booths in the arrival hall, 20 on departure, 4 automated gates for citizens; capacity 14 mln pax/year | The Astana Times, 25.06.2024 https://astanatimes.com/2024/06/new-almaty-international-airport-showcases-its-facilities/ ; Tengrinews 16.04.2024 https://tengrinews.kz/article/probki-oceredi-i-duxota-cto-zdet-almatinskii-aeroport-2409/ |
| Manual passport check up to ~3 min, biometric Q-Gate 15–50 s | Post by a TAV executive after visiting ALA with CEO Goker Kose, 2026 https://lu.linkedin.com/in/abidinkarabulut (weak source, used only as order of magnitude) |
| 11.9 mln passengers in 2025 | International Airport Review https://www.internationalairportreview.com/tav-airports-completes-29-million-modernisation-of-almaty-airport-domestic-terminal-in-13-months/2136994.article |
| 9.47 mln passengers Jan–Sep 2026, international traffic +11% | Yeni Şafak / Anadolu Agency, 02.11.2026 https://en.yenisafak.com/turkiye/tav-airports-expands-almaty-investment-to-6425-million-3725100 |
| 5.7 mln passengers H1 2025 (+8%) | Kursiv, 14.07.2025 https://kz.kursiv.media/2025-07-14/zhnb-tav-group-otchitalas-o-zamedlenii-rosta-passazhiropotoka-v-aeroportu-almaty/ |
| Old terminal: booths 14 → 24, peak-hour passport wait ~25 min on average, airlines prefer morning/evening banks | Informburo, 01.08.2017 https://informburo.kz/novosti/v-aeroportu-almaty-pokazali-kak-boryutsya-s-ocheredyami-v-terminalah.html |
