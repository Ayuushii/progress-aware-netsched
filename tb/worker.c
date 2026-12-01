/* One emulated training job on send0; the same job model as sim/model.py.
 * Usage: worker --policy=<fair|static_qos|srpt|edf|atc> <job.conf>
 * Compute is timers; gradient buckets and DataLoader ops are real TCP transfers
 * to the receiver over a pool of persistent connections. Each op's band is
 * recomputed before every 64 KB chunk and every epoch (epoch_ms, default 10), and marked with
 * setsockopt(IP_TOS); with bands=fixed it keeps the band it got at op start, and with
 * bands=*_migrate a promotion moves the op's remaining chunks to a free connection.
 * Writes events_<job>.csv and jobs_<job>.csv to out. With trace=1 it also samples every op each
 * millisecond (trace_<job>.csv: band, ATC keys from published / fresh-estimated / true values,
 * TCP_INFO of its connections) and logs band changes (trace_events_<job>.csv), for stall attribution;
 * trace=2 logs only the events. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/sockios.h>
#include <math.h>
#include <netinet/in.h>
#include <linux/tcp.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/timerfd.h>
#include <sys/uio.h>
#include <unistd.h>

#include "bands.h"
#include "common.h"

#define TIMER_ID UINT32_MAX

enum { S_READY, S_COMPUTE, S_WAIT_SYNC, S_WAIT_DATA, S_DONE };
enum { E_SYNC, E_BATCH };
enum { T_BUCKET, T_COMPUTE_DONE, T_BATCH_READY, T_EPOCH, T_SAMPLE };

struct event {
  int kind, iter, n_total, n_done;
  double unreleased, due, done_at, stall, due_true; /* due_true: sync due from the actual compute time */
};
#define RING 128

/* An op is sent as 64 KB chunks, each framed as its own {op_id, bytes} piece and acked by the
 * receiver; the op completes when all its bytes are acked. conn is the connection that carries
 * the op's next chunks (-1 if none); band is that connection's band, want the latest computed band. */
struct op {
  int used, kind, ev, conn, band, want;
  int wconn, moves;          /* connection of the latest chunks; number of migrations */
  uint64_t id, size, sent, acked;
  double lead, rem;
  double t_new, t_old;       /* last ack on wconn / on any connection the op migrated away from */
};
struct move_log {
  int ev, kind, moves;
  double done, t_new, t_old;
};
/* op: the op whose chunks this connection is writing (-1 if none). owner: the op its unacked
 * chunks belong to (-1 = free); a connection carries one op's data at a time. ring: payload
 * sizes of unacked chunks. cw/ct: bytes written / total of the current chunk (header + payload). */
struct conn {
  int fd, op, owner, ack_got, want_out;
  uint32_t sport; /* local port, published so the controller can name the flow */
  uint32_t head, n, ring[RING];
  uint64_t cw, ct;
  uint8_t ack[ACK_BYTES];
  struct hdr hdr;
};
struct timer {
  double t;
  uint64_t seq;
  int type, a, b;
};

static struct {
  double job, A, T_c, N_iter, sigma, f_bwd, buckets, bucket_bytes, R, read_bytes, meta_bytes, Q, P,
      q0, T_pre, seed, B, k, port, conns, notsent_lowat, epoch_ms, trace;
  char name[64], scenario[64], dst[64], comp_file[256], out[256], bands[16];
} cfg = {.f_bwd = 0.6, .meta_bytes = 4096, .Q = 4, .P = 2, .q0 = -1, .T_pre = 0.005, .k = 2,
         .notsent_lowat = 131072, .epoch_ms = 10, .bands = "octile"};

static const struct key {
  const char *name;
  double *num;
  char *str;
  size_t len;
} keys[] = {
#define NUM(x) {#x, &cfg.x, NULL, 0}
#define STR(x) {#x, NULL, cfg.x, sizeof cfg.x}
    NUM(job), NUM(A), NUM(T_c), NUM(N_iter), NUM(sigma), NUM(f_bwd), NUM(buckets),
    NUM(bucket_bytes), NUM(R), NUM(read_bytes), NUM(meta_bytes), NUM(Q), NUM(P), NUM(q0),
    NUM(T_pre), NUM(seed), NUM(B), NUM(k), NUM(port), NUM(conns), NUM(notsent_lowat), NUM(epoch_ms), NUM(trace),
    STR(name), STR(scenario), STR(dst), STR(comp_file), STR(out), STR(bands),
};

