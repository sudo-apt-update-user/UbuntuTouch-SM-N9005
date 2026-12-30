#!/bin/sh
# First-boot runtime firmware extractor for Samsung Galaxy Note 3 LTE (SM-N9005 / hlte)
# Copies Qualcomm ADSP/Modem/Venus and Broadcom BCM4339 Wi-Fi firmware directly from
# the device's own read-only eMMC partitions (apnhlos, modem, system).
# No proprietary vendor firmware is distributed in this repository.
set -eu

STAMP=/var/lib/sm-n9005-firmware-extracted
[ -f "$STAMP" ] && exit 0

mkdir -p /mnt/fw_apn /mnt/fw_sys /lib/firmware/qcom /lib/firmware/brcm

find_part() {
    for target in "$@"; do
        for ue in /sys/block/mmcblk*/mmcblk*p*/uevent; do
            [ -f "$ue" ] || continue
            pname=$(grep '^PARTNAME=' "$ue" | cut -d= -f2)
            if [ "$pname" = "$target" ]; then
                dev=$(grep '^DEVNAME=' "$ue" | cut -d= -f2)
                echo "/dev/$dev"
                return 0
            fi
        done
    done
    return 1
}

copy_qcom_dir() {
    src="$1"
    [ -d "$src" ] || return 0
    for f in "$src"/*; do
        [ -f "$f" ] || continue
        base=$(basename "$f")
        case "$base" in
            adsp.*|mba.*|modem.*|venus.*|cmnlib.*|qseecom.*)
                cp -n "$f" "/lib/firmware/$base" 2>/dev/null || true
                cp -n "$f" "/lib/firmware/qcom/$base" 2>/dev/null || true
                ;;
        esac
    done
}

# 1. apnhlos / modem FAT32 partitions
if [ -d /mnt/firmware/image ] || [ -d /mnt/firmware ]; then
    copy_qcom_dir /mnt/firmware/image
    copy_qcom_dir /mnt/firmware
fi
for pname in apnhlos modem; do
    DEV=$(find_part "$pname" || true)
    if [ -n "${DEV:-}" ] && [ -b "$DEV" ]; then
        if mount -t vfat -o ro "$DEV" /mnt/fw_apn 2>/dev/null; then
            copy_qcom_dir /mnt/fw_apn/image
            copy_qcom_dir /mnt/fw_apn
            umount /mnt/fw_apn 2>/dev/null || true
        fi
    fi
done

# 2. Broadcom BCM4339 Wi-Fi firmware + NVRAM from stock Android system partition (read-only)
SYS_DEV=$(find_part system || true)
if [ -n "${SYS_DEV:-}" ] && [ -b "$SYS_DEV" ]; then
    if mount -t ext4 -o ro,noload "$SYS_DEV" /mnt/fw_sys 2>/dev/null; then
        for fw in /mnt/fw_sys/etc/wifi/bcmdhd_sta.bin /mnt/fw_sys/vendor/firmware/fw_bcmdhd.bin; do
            if [ -f "$fw" ]; then
                cp -n "$fw" /lib/firmware/brcm/brcmfmac4339-sdio.bin 2>/dev/null || true
                cp -n "$fw" /lib/firmware/brcm/brcmfmac4339-sdio.samsung,hlte.bin 2>/dev/null || true
                break
            fi
        done
        for nv in /mnt/fw_sys/etc/wifi/nvram_net.txt /mnt/fw_sys/etc/wifi/nvram_net.txt_murata_b2 /mnt/fw_sys/etc/wifi/nvram_net.txt_semco3rd; do
            if [ -f "$nv" ]; then
                cp -n "$nv" /lib/firmware/brcm/brcmfmac4339-sdio.txt 2>/dev/null || true
                cp -n "$nv" /lib/firmware/brcm/brcmfmac4339-sdio.samsung,hlte.txt 2>/dev/null || true
                break
            fi
        done
        umount /mnt/fw_sys 2>/dev/null || true
    fi
fi

rmdir /mnt/fw_apn /mnt/fw_sys 2>/dev/null || true
touch "$STAMP"
modprobe brcmfmac 2>/dev/null || true
exit 0
