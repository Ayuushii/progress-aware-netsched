seeds [0, 1, 2, 3, 4]; D reads 7960; median read duration 9.75 ms; one-way update delay (half RTT) median 0.102 ms

| reads | count | share of reads |
|---|---|---|
| started on a reused connection with a band inherited from a previous op | 7924 | 99.5% |
| ... and that band differed from the worker's band (stale) | 6030 | 75.8% |
| ... stale and worse (lower priority) than the worker's band | 4502 | 56.6% |
| stale, correcting update applied before the read finished | 750 | 9.4% |
| stale, correcting update not applied before the read finished | 5280 | 66.3% |

D stall: 5615 ms in 276 stalled batches
| stalled batches | stall (ms) | share of D stall |
|---|---|---|
| containing a stale read | 5615 | 100.0% |
| containing a stale read whose update came too late | 5260 | 93.7% |

Stale reads ran with the inherited band for median 9.64 ms (read duration median 10.26 ms)