static int policy, job, n_iter, has_data, fixed_bands, migrate;
static const char *policy_name;
static double *comp, *cum;
static FILE *trace_f, *tev_f;
static struct event *evs;
static int n_ev;
static struct op ops[MAXOPS];
static struct conn *conns;
static int n_conns;
static int pending[MAXOPS], n_pending;
static struct timer *heap;
static int n_heap;
static uint64_t tseq, next_id = 1, start_ns;
static uint64_t n_demote, n_promote, n_migrate, n_deferred; /* mid-op band changes */
static struct move_log *moves;
static int n_moves;
static double epoch;
static struct shm *shm;
static int ep, tfd;

static int state = S_READY, c, sync_ev = -1, inflight, qcount, next_fetch;
static char *inq;
static int *batch_ev;
static double wait_from, iter_start, coll_stall, data_stall, finish = -1;

static void die(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  fprintf(stderr, "worker %d: ", job);
  vfprintf(stderr, fmt, ap);
  fprintf(stderr, " (errno %s)\n", strerror(errno));
  exit(1);
}

static double now(void) { return (double)(int64_t)(now_ns() - start_ns) / 1e9; }

/* ---- config ---- */

static void load_conf(const char *path) {
  FILE *f = fopen(path, "r");
  if (!f) die("open %s", path);
  char line[512];
  while (fgets(line, sizeof line, f)) {
    line[strcspn(line, "\r\n")] = 0;
    if (!line[0] || line[0] == '#') continue;
    char *eq = strchr(line, '=');
    if (!eq) die("bad config line: %s", line);
    *eq = 0;
    const struct key *k = NULL;
    for (size_t i = 0; i < sizeof keys / sizeof *keys; i++)
      if (!strcmp(keys[i].name, line)) k = &keys[i];
    if (!k) die("unknown config key %s", line);
    if (k->num) {
      char *end;
      *k->num = strtod(eq + 1, &end);
      if (end == eq + 1 || *end) die("bad number for %s", line);
    } else {
      snprintf(k->str, k->len, "%s", eq + 1);
    }
  }
  fclose(f);
}

static void load_comp(void) {
  FILE *f = fopen(cfg.comp_file, "r");
  if (!f) die("open %s", cfg.comp_file);
  comp = malloc(n_iter * sizeof *comp);
  for (int i = 0; i < n_iter; i++)
    if (fscanf(f, "%lf", &comp[i]) != 1) die("comp_file has fewer than %d values", n_iter);
  fclose(f);
}

/* ---- timers ---- */

static int tless(const struct timer *x, const struct timer *y) {
  return x->t < y->t || (x->t == y->t && x->seq < y->seq);
}

static void push(double t, int type, int a, int b) {
  static int cap;
  if (n_heap == cap) heap = realloc(heap, (cap = cap ? 2 * cap : 64) * sizeof *heap);
  int i = n_heap++;
  heap[i] = (struct timer){t, tseq++, type, a, b};
  while (i && tless(&heap[i], &heap[(i - 1) / 2])) {
    struct timer x = heap[i];
    heap[i] = heap[(i - 1) / 2];
    heap[(i - 1) / 2] = x;
    i = (i - 1) / 2;
  }
}

static struct timer pop(void) {
  struct timer top = heap[0];
  heap[0] = heap[--n_heap];
  for (int i = 0;;) {
    int l = 2 * i + 1, r = l + 1, m = i;
    if (l < n_heap && tless(&heap[l], &heap[m])) m = l;
    if (r < n_heap && tless(&heap[r], &heap[m])) m = r;
    if (m == i) break;
    struct timer x = heap[i];
    heap[i] = heap[m];
    heap[m] = x;
    i = m;
  }
  return top;
}

static void arm(double t) {
  uint64_t abs = start_ns + (uint64_t)fmax(0.0, t * 1e9);
  struct itimerspec its = {.it_value = {abs / 1000000000ull, abs % 1000000000ull}};
  if (timerfd_settime(tfd, TFD_TIMER_ABSTIME, &its, NULL) < 0) die("timerfd_settime");
}

/* ---- bands ---- */

/* Bytes not yet in a chunk, plus what its connections have not yet had acked by TCP. */
static double op_remaining(int i) {
  const struct op *o = &ops[i];
  double r = (double)(o->size - o->sent);
  for (int ci = 0; ci < n_conns; ci++)
    if (conns[ci].owner == i) {
      int outq = 0;
      ioctl(conns[ci].fd, SIOCOUTQ, &outq);
      r += outq + (double)(conns[ci].ct - conns[ci].cw);
    }
  double left = (double)(o->size - o->acked);
  return r < left ? r : left;
}

