/*
 * Rime OS :: the boot file system.
 *
 * The loader places an archive right behind the kernel: a header, a table of
 * names and extents, then the file contents (tools: build.py make_initrd).
 * It is read-only and stays where it was loaded, so a file is nothing more
 * than a pointer and a length. There is no disk driver in this kernel.
 */
#include "kernel.h"
#include "boot.h"
#include "fs.h"
#include "mm.h"

struct rimefs_hdr {
    char magic[8];              /* "RIMEFS1\0" */
    u32  count;
    u32  rsv;
};

struct rimefs_ent {
    char name[48];
    u64  off;
    u64  size;
};

static const u8 *fs_base;
static u64 fs_size;
static const struct rimefs_ent *fs_ents;
static u32 fs_count;

void ramfs_init(void)
{
    if (boot.initrd_size < sizeof(struct rimefs_hdr))
        return;
    const struct rimefs_hdr *h = phys_to_virt(boot.initrd_phys);
    if (memcmp(h->magic, "RIMEFS1", 8) != 0) {
        klog("ramfs: no file system in the initrd\n");
        return;
    }
    u64 table_end = sizeof *h + (u64)h->count * sizeof(struct rimefs_ent);
    if (table_end > boot.initrd_size) {
        klog("ramfs: truncated directory\n");
        return;
    }
    fs_base = (const u8 *)h;
    fs_size = boot.initrd_size;
    fs_ents = (const struct rimefs_ent *)(h + 1);
    fs_count = h->count;
    klog("ramfs: %u files, %llu KiB\n", fs_count, fs_size / 1024);
}

static const struct rimefs_ent *lookup(const char *name)
{
    while (*name == '/')
        name++;
    for (u32 i = 0; i < fs_count; i++) {
        const struct rimefs_ent *e = &fs_ents[i];
        if (strncmp(e->name, name, sizeof e->name) == 0 && e->off <= fs_size &&
            e->size <= fs_size - e->off)
            return e;
    }
    return NULL;
}

static void file_destroy(struct kobj *o)
{
    kfree(container_of(o, struct file, obj));
}

int ramfs_open(const char *name, struct file **out)
{
    const struct rimefs_ent *e = lookup(name);
    if (!e)
        return -E_NOENT;
    struct file *f = kzalloc(sizeof *f);
    if (!f)
        return -E_NOMEM;
    kobj_init(&f->obj, CAP_T_FILE, file_destroy);
    f->data = fs_base + e->off;
    f->size = e->size;
    strlcpy(f->name, e->name, sizeof f->name);
    *out = f;
    return 0;
}

int ramfs_readdir(u32 index, struct rime_dirent *out)
{
    if (index >= fs_count)
        return -E_NOENT;
    memset(out, 0, sizeof *out);
    strlcpy(out->name, fs_ents[index].name, sizeof out->name);
    out->size = fs_ents[index].size;
    return 0;
}
