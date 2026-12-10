# Complete strategy research archive

All 18 binary parts collectively reconstruct the original ZIP exactly. The archive has 2,099 nonempty research artifacts (plus MANIFEST.sha256) including original scripts, logs, all 3,682 historical signal rows, all 26,721 historical execution attempt rows, all 1,024 coverage rows, per-expiry compressed ledgers and JSON, historical experimental outputs, December completed ledgers and diagnostics. Raw source market archives and empty incomplete December output files are not included.

From this directory:
```sh
cat strategy08_research_with_december.zip.part* > strategy08_research_with_december.zip
sha256sum strategy08_research_with_december.zip
unzip -t strategy08_research_with_december.zip
unzip strategy08_research_with_december.zip -d extracted
(cd extracted && sha256sum -c MANIFEST.sha256)
```

Expected ZIP size: 8,947,725 bytes.
Expected SHA-256: e4b208d712fe156adffcba953e7957d9b4e789061d0b2eae71978c6499b0a71c

Parts 01–17 are 524,288 bytes each; part 18 is 34,829 bytes. Git blob hashes for all parts were checked against local original bytes before commit. Full individual historical execution attempt CSV is inside the archive; the summary, full signal CSV, and coverage CSV are directly browsable in results/.