/* Batch due times follow Job.refresh_dues in sim/model.py. */
static double event_due(const struct event *e, double t) {
  if (e->kind == E_SYNC || e->done_at >= 0) return e->due;
  int m = c;
  double tf = t;
  if (state == S_COMPUTE) {
    m = c + 1;
    tf = fmax(t, iter_start + cfg.T_c);
  } else if (state == S_WAIT_SYNC) {
    m = c + 1;
  }
  return tf + (e->iter - m) * cfg.T_c - cfg.T_pre;
}

static void read_thresholds(double *thr, double *p_bar) {
  uint32_t s1, s2;
  do {
    s1 = __atomic_load_n(&shm->seq, __ATOMIC_ACQUIRE);
    memcpy(thr, shm->thr, sizeof shm->thr);
    *p_bar = shm->p_bar;
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
    s2 = __atomic_load_n(&shm->seq, __ATOMIC_RELAXED);
  } while ((s1 & 1) || s1 != s2);
}

static void set_tos(int ci, int band) {
  int tos = ((job << 3) | band) << 2;
  if (setsockopt(conns[ci].fd, IPPROTO_IP, IP_TOS, &tos, sizeof tos) < 0) die("IP_TOS");
}

/* ---- tracing (trace=1) ---- */

static const char *kind_names[] = {"coll", "meta", "read"};

static struct tcp_info tcpinfo(int ci) {
  struct tcp_info ti = {0};
  socklen_t len = sizeof ti;
  getsockopt(conns[ci].fd, IPPROTO_TCP, TCP_INFO, &ti, &len);
  return ti;
}

static void tev(int i, const char *type, int from, int to, int cwnd) {
  if (!tev_f) return;
  const struct op *o = &ops[i];
  int ci = o->conn >= 0 ? o->conn : o->wconn;
  fprintf(tev_f, "%s,%s,%d,%d,%.6f,%llu,%d,%d,%s,%s,%d,%d,%d,%u\n", cfg.scenario, policy_name, (int)cfg.seed, job,
          now(), (unsigned long long)o->id, o->ev, evs[o->ev].iter, kind_names[o->kind], type, from, to, cwnd,
          ci >= 0 ? conns[ci].sport : 0);
}

/* Due time from the actual compute times (the simulator's due_oracle). */
static double event_due_true(const struct event *e, double t) {
  if (e->kind == E_SYNC) return e->due_true;
  int m = c;
  double tf = t;
  if (state == S_COMPUTE) {
    m = c + 1;
    tf = iter_start + comp[c];
  } else if (state == S_WAIT_SYNC) {
    m = c + 1;
  }
  return tf + cum[e->iter] - cum[m] - cfg.T_pre;
}

/* Recompute op i's band and publish its key for the controller. A demotion (or, without
 * migration, any change) re-marks the op's connection in place; with migration a promotion is
 * left in want and carried out by try_migrate at a chunk boundary, so it never reorders.
 * refresh: re-read the remaining bytes of all ops of the same event first. */
static void reband(int i, int refresh) {
  struct op *o = &ops[i];
  struct slot *s = &shm->slot[job - 1][i];
  double key = 0;
  int band;
  if (policy_ranked(policy)) {
    double t = now(), W = evs[o->ev].unreleased, thr[NBANDS - 1], p_bar;
    for (int j = 0; j < MAXOPS; j++)
      if (ops[j].used && ops[j].ev == o->ev) {
        if (refresh) ops[j].rem = op_remaining(j);
        W += ops[j].rem;
      }
    struct opview v = {o->kind, cfg.A, W / cfg.B, event_due(&evs[o->ev], t) - o->lead,
                       o->rem / cfg.B, t};
    read_thresholds(thr, &p_bar);
    key = rank_key(policy, &v, p_bar, cfg.k);
    band = band_from_key(key, thr);
  } else {
    band = fixed_band(policy, o->kind);
  }
  s->key = key;
  s->remaining = o->rem;
  s->band = band;
  s->sport = o->wconn >= 0 ? conns[o->wconn].sport : 0; /* the flow its remaining bytes are on */
  s->op = (uint32_t)o->id;
  __atomic_store_n(&s->active, 1, __ATOMIC_RELEASE);
  o->want = band;
  /* Re-mark the op's socket on every re-band until the op completes: while it writes chunks that is
   * conn; after its last chunk, its unacked data is on wconn, which (without migration) carries
   * only this op until those chunks are acked. With migration, promotions never re-mark in place. */
  int ci = o->conn >= 0 ? o->conn : migrate ? -1 : o->wconn;
  if (ci < 0 || o->band < 0 || band == o->band || fixed_bands || (migrate && band < o->band)) return;
  set_tos(ci, band);
  if (band > o->band) n_demote++; else n_promote++;
  tev(i, band > o->band ? "demote" : "promote", o->band, band, -1);
  o->band = band;
}

/* ---- transfers ---- */

