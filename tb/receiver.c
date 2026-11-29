/* Sink on recv0. Each connection carries a sequence of pieces: a 16-byte header
 * {op_id, bytes}, then the payload. After the full payload it replies with the
 * 8-byte op_id as the ack. Usage: receiver <ip> <port> [window_clamp_bytes]
 * A window clamp caps each connection's receive window (TCP_WINDOW_CLAMP). */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <unistd.h>

#include "common.h"

struct rconn {
  int fd, hgot;
  uint8_t hdr[HDR_BYTES];
  uint64_t op_id, left;
};

static char buf[1 << 20];

static void die(const char *what) {
  perror(what);
  exit(1);
}

static void send_ack(struct rconn *c) {
  if (write(c->fd, &c->op_id, ACK_BYTES) != ACK_BYTES) die("ack write");
  c->hgot = 0;
}

/* Returns 0 when the connection should be closed. */
static int on_read(struct rconn *c) {
  for (;;) {
    ssize_t r;
    if (c->hgot < HDR_BYTES) {
      r = read(c->fd, c->hdr + c->hgot, HDR_BYTES - c->hgot);
      if (r > 0 && (c->hgot += r) == HDR_BYTES) {
        memcpy(&c->op_id, c->hdr, 8);
        memcpy(&c->left, c->hdr + 8, 8);
        if (!c->left) send_ack(c);
      }
    } else {
      r = read(c->fd, buf, c->left < sizeof buf ? c->left : sizeof buf);
      if (r > 0 && (c->left -= r) == 0) send_ack(c);
    }
    if (r == 0) return 0;
    if (r < 0) return errno == EAGAIN ? 1 : 0;
  }
}

int main(int argc, char **argv) {
  if (argc != 3 && argc != 4) {
    fprintf(stderr, "usage: %s <ip> <port> [window_clamp_bytes]\n", argv[0]);
    return 1;
  }
  int one = 1, clamp = argc == 4 ? atoi(argv[3]) : 0;
  int ls = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
  struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(atoi(argv[2]))};
  if (inet_pton(AF_INET, argv[1], &a.sin_addr) != 1) die("bad ip");
  setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
  if (clamp > 0) setsockopt(ls, IPPROTO_TCP, TCP_WINDOW_CLAMP, &clamp, sizeof clamp);
  if (bind(ls, (struct sockaddr *)&a, sizeof a) < 0 || listen(ls, 1024) < 0) die("bind/listen");

  int ep = epoll_create1(0);
  struct epoll_event ev = {.events = EPOLLIN, .data.ptr = NULL};
  epoll_ctl(ep, EPOLL_CTL_ADD, ls, &ev);
  struct epoll_event evs[64];
  for (;;) {
    int n = epoll_wait(ep, evs, 64, -1);
    if (n < 0 && errno != EINTR) die("epoll_wait");
    for (int i = 0; i < n; i++) {
      struct rconn *c = evs[i].data.ptr;
      if (!c) {
        int fd;
        while ((fd = accept4(ls, NULL, NULL, SOCK_NONBLOCK)) >= 0) {
          setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
          if (clamp > 0) setsockopt(fd, IPPROTO_TCP, TCP_WINDOW_CLAMP, &clamp, sizeof clamp);
          c = calloc(1, sizeof *c);
          c->fd = fd;
          struct epoll_event e = {.events = EPOLLIN, .data.ptr = c};
          epoll_ctl(ep, EPOLL_CTL_ADD, fd, &e);
        }
        continue;
      }
      if (!on_read(c)) {
        close(c->fd);
        free(c);
      }
    }
  }
}
