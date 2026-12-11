# Strategy #10 — 15m / hourly threshold dominance

**Status: RESEARCH ONLY — DO NOT DEPLOY.** December exchange-send-clock replay completed on 97 usable expirations out of 102 screened. The #6/#7-style two-leg recovery policy earned a modeled minimum +$526.57 at 10 ms after fees and recovery. One split-feed hour contributed +$1,018.13; excluding it, net was -$491.56. Full-depth 10 ms net was -$127.98.

The original $24,808 estimate remains withdrawn. 83 of 97 usable windows are reconstructed split feeds with unverified omitted sequence numbers; only 14 use original/strict feeds. The final results are provisional, not live validation. Alternative-strike recovery was not implemented.

- [Final replay methodology and limitations](december_send_recovery/SEND_FINAL_README.md)
- [Latency results](december_send_recovery/send_summary.csv)
- [Hourly results](december_send_recovery/send_hourly.csv)
- [Coverage](december_send_recovery/send_coverage.csv)
- [Independent audit of superseded replay](AUDIT.md)
- Original archives remain unchanged under archive/.