static void send_more(int ci);
static void assign(int i, int ci);
static void set_out(int ci, int on);

static int free_conn(void) {
  for (int ci = 0; ci < n_conns; ci++)
    if (conns[ci].owner < 0) return ci;
  return -1;
}

static void release_conn(int ci) {
  conns[ci].owner = conns[ci].op = -1;
  if (n_pending) {
    int j = pending[0];
    memmove(pending, pending + 1, --n_pending * sizeof *pending);
    assign(j, ci);
  }
}

/* Promotion with migration: if none of the current chunk has been written yet, take that chunk
 * back and continue the op on a free connection marked with the new band. The old connection
 * delivers what it already holds and is freed once those chunks are acked. Returns 1 if moved. */
static int try_migrate(int i) {
  struct op *o = &ops[i];
  if (!migrate || o->conn < 0 || o->want >= o->band) return 0;
  struct conn *old = &conns[o->conn];
  if (old->cw) return 0;
  int nc = free_conn();
  if (nc < 0) {
    n_deferred++;
    tev(i, "deferred", o->band, o->want, -1);
    return 0;
  }
  int oc = o->conn;
  if (old->ct) {
    old->n--;
    o->sent -= old->ct - HDR_BYTES;
    old->ct = 0;
  }
  old->op = -1;
  set_out(oc, 0);
  conns[nc].owner = conns[nc].op = i;
  o->conn = o->wconn = nc;
  o->moves++;
  tev(i, "migrate", o->band, o->want, tev_f ? (int)tcpinfo(nc).tcpi_snd_cwnd : -1);
  o->band = o->want;
  set_tos(nc, o->band);
  n_migrate++;
  if (!old->n) release_conn(oc);
  send_more(nc);
  return 1;
}

static void reband_all(void) {
  if (policy_ranked(policy))
    for (int i = 0; i < MAXOPS; i++)
      if (ops[i].used) ops[i].rem = op_remaining(i);
  for (int i = 0; i < MAXOPS; i++)
    if (ops[i].used) {
      reband(i, 0);
      try_migrate(i);
    }
}

static void set_out(int ci, int on) {
  struct conn *cn = &conns[ci];
  if (cn->want_out == on) return;
  struct epoll_event e = {.events = EPOLLIN | (on ? EPOLLOUT : 0), .data.u32 = ci};
  if (epoll_ctl(ep, EPOLL_CTL_MOD, cn->fd, &e) < 0) die("epoll_ctl");
  cn->want_out = on;
}

/* Write the op's chunks on connection ci until the socket is full. The band is recomputed
 * before every chunk after the first; a promotion may move the op to another connection here. */
static void send_more(int ci) {
  static char zeros[CHUNK];
  struct conn *cn = &conns[ci];
  int i = cn->op;
  struct op *o = &ops[i];
  for (;;) {
    if (cn->cw == cn->ct) {
      cn->cw = cn->ct = 0;
      if (o->sent == o->size) {
        cn->op = o->conn = -1;
        break;
      }
      if (cn->n == RING) break; /* resumes when an ack frees a slot */
      if (o->sent) {
        reband(i, 1);
        if (try_migrate(i)) return;
      }
      uint64_t len = o->size - o->sent < CHUNK ? o->size - o->sent : CHUNK;
      cn->hdr = (struct hdr){o->id, len};
      cn->ct = HDR_BYTES + len;
      cn->ring[(cn->head + cn->n++) % RING] = (uint32_t)len;
      o->sent += len;
    }
    struct iovec iov[2];
    int n = 0;
    if (cn->cw < HDR_BYTES) iov[n++] = (struct iovec){(char *)&cn->hdr + cn->cw, HDR_BYTES - cn->cw};
    iov[n++] = (struct iovec){zeros, cn->ct - (cn->cw > HDR_BYTES ? cn->cw : HDR_BYTES)};
    ssize_t w = writev(cn->fd, iov, n);
    if (w < 0) {
      if (errno == EAGAIN) {
        set_out(ci, 1);
        return;
      }
      die("writev");
    }
    cn->cw += w;
  }
  set_out(ci, 0);
}

static void assign(int i, int ci) {
  struct op *o = &ops[i];
  conns[ci].owner = conns[ci].op = i;
  o->conn = o->wconn = ci;
  o->band = -1;
  reband(i, 1);
  o->band = o->want;
  set_tos(ci, o->band);
  tev(i, "start", -1, o->band, tev_f ? (int)tcpinfo(ci).tcpi_snd_cwnd : -1);
  send_more(ci);
}

