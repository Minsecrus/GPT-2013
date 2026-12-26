/*
 * Rime OS :: string and formatting routines shared by kernel and user space.
 */
#ifndef RIME_LIB_H
#define RIME_LIB_H

#include <rime/types.h>

void *memcpy(void *dst, const void *src, usize n);
void *memmove(void *dst, const void *src, usize n);
void *memset(void *dst, int c, usize n);
int   memcmp(const void *a, const void *b, usize n);
usize strlen(const char *s);
usize strnlen(const char *s, usize max);
int   strcmp(const char *a, const char *b);
int   strncmp(const char *a, const char *b, usize n);
usize strlcpy(char *dst, const char *src, usize size);
char *strchr(const char *s, int c);
int   vsnprintf(char *buf, usize size, const char *fmt, va_list ap);
int   snprintf(char *buf, usize size, const char *fmt, ...) PRINTF_LIKE(3, 4);
u64   strtou64(const char *s, const char **end, int base);
u32   parse_ipv4(const char *s, const char **end);      /* network byte order, 0 on error */

#endif
