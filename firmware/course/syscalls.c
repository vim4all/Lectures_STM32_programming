/* Мінімальні системні виклики newlib: printf() іде в __io_putchar(), malloc() бере пам'ять після .bss. */
#include <errno.h>
#include <stddef.h>
#include <sys/stat.h>

__attribute__((weak)) int __io_putchar(int ch) { return ch; }

int _write(int fd, char *p, int n)
{
    (void)fd;
    for (int i = 0; i < n; i++) __io_putchar(p[i]);
    return n;
}

void *_sbrk(ptrdiff_t incr)
{
    extern char _end, _estack, _Min_Stack_Size;
    static char *brk;
    char *prev, *limit = (char *)((size_t)&_estack - (size_t)&_Min_Stack_Size);

    if (!brk) brk = &_end;
    if (brk + incr > limit) { errno = ENOMEM; return (void *)-1; }
    prev = brk;
    brk += incr;
    return prev;
}

int _close(int fd) { (void)fd; return -1; }
int _fstat(int fd, struct stat *st) { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _isatty(int fd) { (void)fd; return 1; }
int _lseek(int fd, int p, int w) { (void)fd; (void)p; (void)w; return 0; }
int _read(int fd, char *p, int n) { (void)fd; (void)p; (void)n; return 0; }
int _getpid(void) { return 1; }
int _kill(int pid, int sig) { (void)pid; (void)sig; errno = EINVAL; return -1; }
void _exit(int code) { (void)code; while (1) { } }
