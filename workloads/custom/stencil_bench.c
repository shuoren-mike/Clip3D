/*
 * stencil_bench: 2D 5-point Jacobi stencil
 *
 * Cache-sensitive workload with spatial locality.
 * Working set ≈ 2 * N * N * sizeof(double) bytes.
 *   N=256 → 1 MB   N=512 → 4 MB   N=1024 → 16 MB
 *
 * Usage: ./STENCIL -pP -nN [-iI]
 *   -p P : number of threads (default 1)
 *   -n N : grid dimension (default 512)
 *   -i I : iterations (default 10)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

static int N = 512;
static int num_threads = 1;
static int iterations = 10;
static double *grid_old, *grid_new;

typedef struct { int row_start, row_end; } work_t;

static void do_work(work_t *w) {
    for (int iter = 0; iter < iterations; iter++) {
        double *src = (iter % 2 == 0) ? grid_old : grid_new;
        double *dst = (iter % 2 == 0) ? grid_new : grid_old;

        for (int i = w->row_start; i < w->row_end; i++) {
            if (i == 0 || i == N - 1) {
                for (int j = 0; j < N; j++)
                    dst[i * N + j] = src[i * N + j];
                continue;
            }
            dst[i * N + 0] = src[i * N + 0];
            for (int j = 1; j < N - 1; j++) {
                dst[i * N + j] = 0.25 * (
                    src[(i-1) * N + j] + src[(i+1) * N + j] +
                    src[i * N + (j-1)] + src[i * N + (j+1)]
                );
            }
            dst[i * N + (N-1)] = src[i * N + (N-1)];
        }
    }
}

static void *thread_func(void *arg) {
    do_work((work_t *)arg);
    return NULL;
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (strncmp(argv[i], "-p", 2) == 0) num_threads = atoi(argv[i] + 2);
        if (strncmp(argv[i], "-n", 2) == 0) N = atoi(argv[i] + 2);
        if (strncmp(argv[i], "-i", 2) == 0) iterations = atoi(argv[i] + 2);
    }
    printf("STENCIL: N=%d, threads=%d, iters=%d, working_set=%.1fKB\n",
           N, num_threads, iterations, 2.0 * N * N * 8 / 1024.0);

    grid_old = (double *)calloc(N * N, sizeof(double));
    grid_new = (double *)calloc(N * N, sizeof(double));
    for (int i = N/4; i < 3*N/4; i++)
        for (int j = N/4; j < 3*N/4; j++)
            grid_old[i * N + j] = 100.0;

    work_t *work = (work_t *)malloc(num_threads * sizeof(work_t));
    pthread_t *thr = (pthread_t *)malloc(num_threads * sizeof(pthread_t));
    int rows_per = N / num_threads;

    for (int t = 0; t < num_threads; t++) {
        work[t].row_start = t * rows_per;
        work[t].row_end = (t == num_threads - 1) ? N : (t + 1) * rows_per;
    }

    for (int t = 1; t < num_threads; t++)
        pthread_create(&thr[t], NULL, thread_func, &work[t]);

    do_work(&work[0]);

    for (int t = 1; t < num_threads; t++)
        pthread_join(thr[t], NULL);

    double *final_grid = (iterations % 2 == 0) ? grid_old : grid_new;
    double checksum = 0;
    for (int i = 0; i < N * N; i++) checksum += final_grid[i];
    printf("STENCIL: done, checksum=%.4f\n", checksum);

    free(grid_old); free(grid_new); free(work); free(thr);
    return 0;
}
