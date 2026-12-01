/* Mount a CIRCUITPY drive image with the FatFs code CircuitPython itself runs (the fork's lib/oofatfs), the way
   supervisor/shared/filesystem.c does: f_mount on the whole device, no partition. Then list every file with its
   size and copy it out, so the caller can compare bytes. It never formats and never writes the image.

   Build and run (needs the fork checkout, see firmware/cpfork/README.md):
     cc -O1 -I firmware/cpfork/fatfs_check -I $CP/lib/oofatfs -DFFCONF_H='"ffconf.h"' \
        firmware/cpfork/fatfs_check/fatfs_check.c $CP/lib/oofatfs/ff.c $CP/lib/oofatfs/ffunicode.c -o fatfs_check
     ./fatfs_check drive.img <flash-bytes-after-drive-start> out-folder
   The second number is the size of the block device CircuitPython would report: (flash size - drive start).
   Give a 16 MiB chip's number too, to check the image still mounts on a bigger flash. Exit 0 only if f_mount
   returned FR_OK and every file read back. */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include "ff.h"
#include "diskio.h"

static unsigned char *disk;
static DWORD disk_sectors;
static int writes;

DRESULT disk_read(void *drv, BYTE *buff, DWORD sector, UINT count) {
    (void)drv;
    if (sector > disk_sectors || count > disk_sectors - sector) return RES_PARERR;
    memcpy(buff, disk + (size_t)sector * 512, (size_t)count * 512);
    return RES_OK;
}
DRESULT disk_write(void *drv, const BYTE *buff, DWORD sector, UINT count) {
    (void)drv; (void)buff; (void)sector; (void)count;
    writes++;
    return RES_WRPRT;
}
DRESULT disk_ioctl(void *drv, BYTE cmd, void *buff) {
    (void)drv;
    switch (cmd) {
        case CTRL_SYNC: return RES_OK;
        case GET_SECTOR_COUNT: *(DWORD *)buff = disk_sectors; return RES_OK;
        case GET_SECTOR_SIZE: *(WORD *)buff = 512; return RES_OK;
        case GET_BLOCK_SIZE: *(DWORD *)buff = 1; return RES_OK;
        case IOCTL_INIT: case IOCTL_STATUS: *(DSTATUS *)buff = 0; return RES_OK;
        default: return RES_PARERR;
    }
}
DWORD get_fattime(void) { return 0; }

static FATFS fs;
static int files;

static int walk(const char *path, const char *out) {
    FF_DIR dir;
    FILINFO info;
    if (f_opendir(&fs, &dir, path) != FR_OK) { printf("cannot open folder %s\n", path); return 1; }
    for (;;) {
        if (f_readdir(&dir, &info) != FR_OK) { printf("cannot read folder %s\n", path); return 1; }
        if (!info.fname[0]) break;
        char inner[512], local[1024];
        int inner_len = snprintf(inner, sizeof inner, "%s/%s", strcmp(path, "/") ? path : "", info.fname);
        int local_len = snprintf(local, sizeof local, "%s%s", out, inner);
        if (inner_len < 0 || (size_t)inner_len >= sizeof inner || local_len < 0 || (size_t)local_len >= sizeof local) {
            fprintf(stderr, "output path is too long in %s\n", path);
            return 1;
        }
        if (info.fattrib & AM_DIR) {
            mkdir(local, 0755);
            if (walk(inner, out)) return 1;
            continue;
        }
        FIL f;
        static unsigned char buf[65536];
        UINT got;
        if (f_open(&fs, &f, inner, FA_READ) != FR_OK) { printf("cannot open %s\n", inner); return 1; }
        FILE *o = fopen(local, "wb");
        if (!o) { perror(local); return 1; }
        unsigned long total = 0;
        do {
            if (f_read(&f, buf, sizeof buf, &got) != FR_OK) {
                fprintf(stderr, "cannot read %s\n", inner);
                fclose(o);
                return 1;
            }
            if (fwrite(buf, 1, got, o) != got) { perror(local); fclose(o); return 1; }
            total += got;
        } while (got);
        if (fclose(o) != 0) { perror(local); return 1; }
        f_close(&f);
        if (total != info.fsize) { printf("%s: read %lu of %lu bytes\n", inner, total, (unsigned long)info.fsize); return 1; }
        printf("F %s %lu\n", inner, total);
        files++;
    }
    f_closedir(&dir);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 4) { fprintf(stderr, "usage: %s image device-bytes out-folder\n", argv[0]); return 2; }
    FILE *in = fopen(argv[1], "rb");
    if (!in) { perror(argv[1]); return 2; }
    char *end;
    errno = 0;
    unsigned long device_size = strtoul(argv[2], &end, 10);
    if (errno || argv[2][0] < '0' || argv[2][0] > '9' || *end || !device_size ||
        device_size > UINT32_MAX || device_size % 512 != 0) {
        fprintf(stderr, "device size must be a positive whole number of 512-byte sectors\n");
        return 2;
    }
    if (fseek(in, 0, SEEK_END) != 0) { perror(argv[1]); return 2; }
    long size = ftell(in);
    if (size <= 0 || (unsigned long)size > device_size || size % 512 != 0) {
        fprintf(stderr, "image must contain whole 512-byte sectors and fit on the device\n");
        return 2;
    }
    if (fseek(in, 0, SEEK_SET) != 0) { perror(argv[1]); return 2; }
    disk_sectors = (DWORD)(device_size / 512);
    disk = malloc(device_size);
    if (!disk) { perror("allocate drive image"); return 2; }
    memset(disk + size, 0xFF, device_size - (size_t)size);
    if (fread(disk, 1, size, in) != (size_t)size) { perror("read"); return 2; }
    fclose(in);
    fs.drv = 0;
    FRESULT res = f_mount(&fs);
    printf("f_mount: %d (%s)\n", res, res == FR_OK ? "FR_OK, mounts as it is" :
           res == FR_NO_FILESYSTEM ? "FR_NO_FILESYSTEM, CircuitPython would format it" : "error");
    if (res != FR_OK) return 1;
    TCHAR label[24];
    DWORD vsn, free_clusters;
    f_getlabel(&fs, label, &vsn);
    f_getfree(&fs, &free_clusters);
    printf("type FAT%s, label %s, %lu free clusters of %lu, %u sectors per cluster\n",
           fs.fs_type == FS_FAT12 ? "12" : fs.fs_type == FS_FAT16 ? "16" : fs.fs_type == FS_FAT32 ? "32" : "ex",
           label, (unsigned long)free_clusters, (unsigned long)(fs.n_fatent - 2), fs.csize);
    mkdir(argv[3], 0755);
    if (walk("/", argv[3])) return 1;
    printf("%d files read, %d writes attempted\n", files, writes);
    return writes ? 1 : 0;
}
