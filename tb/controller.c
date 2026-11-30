/* Band controller on send0. Usage: controller key=value...
 *   njobs=N B=<bytes/s> [bands=octile|rank] [epoch_ms=10]
 *   out-of-band mode (Phase Q): policy=<name> agent=<ip:port> src=<ip> dst=<ip> dport=<port> log=<csv>
 * Creates the shared-memory table, starts all workers together once njobs have connected, then
 * every epoch reads all active ops' rank keys and publishes p_bar (mean remaining service) and 7
 * cut points: octiles, or rank bands (band = rank, capped at 7, so bands move only when order
 * changes). Across hosts this would be a network controller; shared memory works because all
 * workers run on one host.
 * With agent=, each epoch it also computes every op's band (from the new cut points for ranked
 * policies, the worker's fixed band otherwise) and sends the router agent one UDP datagram of
 * updates "<src> <dst> <sport> <dport> <band> <gen>" for flows whose band or op changed, each
 * with a new generation. log= gets one row per datagram: seq, updates, send and ack time (s);
 * ulog= (optional) one row per update: send time, sport, op id, band, generation.
 * Runs until SIGTERM/SIGINT. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/timerfd.h>
#include <unistd.h>

#include "bands.h"
#include "common.h"

#define PENDING 4096

static volatile sig_atomic_t stop;
static void on_signal(int sig) { (void)sig; stop = 1; }

static int desc(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x < y) - (x > y);
}

static int rank_mode;

/* Band of the op at rank r of n: octiles, or (rank mode) the rank itself capped at 7. */
static int band_of_rank(int r, int n) {
  if (rank_mode) return r < NBANDS - 1 ? r : NBANDS - 1;
  return r * NBANDS / n;
}

static const char *arg(int argc, char **argv, const char *key, const char *def) {
  size_t n = strlen(key);
  for (int i = 1; i < argc; i++)
    if (!strncmp(argv[i], key, n) && argv[i][n] == '=') return argv[i] + n + 1;
  return def;
}

/* ---- out-of-band updates ---- */

static int agent_fd = -1, ranked;
static struct sockaddr_in agent;
static const char *src_ip, *dst_ip;
static unsigned dport;
static FILE *log_f, *ulog_f;
static uint64_t start, gen;
static uint32_t seq;
static int16_t last_band[65536];
static uint32_t last_op[65536];
static uint64_t sent_ns[PENDING];
static int sent_n[PENDING];

static void drain_acks(void) {
  char buf[64];
  ssize_t r;
  while ((r = recv(agent_fd, buf, sizeof buf - 1, MSG_DONTWAIT)) > 0) {
    unsigned a;
    buf[r] = 0;
    if (sscanf(buf, "ack %u", &a) == 1 && sent_ns[a % PENDING])
      fprintf(log_f, "%u,%d,%.6f,%.6f\n", a, sent_n[a % PENDING],
              (double)(int64_t)(sent_ns[a % PENDING] - start) / 1e9, (double)(int64_t)(now_ns() - start) / 1e9);
  }
}

static void push_updates(struct shm *s, int njobs) {
  char buf[16384];
  int len = snprintf(buf, sizeof buf, "seq %u\n", seq), n = 0;
  for (int j = 0; j < njobs; j++)
    for (int i = 0; i < MAXOPS; i++) {
      struct slot *sl = &s->slot[j][i];
      if (!__atomic_load_n(&sl->active, __ATOMIC_ACQUIRE) || !sl->sport || sl->sport > 65535) continue;
      int band = ranked ? band_from_key(sl->key, s->thr) : sl->band;
      if (band < 0 || (band == last_band[sl->sport] && sl->op == last_op[sl->sport])) continue;
      if (len > (int)sizeof buf - 80) break;
      last_band[sl->sport] = (int16_t)band;
      last_op[sl->sport] = sl->op;
      len += snprintf(buf + len, sizeof buf - len, "%s %s %u %u %d %llu\n", src_ip, dst_ip, sl->sport, dport, band,
                      (unsigned long long)++gen);
      if (ulog_f)
        fprintf(ulog_f, "%.6f,%u,%u,%d,%llu\n", (double)(int64_t)(now_ns() - start) / 1e9, sl->sport, sl->op, band,
                (unsigned long long)gen);
      n++;
    }
  if (n) {
    sendto(agent_fd, buf, len, 0, (struct sockaddr *)&agent, sizeof agent);
    sent_ns[seq % PENDING] = now_ns();
    sent_n[seq % PENDING] = n;
    seq++;
    struct pollfd p = {agent_fd, POLLIN, 0};
    poll(&p, 1, 5); /* wait up to 5 ms for the ack, so its time is not quantized to the epoch */
  }
  drain_acks();
}

