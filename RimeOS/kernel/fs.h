/*
 * Rime OS :: boot file system.
 */
#ifndef RIME_FS_H
#define RIME_FS_H

#include "kernel.h"
#include "cap.h"

struct file {
    struct kobj obj;            /* CAP_T_FILE */
    const u8 *data;
    u64 size;
    char name[48];
};

void ramfs_init(void);
int  ramfs_open(const char *name, struct file **out);
int  ramfs_readdir(u32 index, struct rime_dirent *out);

#endif
