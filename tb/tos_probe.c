/* Does setsockopt(IP_TOS) re-mark data already queued in the socket, and retransmissions?
 * Usage: tos_probe <dst> <port> <tos_a> <tos_b> <toggle_ms> <total_bytes>
 * Sends one op (receiver protocol) as fast as the socket accepts, and switches
 * the TOS between tos_a and tos_b every toggle_ms. Prints one line per switch:
 * CLOCK_REALTIME, the new TOS, and the stream offset written so far and still
 * unsent (SIOCOUTQNSD). Comparing a send-side capture against these lines tells
 * whether a packet carries the TOS current when it was sent or when it was written. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/sockios.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#include "common.h"

static void log_switch(int fd, int tos, uint64_t off) {
  struct timespec ts;
  int unsent = 0;
  clock_gettime(CLOCK_REALTIME, &ts);
  ioctl(fd, SIOCOUTQNSD, &unsent);
  printf("%ld.%09ld tos=%d written=%llu unsent=%d\n", (long)ts.tv_sec, ts.tv_nsec, tos,
         (unsigned long long)off, unsent);
}

int main(int argc, char **argv) {
  if (argc != 7) {
    fprintf(stderr, "usage: %s <dst> <port> <tos_a> <tos_b> <toggle_ms> <total_bytes>\n", argv[0]);
    return 1;
  }
  int tos[2] = {atoi(argv[3]), atoi(argv[4])}, cur = 0, one = 1;
  uint64_t toggle_ns = strtoull(argv[5], NULL, 10) * 1000000ull, total = strtoull(argv[6], NULL, 10);
  struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(atoi(argv[2]))};
  inet_pton(AF_INET, argv[1], &a.sin_addr);
  int fd = socket(AF_INET, SOCK_STREAM, 0);
  setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
  setsockopt(fd, IPPROTO_IP, IP_TOS, &tos[0], sizeof(int));
  if (connect(fd, (struct sockaddr *)&a, sizeof a) < 0) {
    perror("connect");
    return 1;
  }
  struct hdr h = {1, total};
  if (write(fd, &h, sizeof h) != sizeof h) return 1;
  fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
  log_switch(fd, tos[0], HDR_BYTES);

  static char zeros[CHUNK];
  uint64_t sent = 0, next = now_ns() + toggle_ns;
  while (sent < total) {
    if (now_ns() >= next) {
      cur ^= 1;
      setsockopt(fd, IPPROTO_IP, IP_TOS, &tos[cur], sizeof(int));
      log_switch(fd, tos[cur], HDR_BYTES + sent);
      next += toggle_ns;
    }
    ssize_t w = write(fd, zeros, total - sent < CHUNK ? total - sent : CHUNK);
    if (w > 0) {
      sent += w;
    } else if (errno == EAGAIN) {
      struct pollfd p = {fd, POLLOUT, 0};
      poll(&p, 1, 1);
    } else {
      perror("write");
      return 1;
    }
  }
  fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) & ~O_NONBLOCK);
  uint64_t ack;
  if (read(fd, &ack, sizeof ack) != sizeof ack) return 1;
  log_switch(fd, tos[cur], HDR_BYTES + sent);
  return 0;
}