static void release_op(int e, int kind, double size, double lead) {
  int i = 0;
  while (i < MAXOPS && ops[i].used) i++;
  if (i == MAXOPS) die("more than %d active ops", MAXOPS);
  ops[i] = (struct op){.used = 1, .kind = kind, .ev = e, .conn = -1, .wconn = -1, .band = -1,
                       .id = next_id++, .size = (uint64_t)size, .lead = lead, .rem = size};
  evs[e].unreleased -= size;
  tev(i, "release", -1, -1, -1);
  int ci = free_conn();
  if (ci >= 0) {
    assign(i, ci);
  } else {
    pending[n_pending++] = i;
    if (policy_ranked(policy)) reband(i, 0);
  }
}

/* ---- job model (sim/model.py Job) ---- */

static void try_start(void);
static void sync_done(void);

static int new_event(int kind, int iter, int n_total, double bytes) {
  evs[n_ev] = (struct event){kind, iter, n_total, 0, bytes, 0, -1, 0, 0};
  return n_ev++;
}

static void fetch(int n) {
  int e = new_event(E_BATCH, n, (int)cfg.R + (cfg.meta_bytes > 0), cfg.meta_bytes + cfg.R * cfg.read_bytes);
  inflight++;
  batch_ev[n] = e;
  if (cfg.meta_bytes > 0)
    release_op(e, K_META, cfg.meta_bytes, cfg.R * cfg.read_bytes / cfg.B);
  else
    for (int r = 0; r < cfg.R; r++) release_op(e, K_READ, cfg.read_bytes, 0);
}

static void try_fetch(void) {
  while (inflight < cfg.P && qcount + inflight < cfg.Q && next_fetch < n_iter) fetch(next_fetch++);
}

static void batch_ready(int n) {
  inflight--;
  inq[n] = 1;
  qcount++;
  try_fetch();
  if (state == S_WAIT_DATA && c == n) try_start();
}

static void compute(void) {
  double s = now(), T = comp[c];
  iter_start = s;
  state = S_COMPUTE;
  if (cfg.buckets > 0) {
    int n = (int)cfg.buckets;
    sync_ev = new_event(E_SYNC, c, n, n * cfg.bucket_bytes);
    evs[sync_ev].due = s + cfg.T_c;
    evs[sync_ev].due_true = s + T;
    for (int k = 0; k < n; k++)
      push(s + (1 - cfg.f_bwd) * T + (k + 1.0) / n * cfg.f_bwd * T, T_BUCKET, sync_ev, k);
  }
  push(s + T, T_COMPUTE_DONE, c, 0);
}

static void next_iter(void) {
  c++;
  sync_ev = -1;
  state = S_READY;
  try_start();
}

static void try_start(void) {
  double t = now();
  if (c >= n_iter) {
    state = S_DONE;
    finish = t;
    return;
  }
  if (has_data && !inq[c]) {
    if (state != S_WAIT_DATA) {
      state = S_WAIT_DATA;
      wait_from = t;
    }
    return;
  }
  if (state == S_WAIT_DATA) {
    data_stall += t - wait_from;
    if (batch_ev[c] >= 0) evs[batch_ev[c]].stall = t - wait_from;
  }
  if (has_data) {
    inq[c] = 0;
    qcount--;
    try_fetch();
  }
  compute();
}

static void compute_done(void) {
  if (sync_ev < 0 || evs[sync_ev].done_at >= 0) {
    next_iter();
  } else {
    state = S_WAIT_SYNC;
    wait_from = now();
  }
}

static void sync_done(void) {
  if (state != S_WAIT_SYNC) return;
  double s = now() - wait_from;
  coll_stall += s;
  evs[sync_ev].stall = s;
  next_iter();
}

static void op_complete(int i) {
  int e = ops[i].ev, kind = ops[i].kind;
  double t = now();
  tev(i, "done", ops[i].band, -1, -1);
  if (ops[i].moves) {
    static int cap;
    if (n_moves == cap) moves = realloc(moves, (cap = cap ? 2 * cap : 256) * sizeof *moves);
    moves[n_moves++] = (struct move_log){e, kind, ops[i].moves, t, ops[i].t_new, ops[i].t_old};
  }
  __atomic_store_n(&shm->slot[job - 1][i].active, 0, __ATOMIC_RELEASE);
  ops[i].used = 0;
  if (kind == K_META)
    for (int r = 0; r < cfg.R; r++) release_op(e, K_READ, cfg.read_bytes, 0);
  struct event *ev = &evs[e];
  if (++ev->n_done == ev->n_total) {
    if (ev->kind == E_BATCH) ev->due = event_due(ev, t);
    ev->done_at = t;
    if (ev->kind == E_SYNC)
      sync_done();
    else
      push(t + cfg.T_pre, T_BATCH_READY, ev->iter, 0);
  }
}