int main(int argc, char **argv) {
  int njobs = atoi(arg(argc, argv, "njobs", "0"));
  double B = atof(arg(argc, argv, "B", "0"));
  const char *bands = arg(argc, argv, "bands", "octile"), *ag = arg(argc, argv, "agent", NULL);
  if (njobs < 1 || njobs > MAXJOBS || B <= 0 || (strcmp(bands, "octile") && strcmp(bands, "rank"))) {
    fprintf(stderr, "usage: %s njobs=N B=<bytes/s> [bands=octile|rank] [epoch_ms=10] [policy= agent=ip:port "
                    "src= dst= dport= log=]\n", argv[0]);
    return 1;
  }
  uint64_t epoch_ns = (uint64_t)(atof(arg(argc, argv, "epoch_ms", "10")) * 1e6);
  rank_mode = !strcmp(bands, "rank");
  if (ag) {
    char ip[64];
    unsigned port;
    int p = policy_parse(arg(argc, argv, "policy", ""));
    src_ip = arg(argc, argv, "src", NULL);
    dst_ip = arg(argc, argv, "dst", NULL);
    dport = (unsigned)atoi(arg(argc, argv, "dport", "0"));
    const char *lp = arg(argc, argv, "log", NULL);
    if (p < 0 || !src_ip || !dst_ip || !dport || !lp || sscanf(ag, "%63[^:]:%u", ip, &port) != 2) {
      fprintf(stderr, "out-of-band mode needs policy=, agent=ip:port, src=, dst=, dport=, log=\n");
      return 1;
    }
    ranked = policy_ranked(p);
    agent = (struct sockaddr_in){.sin_family = AF_INET, .sin_port = htons(port)};
    if (inet_pton(AF_INET, ip, &agent.sin_addr) != 1 || (agent_fd = socket(AF_INET, SOCK_DGRAM, 0)) < 0 ||
        !(log_f = fopen(lp, "w"))) {
      perror("agent/log");
      return 1;
    }
    fprintf(log_f, "seq,updates,t_send,t_ack\n");
    const char *ul = arg(argc, argv, "ulog", NULL);
    if (ul && (ulog_f = fopen(ul, "w"))) fprintf(ulog_f, "t_send,sport,op,band,gen\n");
    memset(last_band, -1, sizeof last_band);
  }
  struct sigaction sa = {.sa_handler = on_signal};
  sigaction(SIGTERM, &sa, NULL);
  sigaction(SIGINT, &sa, NULL);

  shm_unlink(SHM_NAME);
  int fd = shm_open(SHM_NAME, O_CREAT | O_EXCL | O_RDWR, 0600);
  if (fd < 0 || ftruncate(fd, sizeof(struct shm)) < 0) {
    perror("shm");
    return 1;
  }
  struct shm *s = mmap(NULL, sizeof *s, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  close(fd);
  for (int i = 0; i < NBANDS - 1; i++) s->thr[i] = -INFINITY;

  while (!stop && __atomic_load_n(&s->ready, __ATOMIC_ACQUIRE) < (uint32_t)njobs) usleep(1000);
  start = now_ns() + 100000000ull;
  __atomic_store_n(&s->start_ns, start, __ATOMIC_RELEASE);

  int tfd = timerfd_create(CLOCK_MONOTONIC, 0);
  uint64_t first = start + epoch_ns;
  struct itimerspec its = {.it_interval = {epoch_ns / 1000000000ull, epoch_ns % 1000000000ull},
                           .it_value = {first / 1000000000ull, first % 1000000000ull}};
  timerfd_settime(tfd, TFD_TIMER_ABSTIME, &its, NULL);

  static double keys[MAXJOBS * MAXOPS];
  long epochs = 0, total = 0;
  while (!stop) {
    uint64_t x;
    if (read(tfd, &x, sizeof x) < 0) continue;
    int n = 0;
    double rem = 0;
    for (int j = 0; j < njobs; j++)
      for (int i = 0; i < MAXOPS; i++)
        if (__atomic_load_n(&s->slot[j][i].active, __ATOMIC_ACQUIRE)) {
          keys[n++] = s->slot[j][i].key;
          rem += s->slot[j][i].remaining;
        }
    epochs++;
    total += n;
    qsort(keys, n, sizeof *keys, desc);
    __atomic_add_fetch(&s->seq, 1, __ATOMIC_ACQ_REL);
    if (n) s->p_bar = rem / n / B;
    /* The op at rank r (0 = highest key) gets band_of_rank(r, n). Cut point b sits halfway between
     * the last op in bands <= b and the first op above b; -inf if there is none, so a lone op (or
     * no op) gets band 0. */
    for (int b = 0, r = 1; b < NBANDS - 1; b++) {
      while (r < n && band_of_rank(r, n) <= b) r++;
      s->thr[b] = r < n ? (keys[r - 1] + keys[r]) / 2 : -INFINITY;
    }
    __atomic_add_fetch(&s->seq, 1, __ATOMIC_RELEASE);
    if (agent_fd >= 0) push_updates(s, njobs);
  }
  fprintf(stderr, "controller: %ld epochs, %.1f active ops per epoch on average\n", epochs,
          epochs ? (double)total / epochs : 0.0);
  if (agent_fd >= 0) {
    usleep(50000);
    drain_acks();
    fclose(log_f);
    if (ulog_f) fclose(ulog_f);
    fprintf(stderr, "controller: %u update datagrams, %llu updates\n", seq, (unsigned long long)gen);
  }
  shm_unlink(SHM_NAME);
  return 0;
}
