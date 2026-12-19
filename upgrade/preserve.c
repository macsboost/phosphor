// Browser migration helper. The only writable volume is a private copy of
// the new release. There is no format, delete, or arbitrary path write API.
#include "lfs.h"

#define BLOCK 4096
#define COUNT 512
#define SIZE (BLOCK * COUNT)
#define SHOW "show.pfp"
#define EXPORT(name) __attribute__((export_name(#name)))

static uint8_t disk[SIZE], data[SIZE];
static uint8_t rbuf[128], pbuf[128], look[32], fbuf[128];
static lfs_t fs;
static bool writable;
static unsigned operations;

static bool valid(lfs_block_t block, lfs_off_t off, lfs_size_t n) {
    // Bound the work on malformed directory chains.
    return ++operations <= 1000000 && block < COUNT && off < BLOCK && n <= BLOCK-off;
}
static int readblock(const struct lfs_config *c, lfs_block_t b, lfs_off_t off,
        void *out, lfs_size_t n) {
    if (!valid(b, off, n)) return LFS_ERR_IO;
    memcpy(out, disk + b*BLOCK + off, n);
    return 0;
}
static int program(const struct lfs_config *c, lfs_block_t b, lfs_off_t off,
        const void *in, lfs_size_t n) {
    if (!writable || !valid(b, off, n)) return LFS_ERR_IO;
    memcpy(disk + b*BLOCK + off, in, n);
    return 0;
}
static int erase(const struct lfs_config *c, lfs_block_t b) {
    if (!writable || !valid(b, 0, BLOCK)) return LFS_ERR_IO;
    memset(disk + b*BLOCK, 0xff, BLOCK);
    return 0;
}
static int sync_disk(const struct lfs_config *c) { return 0; }
static const struct lfs_config cfg = {
    .read=readblock, .prog=program, .erase=erase, .sync=sync_disk,
    .block_size=BLOCK, .block_count=COUNT, .block_cycles=100,
    .read_size=32, .prog_size=32, .cache_size=128, .lookahead_size=32,
    .read_buffer=rbuf, .prog_buffer=pbuf, .lookahead_buffer=look,
    .disk_version=0x00020001
};
static const struct lfs_file_config filecfg = {.buffer=fbuf};

EXPORT(volume) uint8_t *volume(void) { return disk; }
EXPORT(contents) uint8_t *contents(void) { return data; }

static int readfile(const char *name, size_t n) {
    lfs_file_t file;
    if (n == 0 || n > SIZE ||
            lfs_file_opencfg(&fs, &file, name, LFS_O_RDONLY, &filecfg) < 0) return -1;
    int bytes = lfs_file_read(&fs, &file, data, n);
    return lfs_file_close(&fs, &file) < 0 || bytes != n ? -1 : bytes;
}

// CRCs of the legacy files in published 1.0.0, 1.1.0 and 1.2.0 images.
// Both boards have identical VFS contents. This guard keeps unexpected user
// files (including modified modules) from silently disappearing.
static const struct {
    const char *name;
    uint32_t crc[3];
} legacy[] = {
    {"main.py",       {0x2c29801a,0x2c29801a,0x2c29801a}},
    {"index.html.gz", {0xd929a5a8,0x6b498aa7,0x6931704a}},
    {"phosphor.mpy",  {0x2a29f603,0x463c7c61,0x149c6489}},
    {"player.mpy",    {0,0x8d2764d2,0x21003753}},
    {"clockface.mpy", {0,0x0cda570a,0x350eb11d}},
    {"ca0.bin",       {0,0,0x9b588dd0}},
    {"ca1.bin",       {0,0,0x95864c78}},
    {"ca2.bin",       {0,0,0x5d1bda8a}},
    {"ca3.bin",       {0,0,0x726e6472}},
    {"feeds.mpy",     {0,0,0x04c0d8a5}},
    {"httpsfeed.mpy", {0,0,0x88db8bf9}},
    {"status.mpy",    {0,0,0xf7d87195}},
    {"ticker.mpy",    {0,0,0xa6fc2b11}}
};