/* Each ack covers the oldest unacked chunk on this connection. */
static void on_readable(int ci) {
  struct conn *cn = &conns[ci];
  for (;;) {
    ssize_t r = read(cn->fd, cn->ack + cn->ack_got, ACK_BYTES - cn->ack_got);
    if (r < 0 && errno == EAGAIN) return;
    if (r <= 0) die("read ack");
    if ((cn->ack_got += r) < ACK_BYTES) continue;
    cn->ack_got = 0;
    uint64_t id;
    memcpy(&id, cn->ack, sizeof id);
    int i = cn->owner;
    if (i < 0 || !cn->n || ops[i].id != id) die("unexpected ack %llu", (unsigned long long)id);
    ops[i].acked += cn->ring[cn->head];
    *(ci == ops[i].wconn ? &ops[i].t_new : &ops[i].t_old) = now();
    cn->head = (cn->head + 1) % RING;
    cn->n--;
    if (ops[i].acked == ops[i].size) op_complete(i);
    if (cn->op >= 0)
      send_more(ci);
    else if (!cn->n && cn->owner == i)
      release_conn(ci);
  }
}

/* One trace row per active op: its band, its ATC key as published / recomputed now from the
 * worker's estimates / recomputed now from true due times, and TCP_INFO of its connections. */
static void sample_all(void) {
  double t = now(), thr[NBANDS - 1], p_bar;
  read_thresholds(thr, &p_bar);
  uint64_t job_acked = 0;
  for (int ci = 0; ci < n_conns; ci++) job_acked += tcpinfo(ci).tcpi_bytes_acked;
  for (int i = 0; i < MAXOPS; i++)
    if (ops[i].used) ops[i].rem = op_remaining(i);
  for (int i = 0; i < MAXOPS; i++) {
    struct op *o = &ops[i];
    if (!o->used) continue;
    const struct event *e = &evs[o->ev];
    double W = e->unreleased;
    for (int j = 0; j < MAXOPS; j++)
      if (ops[j].used && ops[j].ev == o->ev) W += ops[j].rem;
    struct opview v = {o->kind, cfg.A, W / cfg.B, event_due(e, t) - o->lead, o->rem / cfg.B, t};
    double key_fresh = rank_key(policy, &v, p_bar, cfg.k);
    v.due = event_due_true(e, t) - o->lead;
    double key_true = rank_key(policy, &v, p_bar, cfg.k);
    struct tcp_info w = {0};
    if (o->conn >= 0) w = tcpinfo(o->conn);
    uint64_t old_unacked = 0;
    int n_old = 0;
    for (int ci = 0; ci < n_conns; ci++)
      if (conns[ci].owner == i && ci != o->wconn) {
        struct tcp_info ti = tcpinfo(ci);
        old_unacked += (uint64_t)ti.tcpi_unacked * ti.tcpi_snd_mss;
        n_old++;
      }
    fprintf(trace_f, "%s,%s,%d,%d,%.6f,%llu,%d,%d,%s,%d,%d,%.6f,%.6f,%.6f,%.0f,%llu,%llu,%llu,%d,%u,%u,%u,%u,%u,%llu,%d,%llu\n",
            cfg.scenario, policy_name, (int)cfg.seed, job, t, (unsigned long long)o->id, o->ev, e->iter,
            kind_names[o->kind], o->band, o->want, shm->slot[job - 1][i].key, key_fresh, key_true, o->rem,
            (unsigned long long)o->size, (unsigned long long)o->sent, (unsigned long long)o->acked, o->conn >= 0,
            w.tcpi_snd_cwnd, w.tcpi_unacked, w.tcpi_ca_state, w.tcpi_notsent_bytes, w.tcpi_snd_mss,
            (unsigned long long)old_unacked, n_old, (unsigned long long)job_acked);
  }
}

static void fire(const struct timer *tm) {
  switch (tm->type) {
  case T_BUCKET:
    release_op(tm->a, K_COLL, cfg.bucket_bytes, 0);
    break;
  case T_COMPUTE_DONE:
    compute_done();
    break;
  case T_BATCH_READY:
    batch_ready(tm->a);
    break;
  case T_EPOCH:
    reband_all();
    push(tm->t + epoch, T_EPOCH, 0, 0);
    break;
  case T_SAMPLE:
    sample_all();
    push(tm->t + 0.001, T_SAMPLE, 0, 0);
    break;
  }
}

/* ---- setup and output ---- */

