/* Host build of the fork's lib/oofatfs with the FatFs options a CircuitPython full build uses
   (py/circuitpy_mpconfig.h). Only for fatfs_check.c. */
#pragma once
#define MICROPY_FATFS_ENABLE_LFN      (1)
#define MICROPY_FATFS_LFN_CODE_PAGE   437
#define MICROPY_FATFS_USE_LABEL       (1)
#define MICROPY_FATFS_RPATH           (2)
#define MICROPY_FATFS_MULTI_PARTITION (1)
#define MICROPY_FATFS_LFN_UNICODE     2
#define MICROPY_FATFS_EXFAT           (1)
#define MICROPY_FATFS_MKFS_FAT32      (1)
#define MICROPY_FATFS_NORTC           (0)
#define MICROPY_FATFS_WINDOW_ALIGNMENT 64
#define MP_FALLTHROUGH __attribute__((fallthrough));