static int inventory(void) {
    struct lfs_info info;
    lfs_dir_t dir;
    int result, version = -1, count = 0, size = 0;
    if (lfs_dir_open(&fs, &dir, "/") < 0) return -1;
    while ((result = lfs_dir_read(&fs, &dir, &info)) > 0) {
        if (!strcmp(info.name, ".") || !strcmp(info.name, "..")) continue;
        if (!strcmp(info.name, "slots.mpy") || !strcmp(info.name, "a")) return -6;
        if (!strcmp(info.name, "show.part")) return -7;
        if (info.type != LFS_TYPE_REG) return -2;
        if (!strcmp(info.name, SHOW)) {
            if (size || !info.size || info.size > SIZE) return -3;
            size = info.size;
            continue;
        }
        unsigned i = 0;
        while (i < sizeof(legacy)/sizeof(legacy[0]) && strcmp(info.name, legacy[i].name)) ++i;
        if (i == sizeof(legacy)/sizeof(legacy[0])) return -2;
        if (readfile(info.name, info.size) < 0) return -1;
        uint32_t crc = ~lfs_crc(0xffffffff, data, info.size);
        if (i != 0 && version < 0) {
            for (int j = 0; j < 3; ++j) {
                if (crc && legacy[i].crc[j] == crc) version = j;
            }
            if (version < 0) return -2;
        }
        if (!crc || legacy[i].crc[i ? version : 0] != crc) return -2;
        ++count;
    }
    if (lfs_dir_close(&fs, &dir) < 0 || result < 0) return -1;
    if (version < 0 || count != (version == 0 ? 3 : version == 1 ? 5 : 13)) return -2;
    if (!size) return 0;
    if (version == 0 || size < 14 || readfile(SHOW, size) < 0) return -3;
    uint32_t crc;
    memcpy(&crc, data+size-4, sizeof(crc));
    if (memcmp(data, "PFP1", 4) || crc != ~lfs_crc(0xffffffff, data, size-4)) return -3;
    return size;
}

EXPORT(extract) int extract(void) {
    writable = false;
    operations = 0;
    if (lfs_mount(&fs, &cfg) < 0) return -1;
    int result = inventory();
    return lfs_unmount(&fs) < 0 ? -1 : result;
}

static bool installed(const char *name) {
    struct lfs_info info;
    return lfs_stat(&fs, name, &info) == 0 && info.type == LFS_TYPE_REG && info.size;
}

EXPORT(install) int install(unsigned n) {
    writable = false;
    operations = 0;
    if (n > SIZE || lfs_mount(&fs, &cfg) < 0) return -4;
    struct lfs_info info;
    if (!installed("main.py") || !installed("slots.mpy") ||
            !installed("a/version") || !installed("a/index.html.gz") ||
            !installed("a/player.mpy") || !installed("a/phosphor.mpy") ||
            lfs_stat(&fs, SHOW, &info) != LFS_ERR_NOENT ||
            lfs_stat(&fs, "show.part", &info) != LFS_ERR_NOENT) return -4;
    if (!n) return lfs_unmount(&fs) < 0 ? -4 : 0;

    lfs_file_t file;
    writable = true;
    if (lfs_file_opencfg(&fs, &file, SHOW,
                LFS_O_WRONLY | LFS_O_CREAT | LFS_O_EXCL, &filecfg) < 0) return -5;
    int bytes = lfs_file_write(&fs, &file, data, n);
    if (lfs_file_close(&fs, &file) < 0 || bytes != n || lfs_unmount(&fs) < 0) return -5;
    // Verify the committed file after remount, comparing every byte.
    writable = false;
    if (lfs_mount(&fs, &cfg) < 0 || lfs_stat(&fs, SHOW, &info) < 0 || info.size != n ||
            lfs_file_opencfg(&fs, &file, SHOW, LFS_O_RDONLY, &filecfg) < 0) return -5;
    uint8_t check[1024];
    for (unsigned pos = 0; pos < n; pos += sizeof(check)) {
        unsigned len = n-pos < sizeof(check) ? n-pos : sizeof(check);
        if (lfs_file_read(&fs, &file, check, len) != len || memcmp(data+pos, check, len)) return -5;
    }
    if (lfs_file_close(&fs, &file) < 0 || lfs_unmount(&fs) < 0) return -5;
    return n;
}