static void open_shm(void) {
  int fd = -1;
  for (int i = 0; i < 1000 && fd < 0; i++)
    if ((fd = shm_open(SHM_NAME, O_RDWR, 0)) < 0) usleep(10000);
  if (fd < 0) die("shm_open %s (is the controller running?)", SHM_NAME);
  shm = mmap(NULL, sizeof *shm, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  if (shm == MAP_FAILED) die("mmap");
  close(fd);
}

static void open_conns(void) {
  int one = 1, lowat = (int)cfg.notsent_lowat;
  struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons((int)cfg.port)};
  if (inet_pton(AF_INET, cfg.dst, &a.sin_addr) != 1) die("bad dst %s", cfg.dst);
  /* one connection per op that can be active at once; twice that with migration */
  n_conns = cfg.conns > 0 ? (int)cfg.conns
                          : ((int)cfg.buckets + (has_data ? (int)cfg.P * (cfg.R > 1 ? (int)cfg.R : 1) : 0)) * (migrate ? 2 : 1);
  conns = calloc(n_conns, sizeof *conns);
  for (int ci = 0; ci < n_conns; ci++) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    if (lowat > 0) setsockopt(fd, IPPROTO_TCP, TCP_NOTSENT_LOWAT, &lowat, sizeof lowat);
    if (connect(fd, (struct sockaddr *)&a, sizeof a) < 0) die("connect %s:%d", cfg.dst, (int)cfg.port);
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    struct sockaddr_in me;
    socklen_t mlen = sizeof me;
    if (getsockname(fd, (struct sockaddr *)&me, &mlen) < 0) die("getsockname");
    conns[ci] = (struct conn){.fd = fd, .op = -1, .owner = -1, .sport = ntohs(me.sin_port)};
    struct epoll_event e = {.events = EPOLLIN, .data.u32 = ci};
    if (epoll_ctl(ep, EPOLL_CTL_ADD, fd, &e) < 0) die("epoll_ctl add");
  }
}

static void write_csvs(void) {
  static const char *types[] = {"sync", "batch"};
  char path[512];
  snprintf(path, sizeof path, "%s/events_%d.csv", cfg.out, job);
  FILE *f = fopen(path, "w");
  if (!f) die("open %s", path);
  fprintf(f, "scenario,policy,seed,event,job,type,iter,A,due,completion,stall,cost\n");
  for (int e = 0; e < n_ev; e++)
    fprintf(f, "%s,%s,%d,%d,%d,%s,%d,%g,%.9f,%.9f,%.9f,%.9f\n", cfg.scenario, policy_name, (int)cfg.seed, e,
            job, types[evs[e].kind], evs[e].iter, cfg.A, evs[e].due, evs[e].done_at, evs[e].stall,
            cfg.A * evs[e].stall);
  fclose(f);
  snprintf(path, sizeof path, "%s/jobs_%d.csv", cfg.out, job);
  if (!(f = fopen(path, "w"))) die("open %s", path);
  fprintf(f, "scenario,policy,seed,job,name,A,T_c,n_iter,iters_done,finish,coll_stall,data_stall,"
             "wasted_coll,wasted_data,wasted\n");
  fprintf(f, "%s,%s,%d,%d,%s,%g,%g,%d,%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f\n", cfg.scenario, policy_name,
          (int)cfg.seed, job, cfg.name, cfg.A, cfg.T_c, n_iter, c, finish, coll_stall, data_stall,
          cfg.A * coll_stall, cfg.A * data_stall, cfg.A * (coll_stall + data_stall));
  fclose(f);
  static const char *kinds[] = {"coll", "meta", "read"};
  snprintf(path, sizeof path, "%s/migrations_%d.csv", cfg.out, job);
  if (!(f = fopen(path, "w"))) die("open %s", path);
  fprintf(f, "scenario,policy,seed,job,event,iter,kind,moves,completion,last_ack_new,last_ack_old\n");
  for (int m = 0; m < n_moves; m++)
    fprintf(f, "%s,%s,%d,%d,%d,%d,%s,%d,%.9f,%.9f,%.9f\n", cfg.scenario, policy_name, (int)cfg.seed, job,
            moves[m].ev, evs[moves[m].ev].iter, kinds[moves[m].kind], moves[m].moves, moves[m].done,
            moves[m].t_new, moves[m].t_old);
  fclose(f);
}

