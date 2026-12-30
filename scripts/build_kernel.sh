#!/usr/bin/env bash
# Build Mainline Linux 6.16 (ARMv7 / armhf) kernel, qcom-msm8974-samsung-hlte.dtb,
# stripped modules, dual-mode armhf busybox initramfs, and prebuilt/boot-bringup-sm-n9005.img.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
KSRC="${ROOT_DIR}/linux"
KOUT="${ROOT_DIR}/out/kbuild"
OUT="${ROOT_DIR}/out"
PREBUILT="${ROOT_DIR}/prebuilt"
JOBS="$(nproc)"

if [ ! -d "${KSRC}" ]; then
    echo "ERROR: ${KSRC} not found. Clone msm8974-mainline/linux (qcom-msm8974-6.16.y) first." >&2
    exit 1
fi

mkdir -p "${KOUT}" "${OUT}/modules_stage" "${OUT}/initramfs_stage" "${PREBUILT}"

if [ ! -f "${KOUT}/.config" ] || [ "${ROOT_DIR}/kernel/configs/sm-n9005-ubuntutouch.fragment" -nt "${KOUT}/.config" ]; then
    echo "=== [1/5] Configuring msm8974_defconfig + SM-N9005 Ubuntu Touch fragment ==="
    make -C "${KSRC}" O="${KOUT}" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- msm8974_defconfig
    KCONFIG_CONFIG="${KOUT}/.config" "${KSRC}/scripts/kconfig/merge_config.sh" -m -O "${KOUT}" \
        "${KOUT}/.config" "${ROOT_DIR}/kernel/configs/sm-n9005-ubuntutouch.fragment"
    make -C "${KSRC}" O="${KOUT}" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- olddefconfig
else
    echo "=== [1/5] Reusing existing ${KOUT}/.config (incremental build) ==="
fi

echo "=== [2/5] Compiling zImage, qcom-msm8974-samsung-hlte.dtb, and modules (-j${JOBS}) ==="
make -C "${KSRC}" O="${KOUT}" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- -j"${JOBS}" \
    zImage dtbs modules

KREL="$(make -s -C "${KSRC}" O="${KOUT}" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- kernelrelease)"
echo "[kernel] Built kernelrelease: ${KREL}"

cp "${KOUT}/arch/arm/boot/zImage" "${OUT}/zImage"
cp "${KOUT}/arch/arm/boot/dts/qcom/qcom-msm8974-samsung-hlte.dtb" "${OUT}/qcom-msm8974-samsung-hlte.dtb"
cat "${OUT}/zImage" "${OUT}/qcom-msm8974-samsung-hlte.dtb" > "${OUT}/zImage-dtb"

echo "=== [3/5] Installing stripped kernel modules ==="
rm -rf "${OUT}/modules_stage"
mkdir -p "${OUT}/modules_stage"
make -C "${KSRC}" O="${KOUT}" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
    INSTALL_MOD_PATH="${OUT}/modules_stage" INSTALL_MOD_STRIP=1 modules_install >/dev/null
rm -f "${OUT}/modules_stage/lib/modules/${KREL}/build" "${OUT}/modules_stage/lib/modules/${KREL}/source"
tar -C "${OUT}/modules_stage" -czf "${OUT}/modules.tar.gz" lib/modules
cp "${OUT}/modules.tar.gz" "${PREBUILT}/modules-${KREL}-sm-n9005.tar.gz"

echo "=== [4/5] Building dual-mode armhf busybox initramfs ==="
BUSYBOX_BIN="${OUT}/busybox-armhf"
if [ ! -x "${BUSYBOX_BIN}" ]; then
    echo "[initramfs] Fetching Ubuntu 24.04 armhf busybox-static..."
    PKG_PATH=$(curl -sL "http://ports.ubuntu.com/ubuntu-ports/dists/noble/main/binary-armhf/Packages.gz" \
        | zgrep -A 25 "^Package: busybox-static$" \
        | awk '/^Filename:/{print $2; exit}')
    if [ -z "${PKG_PATH}" ]; then
        echo "ERROR: Could not locate armhf busybox-static in Ubuntu noble Packages.gz" >&2
        exit 1
    fi
    TMP_DEB="${OUT}/busybox-static-armhf.deb"
    curl -sL "http://ports.ubuntu.com/ubuntu-ports/${PKG_PATH}" -o "${TMP_DEB}"
    TMP_EXT="${OUT}/busybox_ext"
    rm -rf "${TMP_EXT}"
    mkdir -p "${TMP_EXT}"
    dpkg-deb -x "${TMP_DEB}" "${TMP_EXT}"
    if [ -f "${TMP_EXT}/usr/bin/busybox" ]; then
        cp "${TMP_EXT}/usr/bin/busybox" "${BUSYBOX_BIN}"
    elif [ -f "${TMP_EXT}/bin/busybox" ]; then
        cp "${TMP_EXT}/bin/busybox" "${BUSYBOX_BIN}"
    else
        echo "ERROR: busybox binary not found inside deb" >&2
        exit 1
    fi
    chmod +x "${BUSYBOX_BIN}"
    rm -rf "${TMP_DEB}" "${TMP_EXT}"
    file "${BUSYBOX_BIN}"
fi

STAGE="${OUT}/initramfs_stage"
rm -rf "${STAGE}"
mkdir -p "${STAGE}"/{bin,sbin,etc,proc,sys,dev,run,tmp,newroot,mnt/fw,var/lib/misc}
cp "${BUSYBOX_BIN}" "${STAGE}/bin/busybox"
chmod 755 "${STAGE}/bin/busybox"
ln -sf busybox "${STAGE}/bin/sh"
cp "${ROOT_DIR}/initramfs/init" "${STAGE}/init"
chmod 755 "${STAGE}/init"

(cd "${STAGE}" && find . -print0 | cpio --null -ov --format=newc 2>/dev/null | gzip -9 > "${OUT}/initramfs.cpio.gz")

echo "=== [5/5] Packing prebuilt/boot-bringup-sm-n9005.img ==="
python3 "${ROOT_DIR}/scripts/mkbootimg_v0.py" \
    --kernel "${OUT}/zImage-dtb" \
    --ramdisk "${OUT}/initramfs.cpio.gz" \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x02000000 \
    --tags_offset 0x01e00000 \
    --pagesize 2048 \
    --cmdline "console=tty0 fbcon=font:TER16x32 clk_ignore_unused pd_ignore_unused" \
    --seandroid \
    -o "${PREBUILT}/boot-bringup-sm-n9005.img"

(cd "${PREBUILT}" && sha256sum lk2nd-msm8974.img boot-bringup-sm-n9005.img "modules-${KREL}-sm-n9005.tar.gz" > SHA256SUMS.txt)
ls -lh "${PREBUILT}/"
echo "=== Stage 1 build complete! ==="
