CC = gcc
CFLAGS = -O2 -Wall -Wextra -std=gnu11
BIN = bin/receiver bin/worker bin/controller bin/tos_probe bin/agent

all: $(BIN)

bin/worker: worker.c bands.c bands.h common.h
	@mkdir -p bin
	$(CC) $(CFLAGS) -o $@ worker.c bands.c -lm -lrt

bin/controller: controller.c bands.c bands.h common.h
	@mkdir -p bin
	$(CC) $(CFLAGS) -o $@ controller.c bands.c -lm -lrt

bin/%: %.c common.h
	@mkdir -p bin
	$(CC) $(CFLAGS) -o $@ $< -lm -lrt

clean:
	rm -rf bin

.PHONY: all clean
