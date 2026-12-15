# Architecture and evidence

Virtual environmental nodes share one Windows gateway connection. The gateway samples locally and schedules routine uplinks independently. A threshold crossing writes an event to a bounded SQLite queue. Paho publishes QoS 1 events ahead of QoS 0 telemetry to a loopback TCP stream proxy. The proxy forwards to aMQTT. An independent cloud receiver validates and deduplicates the message, commits a receipt and returns an application ACK. The edge removes confirmed entries. A broker PUBACK and a cloud application ACK measure different steps.

The 800 historical simulations use a discrete-time channel. The 92 measured trials exchange real MQTT messages using virtual nodes. The public lab executes a separate illustrative browser model. Docker and NetEm execution remains unverified. See README.md for reproduction, evaluation.csv for measured results and public/ for the static site.

## Shared-link research path

app.shared reuses core.decide for sensing and routine eligibility. A value-ranked per-user queue feeds the constrained allocator. It turns fractional grants into slot selections with accumulated credits. Confirmations update the newest known timestamp and PM reading. app.shared_audit independently replays attempts and checks eligibility floors, event matches and aggregate outcomes. The separate receiver reconstruction reads the archived MQTT SQLite file in read-only mode. The public web build exports summary data only. New multi-user schedulers have been exercised in the slotted simulation only.
