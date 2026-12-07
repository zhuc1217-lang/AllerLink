# AllerLink — evaluation supplement

This is a computer-executed, deterministic **application-layer simulation**, not real MQTT measurements. The original Docker/Mosquitto/NetEm implementation is included as an unverified integration prototype. No model is claimed trained or validated. The guarded policy is added to the shared policy function and experiment UI; only its policy tests and simulation were run here.

## Reproduce
From the AllerLink folder, run `python -m app.simulate` (Python standard library only). `simulation_results/runs.csv` holds all 800 runs and `summary.json` holds grouped means. `python -m pytest -q` checks the core policy. The independent data viewer `simulation_viewer.html` can be opened directly in a browser; it reads embedded copies of the generated summary, not live sensor data.

## Model assumptions
20 seeds (11–30), 5 strategies, 4 profiles, 2 starting battery regimes, 12 devices per run, 90 one-second ticks plus 5 ticks of observation tail. Synthetic PM2.5 tracks have staggered short and sustained episodes; thresholds 35/50/70 µg/m³ are engineering preferences, not medical standards. The link has a per-tick payload capacity (bytes), assumed one-way delay and independent message-attempt failure; these are not IP packet measurements. Ordinary samples are 240 modelled payload bytes and alerts 180; alerts are attempted first, retried after 3 seconds, expire after 30 seconds. Cloud baseline only detects threshold crossing from delivered samples; local detection is modelled at 5 ms after sampling. The simulation has ideal knowledge of the current channel state; real control would use observed ACK timings. Battery is a fixed scenario input, not measured consumption. The original Docker trial uses different traces and timing; do not compare raw values across testbeds.

## Integration pending
Follow README.md for Docker setup. Test actual MQTT delivery, application ACK, cloud outage, isolated NetEm effects, queue persistence and recovery; record application payload separately from network bytes. Train the ML predictor only after collecting independent real trial logs. Hardware, notifications to a real wearable, public deployment and clinical evaluation are not completed. Review all code and run on your own machine before describing it as your work; disclose AI assistance when applicable.
