/*
 * matmul_bench: Dense matrix multiply C = A * B
 *
 * Compute-intensive workload with tunable L2 footprint.
 * Working set ≈ 3 * N * N * sizeof(double) bytes.
 *   N=128  →  384 KB   N=256  → 1.5 MB   N=512  → 6 MB
 *
 * Usage: ./MATMUL -pP -nN
 *   -p P : number of threads (default 1)
 *   -n N : matrix dimension (default 256)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

static int N = 256;
static int num_threads = 1;
static double *A, *B, *C;

typedef struct { int row_start, row_end; } work_t;

static void do_work(work_t *w) {
    for (int i = w->row_start; i < w->row_end; i++)
        for (int j = 0; j < N; j++) {
            double sum = 0.0;
            for (int k = 0; k < N; k++)
                sum += A[i * N + k] * B[k * N + j];
            C[i * N + j] = sum;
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
    }
    printf("MATMUL: N=%d, threads=%d, working_set=%.1fKB\n",
           N, num_threads, 3.0 * N * N * 8 / 1024.0);

    A = (double *)malloc(N * N * sizeof(double));
    B = (double *)malloc(N * N * sizeof(double));
    C = (double *)calloc(N * N, sizeof(double));
    for (int i = 0; i < N * N; i++) {
        A[i] = (double)(i % 97) / 97.0;
        B[i] = (double)(i % 53) / 53.0;
    }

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

    double checksum = 0;
    for (int i = 0; i < N * N; i++) checksum += C[i];
    printf("MATMUL: done, checksum=%.4f\n", checksum);

    free(A); free(B); free(C); free(work); free(thr);
    return 0;
}
