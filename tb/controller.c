/* Band controller on send0. Usage: controller <njobs> <B bytes/s>
 * Creates the shared-memory table, starts all workers together once njobs have
 * connected, then every 10 ms reads all active ops' rank keys and publishes
 * p_bar (mean remaining service) and 7 octile cut points. Across hosts this
 * would be a network controller; shared memory works because all workers run
 * on one host. Runs until SIGTERM/SIGINT. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/timerfd.h>
#include <unistd.h>

#include "common.h"

#define EPOCH_NS 10000000ull

static volatile sig_atomic_t stop;
static void on_signal(int sig) { (void)sig; stop = 1; }

static int desc(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x < y) - (x > y);
}

int main(int argc, char **argv) {
  if (argc != 3) {
    fprintf(stderr, "usage: %s <njobs> <B bytes/s>\n", argv[0]);
    return 1;
  }
  int njobs = atoi(argv[1]);
  double B = atof(argv[2]);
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
  uint64_t start = now_ns() + 100000000ull;
  __atomic_store_n(&s->start_ns, start, __ATOMIC_RELEASE);

  int tfd = timerfd_create(CLOCK_MONOTONIC, 0);
  uint64_t first = start + EPOCH_NS;
  struct itimerspec its = {.it_interval = {0, EPOCH_NS}, .it_value = {first / 1000000000ull, first % 1000000000ull}};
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
    /* Octile bands: the op at rank r (0 = highest key) gets band r*8/n. Cut point b sits halfway
     * between the last op in bands <= b and the first op above b; -inf if there is none, so a
     * lone op (or no op) gets band 0. */
    for (int b = 0, r = 1; b < NBANDS - 1; b++) {
      while (r < n && r * NBANDS / n <= b) r++;
      s->thr[b] = r < n ? (keys[r - 1] + keys[r]) / 2 : -INFINITY;
    }
    __atomic_add_fetch(&s->seq, 1, __ATOMIC_RELEASE);
  }
  fprintf(stderr, "controller: %ld epochs, %.1f active ops per epoch on average\n", epochs,
          epochs ? (double)total / epochs : 0.0);
  shm_unlink(SHM_NAME);
  return 0;
}
