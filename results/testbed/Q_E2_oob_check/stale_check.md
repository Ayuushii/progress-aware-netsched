seeds [0, 1, 2, 3, 4]; D reads 7960; median read duration 11.62 ms; one-way update delay (half RTT) median 0.112 ms

| reads | count | share of reads |
|---|---|---|
| started on a reused connection with a band inherited from a previous op | 7925 | 99.6% |
| ... and that band differed from the worker's band (stale) | 5196 | 65.3% |
| ... stale and worse (lower priority) than the worker's band | 2778 | 34.9% |
| stale, correcting update applied before the read finished | 4629 | 58.2% |
| stale, correcting update not applied before the read finished | 567 | 7.1% |

D stall: 15 ms in 5 stalled batches
| stalled batches | stall (ms) | share of D stall |
|---|---|---|
| containing a stale read | 15 | 100.0% |
| containing a stale read whose update came too late | 0 | 0.0% |

Stale reads ran with the inherited band for median 4.75 ms (read duration median 11.71 ms)
