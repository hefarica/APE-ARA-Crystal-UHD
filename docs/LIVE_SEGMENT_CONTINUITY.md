# Live edge and no replay

APE accepts optional live_segments on its existing authorized runtime telemetry endpoint.
Opaque source and timeline references, fresh edge measurements and completed presentation
checkpoints are required. HLS includes media and discontinuity sequences. Timestamped
transports use unwrapped timestamps in the same stable timeline.

A retry does not advance or reset the checkpoint. Already-consumed candidates are
rejected as advice to reselect forward. Overlap requires presentation-level suppression
without dropping compressed decoder dependencies. Gaps and timeline changes require
fresh evidence. Stale samples, stalled edge and excessive latency defer optional effects.
The API authorizes no forced seek, arbitrary source switch or deletion of playable data.
After session expiry or restart, an adapter must rebind its durable local checkpoint.

This is a decision protocol, not an implemented OTT actuator. ARA reports unavailable
segment evidence. No replay-free certification follows from HTTP success or frame cadence.
An adapter must enforce the advice and return actual presentation receipts. Do not send
provider URLs, credentials, media or protected samples. Native DVR settings may help
avoid starting behind live but cannot establish provider-level segment freshness.
