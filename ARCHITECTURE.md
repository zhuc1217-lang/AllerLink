# Architecture and evidence

Virtual environmental nodes share one Windows gateway connection. The gateway samples locally and schedules routine uplinks independently. A threshold crossing writes an event to a bounded SQLite queue. Paho publishes QoS 1 events ahead of QoS 0 telemetry to a loopback TCP stream proxy. The proxy forwards to aMQTT. An independent cloud receiver validates and deduplicates the message, commits a receipt and returns an application ACK. The edge removes confirmed entries. A broker PUBACK and a cloud application ACK measure different steps.

The 800 historical simulations use a discrete-time channel. The 92 measured trials exchange real MQTT messages using virtual nodes. The public lab executes a separate illustrative browser model. Docker and NetEm execution remains unverified. See README.md for reproduction, evaluation.csv for measured results and public/ for the static site.
