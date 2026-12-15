# AllerLink

[Public research demonstration](https://zhuc1217-lang.github.io/AllerLink/) · [Source repository](https://github.com/zhuc1217-lang/AllerLink)
## Human-centred adaptive communication for personal environmental protection

## Shared-link research extension

**How should a gateway divide a scarce link when a fresh reading competes with an older, time-critical alert?** The new comparison uses the existing Guarded Adaptive sensing and routine upload decision in a slotted computer simulation. The archived 800 discrete-time runs and the 92 Windows MQTT trials remain separate. The public lab also provides a small interactive illustration. No hardware radio measurements, Docker runs or NetEm trials are claimed.

### Reproduce the extension

Use the Windows lock file for the archived scikit-learn model or retrain it locally from the supplied CSVs using the same versions. From the project root in a Python 3.12 environment:

    python -m pip install -r requirements-windows-lock.txt
    python -m pytest -q
    python -m app.audit
    python -m app.shared
    python -m app.shared_audit
    python -m app.publish_results

Install reportlab to rebuild the eight-page research report with python -m app.report. The simulation writes shared_results/. The audit independently reconstructs metrics and paired intervals, and calculates cloud age from the archived MQTT receiver. The existing five-policy Windows campaign is reproduced separately below. Run fresh MQTT campaigns in a separate checkout to keep the release snapshot distinct.

### Information value, computing and transmission

All 12 virtual users sense every second for 180 s. Four users share each tuple (PM2.5 threshold, alert deadline, priority weight, simulated battery percentage): (35,3,3,80), (50,5,1.5,65), (65,8,1,15). Thresholds and weights are research settings. The original Guarded controller adjusts routine eligibility from battery, observed RTT, connectivity and queue pressure. In this extension, backlog is measured at tick start and urgency uses the original 5 s controller horizon. Personal deadlines affect value and evaluation. Threshold crossings create independent alert records. At most one unsent routine update per user survives coalescing. An offline gateway keeps sensing and buffers alerts. Alerts expire after 30 s, have a 3 s retry interval and remain measurable after their deadline. Routine messages expire at 12 s and have one attempt.

For a message of age a, lifetime scale L (personal deadline for alerts, 12 s for telemetry) and alert flag I, use

    V = w exp(-a/L) (1 + 4I + N + G + 2U)
    N = min(1, |PM - last_confirmed_PM| / threshold)
    G = clip((source_time - newest_confirmed_source_time) / 12, 0, 1)
    U = 1 / max(1, L - a) when a <= L, otherwise 0

The initial reference is 20 at time zero. These illustrative weights encode a preference and carry no clinical interpretation. The heuristic score is causal. When a fresher routine reading arrives, an older alert can lose value even though its delivery still matters.

For each eligible set, weighted proportional fairness maximises sum_i w_i log(x_i), subject to sum_i x_i = 1 and x_i >= 0.05. The KKT solution is max(0.05, w_i/lambda). The unconstrained case normalises weights directly. For binding floors SciPy brentq solves the scalar budget equation. The simulation adds each fractional grant to a credit balance, awards the current slot to the largest balance and subtracts one. A queue with no ready traffic resets credit. Ties favour older source times, then lower node IDs. This minimum applies to fractional service for eligible users. Discrete throughput, physical delivery and deadline success can fall below that fraction.

| Policy | Queue rule |
|---|---|
| Guarded | Existing Guarded sensing and upload cadence, global alert-first FIFO under the common slot model |
| Equal | Unit weights, local alerts before telemetry |
| Importance | Global alert priority, then highest personal weight |
| Weighted PF | Personal utility weights, local alerts before telemetry |
| VoI | Highest value message per user and its value as PF weight |
| VoI + ML | VoI with an additional gate on routine offers while alerts are pending |
| Alert-first VoI | Restrict candidates to ready alerts whenever possible, then apply VoI and constrained PF |

The frozen Windows logistic pipeline was algebraically reduced to three coefficients and an intercept. It estimates the chance of a 5 s ACK using previous RTT, connected status and pending count. This is a transfer experiment with different clocks and deadlines. No connected routine offer was suppressed at the 0.6 threshold, so VoI + ML reproduced VoI. The original held-out MQTT comparison also showed no timely-confirmation gain. This study does not establish an ML advantage.

### Network model and interpretation

Each attempt uses a 256-byte application slot. Open provides five slots/s with 2% attempt failure and nominal 0.10 s RTT. Limited provides one with 12% failure and 0.75 s RTT. Variable cycles through 38 s at one slot/s, 8 s offline and 34 s at four slots/s, with 8% failure and 0.45 s RTT. A seeded uniform factor in [0.85,1.15] scales each tick's RTT. Slot offsets are 10 ms apart. Outcomes are pre-generated by time and slot. A successful attempt confirms within that tick, feedback enters scheduling at the next tick. The model combines delivery and return success. It does not model independent ACK loss. Each input hash covers the trace and link schedule. User settings are common to every run and stored in config.json.

At tick boundaries, AoI is current time minus the newest received generation time. A virtual fresh state at zero bounds startup bias. Jain uses squared total successful update count divided by 12 times the sum of squared user counts. Both use the sensing window only. The final eight seconds allow observation of late events and contribute to attempted bytes. P95 uses nearest rank over confirmed alert delays from independently enumerated event starts. Timely rates include every true event. The minimum is computed across individual timely fractions before averaging runs. No event was missed locally in these traces. Shared seed outcomes are paired, so the thousands of repeated events are not independent replications.

The first 20 seeds (201–220) motivated alert-first eligibility. On 20 further seeds (221–240), under limited capacity, its mean paired difference from Guarded was +5.56 percentage points timely (95% bootstrap interval +3.92 to +7.08), +11.97 points in worst-user service, -0.64 s mean age and **+1.98 s** conditional P95. Payload fell by only 218 bytes per trial. Open-link timely differences spanned zero. The larger conditional P95 can reflect the admitted set of confirmations and their timing. These findings apply to this workload and timing model. Personal priorities, thresholds, deadlines and battery are coupled by design. Their individual causal effects remain unresolved.

### Evidence map

- shared_results/raw.jsonl.gz contains all 120 trace/schedule blocks and 840 corresponding attempt and event logs. Array fields are documented in config.json. A null event delay indicates no confirmation within observation.
- runs.csv, users.csv and summary.csv in shared_results contain 840 trial rows, 10,080 user rows and 21 group means. paired.csv reports 5,000 bootstrap resamples of the **last 20** paired seeds. Percentages in the CSV are fractions. Intervals describe workload uncertainty without correction for multiple comparisons.
- shared_results/mqtt_aoi.csv integrates archived receiver age over the 4.5 s window from scheduled sample times and independent receipt timestamps. A fresh initial condition gives an entirely offline node 2.25 s mean age. This is a retrospective reconstruction. Avoid directly pooling it with tick-sampled simulation age.
- The applicant specified the objectives, comparisons and evaluation criteria. AI assistance included implementation, running the experiments, analysing the output and drafting the materials.

## Original MQTT testbed and simulation

### Project motivation and research question
A gateway can warn a person about a local threshold crossing even when a remote service is unreachable. Routine sensor traffic competes with short-lived alerts for the same connection. How much routine traffic can a gateway avoid while preserving timely local detection and cloud delivery?

### System architecture
Seeded virtual nodes or chronological CSV replay → local detector and policy → SQLite event outbox → MQTT broker → independent cloud receiver and receipt database → application ACK. A loopback FastAPI console reads gateway state. Node identities share one gateway connection. The default synthetic environment generates PM2.5, PM10, temperature and relative humidity. Detection uses PM2.5, a personalised threshold and a 2 µg/m³ release band. The dashboard exposes a four-observation trend. Thresholds are research settings.

### Installation and quick start
Use Python 3.12 and a virtual environment in the repository. From Windows PowerShell:

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt amqtt==0.12.2
    .\.venv\Scripts\python -m pytest -q
    .\.venv\Scripts\python -m app.native_trials

The last command starts the loopback broker, TCP proxy, cloud receiver and HTTP server as separate processes, runs a three-device smoke trial, checks its six remote events, and shuts down those processes. To keep the console open, install Mosquitto and run the following command. The broker and API bind only to loopback. Use a fresh results directory for each campaign to avoid pooling repeated configurations.

    .\start-windows.ps1 -Python .\.venv\Scripts\python.exe -Broker mosquitto
    # Open http://127.0.0.1:8000

Docker alternative for a Linux kernel with NetEm support:

    docker compose up --build
    docker compose exec edge python -m pytest -q

Native and Docker results describe different impairments. The native proxy delays and rate-limits each forwarded TCP stream chunk in both directions; the offline profile closes sessions. The Docker gateway shapes outgoing packets on its broker-facing interface. Docker execution remains to be verified on a suitable host.

### Experimental reproduction
    python -m app.simulate
    python -m app.native_trials --formal
    python -m app.evaluate
    python -m app.aggregate

The deterministic simulation writes 800 runs in simulation_results. The MQTT campaign uses seeds 11–15, three virtual devices, normal/severe/offline profiles, and five policies. Native trials use 45 synthetic ticks at 100 ms each, two induced episodes per node, a five-second observation tail, a five-second wall-clock deadline, three-second retry spacing and 30-second TTL. A fresh trial resets controller state. The broker and gateway MQTT client remain alive across the campaign. Supplemental trials vary network transitions, node count or battery. Application timing depends on OS scheduling and TCP connection history.

Set the API run parameter replay to a local file stem to read replay/<stem>.csv. Supply device,timestamp,source,pm,pm10,temperature,humidity. Each node needs at least duration rows with strictly increasing ISO timestamps. One row advances per tick. Record the original sampling interval, citation and replay speed with any external dataset. The delivered campaign uses synthetic measurements throughout.

### Methodology
Fixed Cloud detects threshold crossings at the cloud; Fixed Edge samples and uploads every tick. Event-triggered changes intervals with event state. Adaptive can reduce sensing as well as uploads. Guarded Adaptive preserves one-tick sensing and adjusts routine uploads using observed ACK duration, connectivity, queue pressure and battery. A newly detected event gets priority and QoS 1. ML-assisted Guarded adds a probability estimate to the resource rule. The inference features are prior ACK duration, connectivity and pending queue size at decision time.

For comparison define J = αD + βC + γE + δM. D is successful alert delay, C is attempted uplink payload bytes, E is illustrative energy in mJ, and M counts missed or late events. The evaluator also exports an illustrative equal-weight score using mean capped cloud delay divided by 5 seconds (a miss costs the full 5 seconds), payload divided by 100,000 bytes, estimated energy divided by 100 mJ and the fraction late or missed. Components are reported separately so weights and reference scales can be reconsidered. Averaging per-run scores estimates the empirical expected loss. The implemented scheduling rules are heuristics. Energy uses 0.05 mJ per sample plus 0.001 mJ per submitted byte. Wire-level retransmissions, sleep states and radio hardware power are unmeasured.

### Results and evidence
Open evaluation.csv for independently joined cloud receipts and gateway truth. For each run, results/<id>.csv contains pre-decision features, payload bytes, attempts and ACK status. Its JSON contains config, onset intervals, local detections and end-to-end ACK timing. Cloud SQLite retains the first receipt and duplicate count. P95 excludes misses; deadline success includes all events. Local metrics are inapplicable to Fixed Cloud. Run the individual-seed comparison before interpreting aggregate rankings. Open simulation_viewer.html for the original simulation only.

### Limitations and future work
Physical sensors, person-facing wearable notifications, link-layer traffic and hardware energy require device measurements. Multiple logical nodes exercise gateway contention on one TCP stream. The lossless loopback path plus proxy gives controlled congestion and cuts; field wireless fading remains untested. SQLite event retention supports within-trial reconnect. Full gateway-process resumption would also require restoring the run clock, node state and pending-message index. The static demo contains research findings only. Keep NET_ADMIN and anonymous MQTT within the isolated local environment.

### Research ownership
AI assistance covered code changes, execution, data processing and drafting. Applicant review should establish which design decisions and experiments the applicant can independently explain or reproduce. Preserve source logs with any submitted figures.

### Independent receipt statistics and figures
Run `python -m app.evaluate`, `python -m app.figures` and `python -m app.publish_results` after the campaign. The last command builds the six static views from the retained archives. Host only `public/` on a static server. The dynamic lab and broker are local-only.

### Replay the Intelligent Network archive

Open [Intelligent Network](https://zhuc1217-lang.github.io/AllerLink/network.html) or open `public/network.html` with its adjacent assets offline. Select a profile, policy and run, then play or scrub. Severe, Guarded Adaptive, seed 16 shows a 20-node test with retries. The page loads one run at a time and never connects to an MQTT broker.

* **Historical MQTT Experiment** joins the 92 gateway logs to independent SQLite receipts by run and message ID. Times are seconds from the run start. Queues are sampled before enqueue. A missing ACK remains missing even when the cloud logged a receipt. Motion between timestamps is illustrative. The five-policy comparison uses the 75 matched trials only.
* **Interactive Simulation** changes the deadline applied to recorded event-to-ACK delays. It leaves the original measurements and network conditions unchanged.
* **Shared-link Simulation** compares two policies on 120 matching link and seed pairs from the 840 runs. Eligible fractional shares, realised transmission attempts and delivered-count fairness measure different outcomes. The 800 early simulations report first remote arrival.

Use `python -m pytest -q tests/test_network_archive.py` to verify the exports against the original CSV, SQLite and compressed simulation records. The network page source is in `app/network.html`, `app/network.css` and `app/network.js`. Run `python -m app.publish_results` from the complete project root to refresh the public copies and `public/network-data/`.

The native matrix uses the same episode timing for every seed. Seeds alter concentration noise, and all episodes are well above threshold. Seed isolation protects against record-level leakage but offers limited evidence of environmental diversity. Reconnect scheduling and OS load can influence inter-run outcomes. Recovery latency is available only in trials recording an actual offline-to-online profile timestamp and a subsequent cloud receipt. It measures time from restoration to first received application message.

The historical CSV excerpt is attributed in HISTORY_SOURCE.md. PM2.5, PM10, temperature and dew point come from archived hourly records. Relative humidity is derived. The historical excerpt is distinct from the comparison campaign.

The supplied ML artifact is locally generated. Reproduce it from the logs before independent review. The model predicts timely acknowledgement conditional on an alert candidate, including alerts generated during disconnection.


### Browser verification and report
Install playwright, run python -m playwright install chromium, then python tools/verify_browser.py. The script starts isolated loopback services, tests mobile navigation, starts and stops a trial through the browser, downloads a CSV and runs the archived Beijing data. Set CHROMIUM_EXECUTABLE to use a local Chromium executable. The diagnostic working directory uses a temporary location.

With reportlab installed, python -m app.report generates the six-page A4 PDF one directory above the checkout. Generate evaluation.csv and capture the browser evidence first.
