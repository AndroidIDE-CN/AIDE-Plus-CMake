/* Resolve optional libc++/OpenSSL weak imports locally on Android 8. */
#include <errno.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <unistd.h>

int memfd_create(const char *name, unsigned flags) {
    return syscall(SYS_memfd_create, name, flags);
}

int getentropy(void *out, size_t n) {
    if (n > 256) { errno = EIO; return -1; }
    arc4random_buf(out, n);
    return 0;
}
