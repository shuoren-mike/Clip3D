/*
 * stream_bench: Memory bandwidth benchmark (STREAM-like triad)
 *
 * Memory-bound workload: a[i] = b[i] + scalar * c[i]
 * Working set ≈ 3 * N * sizeof(double) bytes.
 *   N=32768  → 768 KB   N=131072 → 3 MB   N=524288 → 12 MB
 *
 * Usage: ./STREAM -pP -nN [-iI]
 *   -p P : number of threads (default 1)
 *   -n N : array length (default 131072)
 *   -i I : iterations (default 20)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

static long N = 131072;
static int num_threads = 1;
static int iterations = 20;
static double *a, *b, *c;
static double scalar = 3.0;

typedef struct { long start, end; } work_t;

static void do_work(work_t *w) {
    for (int iter = 0; iter < iterations; iter++) {
        for (long i = w->start; i < w->end; i++)
            a[i] = b[i] + scalar * c[i];
        for (long i = w->start; i < w->end; i++)
            b[i] = a[i];
    }
}

static void *thread_func(void *arg) {
    do_work((work_t *)arg);
    return NULL;
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (strncmp(argv[i], "-p", 2) == 0) num_threads = atoi(argv[i] + 2);
        if (strncmp(argv[i], "-n", 2) == 0) N = atol(argv[i] + 2);
        if (strncmp(argv[i], "-i", 2) == 0) iterations = atoi(argv[i] + 2);
    }
    printf("STREAM: N=%ld, threads=%d, iters=%d, working_set=%.1fKB\n",
           N, num_threads, iterations, 3.0 * N * 8 / 1024.0);

    a = (double *)malloc(N * sizeof(double));
    b = (double *)malloc(N * sizeof(double));
    c = (double *)malloc(N * sizeof(double));
    for (long i = 0; i < N; i++) { a[i] = 0; b[i] = 1; c[i] = 2; }

    work_t *work = (work_t *)malloc(num_threads * sizeof(work_t));
    pthread_t *thr = (pthread_t *)malloc(num_threads * sizeof(pthread_t));
    long chunk = N / num_threads;

    for (int t = 0; t < num_threads; t++) {
        work[t].start = t * chunk;
        work[t].end = (t == num_threads - 1) ? N : (t + 1) * chunk;
    }

    for (int t = 1; t < num_threads; t++)
        pthread_create(&thr[t], NULL, thread_func, &work[t]);

    do_work(&work[0]);

    for (int t = 1; t < num_threads; t++)
        pthread_join(thr[t], NULL);

    double checksum = 0;
    for (long i = 0; i < N; i++) checksum += a[i];
    printf("STREAM: done, checksum=%.4f\n", checksum);

    free(a); free(b); free(c); free(work); free(thr);
    return 0;
}
