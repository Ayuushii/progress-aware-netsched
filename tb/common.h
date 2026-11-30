#pragma once
#include <stdint.h>
#include <time.h>

#define HDR_BYTES 16
#define ACK_BYTES 8
#define CHUNK (64 * 1024)
#define MAXJOBS 7
#define MAXOPS 256
#define NBANDS 8
#define SHM_NAME "/pans_tb"

struct hdr {
  uint64_t op_id, bytes;
};

/* One active op of one job, published by its worker. Higher key = more urgent. band: the
 * worker's own band for it (used by the controller for unranked policies); sport: local port of
 * the op's connection (0 if it has none yet); op: op id, so the controller sees a new op. */
struct slot {
  uint32_t active;
  int32_t band;
  double key, remaining;
  uint32_t sport, op;
};

/* Shared between the controller and all workers on send0. */
struct shm {
  uint64_t start_ns;        /* CLOCK_MONOTONIC time of t = 0, set by the controller */
  uint32_t ready;           /* workers connected and waiting for start */
  uint32_t seq;             /* seqlock for p_bar and thr (odd while writing) */
  double p_bar;             /* mean remaining service of active ops, seconds */
  double thr[NBANDS - 1];   /* octile cut points, descending */
  struct slot slot[MAXJOBS][MAXOPS];
};

static inline uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}
