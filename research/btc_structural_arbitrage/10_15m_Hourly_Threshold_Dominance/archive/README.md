# Exact original archives

These are pre-audit artifacts. Raw source market data are referenced by archive indexes, not duplicated here. To reassemble split files, run `cat NAME.zip.part* > NAME.zip` from this directory. Check SHA-256 before extraction.

- strategy10_research_bundle.zip: 9 parts; SHA-256 `e32a1db0442d0614ce9fd3ea6e64535deef50ccd5f6dee676f3e50aeac2bee6b`
- strategy10_dec_incremental_replay.zip: 3 parts; SHA-256 `38690ee2ab5e9d63ae6784c033c8aade7bed133a29825778d010d77edfeca76e`
- strategy10_supplemental_history.zip: 2 parts; SHA-256 `ea42d2469df6644cb225349fac7ebcc8bc7b7f562945bf59b1bb70cfd3f20cdc`
- strategy10_december_L2_final.zip: unsplit; SHA-256 `9f6f76dfccb856e243ab85c55d10a18b1eed0920bf1131bc5d6579922f291e4a`

Historical archive includes September–November screen records, metadata, source and required archive indexes. December final archive includes fill, unwind, signal, coverage, settlement, daily and latency CSVs, replay source and batch audit logs. Incremental archive and supplemental history preserve intermediate versions, scripts, logs, failed batch artifacts, master manifest and original structural strategy specification.
