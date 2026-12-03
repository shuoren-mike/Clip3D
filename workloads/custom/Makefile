# Built as in the evaluation: -O2, dynamically linked (do not add -static).
CC ?= gcc
CFLAGS ?= -O2 -pthread
BINS = MATMUL STENCIL STREAM

all: $(BINS)

MATMUL: matmul_bench.c
	$(CC) $(CFLAGS) -o $@ $<

STENCIL: stencil_bench.c
	$(CC) $(CFLAGS) -o $@ $<

STREAM: stream_bench.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f $(BINS)

.PHONY: all clean
