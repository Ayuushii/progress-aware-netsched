/* Router agent (Phase Q): receives band updates from the controller over the control network
 * and writes them into sch_atcq through /proc/atcq_ctl. Needs root (the proc file is 0200).
 * Usage: agent <bind_ip> <port> <allowed_src_ip> <log.csv>
 * A datagram is "seq <n>\n" followed by update lines; it is written to the module in one write,
 * so the module applies the whole batch under one qdisc lock, then acked with "ack <n>".
 * Datagrams from any other source are ignored. log.csv: seq, bytes, then receive, write-accepted
 * and ack-sent times on this host's CLOCK_MONOTONIC (s). Runs until SIGTERM/SIGINT. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#include "common.h"

static volatile sig_atomic_t stop;
static void on_signal(int sig) { (void)sig; stop = 1; }

int main(int argc, char **argv) {
  if (argc != 5) {
    fprintf(stderr, "usage: %s <bind_ip> <port> <allowed_src_ip> <log.csv>\n", argv[0]);
    return 1;
  }
  struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(atoi(argv[2]))};
  struct in_addr allowed;
  if (inet_pton(AF_INET, argv[1], &a.sin_addr) != 1 || inet_pton(AF_INET, argv[3], &allowed) != 1) {
    fprintf(stderr, "bad ip\n");
    return 1;
  }
  int us = socket(AF_INET, SOCK_DGRAM, 0), ctl = open("/proc/atcq_ctl", O_WRONLY);
  FILE *log_f = fopen(argv[4], "w");
  if (us < 0 || bind(us, (struct sockaddr *)&a, sizeof a) < 0 || ctl < 0 || !log_f) {
    perror("agent setup");
    return 1;
  }
  struct sigaction sa = {.sa_handler = on_signal};
  sigaction(SIGTERM, &sa, NULL);
  sigaction(SIGINT, &sa, NULL);
  fprintf(log_f, "seq,bytes,t_recv,t_written,t_ack\n");
  static char buf[16384];
  while (!stop) {
    struct sockaddr_in from;
    socklen_t fl = sizeof from;
    ssize_t n = recvfrom(us, buf, sizeof buf - 1, 0, (struct sockaddr *)&from, &fl);
    if (n <= 0) continue;
    uint64_t t_recv = now_ns();
    if (from.sin_addr.s_addr != allowed.s_addr) continue;
    buf[n] = 0;
    unsigned seq;
    char *body = strchr(buf, '\n');
    if (sscanf(buf, "seq %u", &seq) != 1 || !body) continue;
    body++;
    if (write(ctl, body, buf + n - body) < 0) perror("write /proc/atcq_ctl");
    uint64_t t_written = now_ns();
    char ack[32];
    int al = snprintf(ack, sizeof ack, "ack %u", seq);
    sendto(us, ack, al, 0, (struct sockaddr *)&from, fl);
    fprintf(log_f, "%u,%zd,%.9f,%.9f,%.9f\n", seq, n, t_recv / 1e9, t_written / 1e9, now_ns() / 1e9);
  }
  fclose(log_f);
  return 0;
}