int main(int argc, char **argv) {
  if (argc != 3 || strncmp(argv[1], "--policy=", 9) || (policy = policy_parse(argv[1] + 9)) < 0) {
    fprintf(stderr, "usage: %s --policy=<fair|static_qos|srpt|edf|atc> <job.conf>\n", argv[0]);
    return 1;
  }
  policy_name = argv[1] + 9;
  load_conf(argv[2]);
  job = (int)cfg.job;
  n_iter = (int)cfg.N_iter;
  has_data = cfg.R > 0;
  fixed_bands = !strcmp(cfg.bands, "fixed");
  migrate = strstr(cfg.bands, "migrate") != NULL;
  if (job < 1 || job > MAXJOBS || n_iter < 1 || cfg.B <= 0) die("config needs job 1..7, N_iter, B");
  load_comp();
  cum = calloc(n_iter + 1, sizeof *cum);
  for (int n = 0; n < n_iter; n++) cum[n + 1] = cum[n] + comp[n];
  if (cfg.trace > 0) { /* trace=1: 1 ms samples and events; trace=2: events only */
    char path[512];
    snprintf(path, sizeof path, "%s/trace_%d.csv", cfg.out, job);
    if (cfg.trace == 1 && !(trace_f = fopen(path, "w"))) die("open %s", path);
    if (trace_f) fprintf(trace_f, "scenario,policy,seed,job,t,op,event,iter,kind,band,want,key_pub,key_fresh,key_true,rem,size,"
                     "sent,acked,writing,cwnd,unacked,ca_state,notsent,mss,old_unacked,n_old,job_acked\n");
    snprintf(path, sizeof path, "%s/trace_events_%d.csv", cfg.out, job);
    if (!(tev_f = fopen(path, "w"))) die("open %s", path);
    fprintf(tev_f, "scenario,policy,seed,job,t,op,event,iter,kind,type,from_band,to_band,cwnd,sport\n");
  }
  prctl(PR_SET_TIMERSLACK, 1UL);

  evs = calloc(2 * n_iter + 1, sizeof *evs);
  inq = calloc(n_iter, 1);
  batch_ev = malloc(n_iter * sizeof *batch_ev);
  for (int n = 0; n < n_iter; n++) batch_ev[n] = -1;

  ep = epoll_create1(0);
  tfd = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK);
  struct epoll_event te = {.events = EPOLLIN, .data.u32 = TIMER_ID};
  epoll_ctl(ep, EPOLL_CTL_ADD, tfd, &te);
  open_shm();
  open_conns();

  __atomic_add_fetch(&shm->ready, 1, __ATOMIC_ACQ_REL);
  while (!(start_ns = __atomic_load_n(&shm->start_ns, __ATOMIC_ACQUIRE))) usleep(1000);
  struct timespec ts = {start_ns / 1000000000ull, start_ns % 1000000000ull};
  clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);

  if (has_data) {
    int q0 = cfg.q0 < 0 ? (int)cfg.Q : (int)cfg.q0;
    for (int n = 0; n < q0 && n < n_iter; n++) inq[n] = 1, qcount++;
    next_fetch = qcount;
    try_fetch();
  }
  try_start();
  epoch = cfg.epoch_ms / 1000.0;
  push(epoch, T_EPOCH, 0, 0);
  if (trace_f) push(0.001, T_SAMPLE, 0, 0);

  struct epoll_event evv[64];
  while (state != S_DONE) {
    while (n_heap && heap[0].t <= now() && state != S_DONE) {
      struct timer tm = pop();
      fire(&tm);
    }
    if (state == S_DONE) break;
    arm(heap[0].t);
    int n = epoll_wait(ep, evv, 64, -1);
    if (n < 0) {
      if (errno == EINTR) continue;
      die("epoll_wait");
    }
    for (int k = 0; k < n; k++) {
      uint32_t id = evv[k].data.u32;
      if (id == TIMER_ID) {
        uint64_t x;
        if (read(tfd, &x, sizeof x) < 0 && errno != EAGAIN) die("read timerfd");
        continue;
      }
      if (evv[k].events & (EPOLLERR | EPOLLHUP)) die("connection %u failed", id);
      if (evv[k].events & EPOLLIN) on_readable(id);
      if ((evv[k].events & EPOLLOUT) && conns[id].op >= 0) send_more(id);
    }
  }

  for (int ci = 0; ci < n_conns; ci++) close(conns[ci].fd);
  write_csvs();
  if (trace_f) fclose(trace_f);
  if (tev_f) fclose(tev_f);
  fprintf(stderr, "worker %d (%s): %d iters, finish %.3f s, wasted %.3f accel-s (coll %.3f, data %.3f), "
          "%llu ops, mid-op band changes: %llu demotions, %llu in-place promotions, %llu migrations "
          "(%llu deferred, no free connection)\n", job, cfg.name, c, finish, cfg.A * (coll_stall + data_stall),
          cfg.A * coll_stall, cfg.A * data_stall, (unsigned long long)(next_id - 1), (unsigned long long)n_demote,
          (unsigned long long)n_promote, (unsigned long long)n_migrate, (unsigned long long)n_deferred);
  return 0;
}
