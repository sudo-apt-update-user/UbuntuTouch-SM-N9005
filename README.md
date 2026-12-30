# Ubuntu Touch 24.04-2.x LTS (Mainline Linux armhf + Lomiri) for Samsung Galaxy Note 3 LTE (`SM-N9005` / `hlte`)

Native **Mainline Linux 6.16 (`msm8974-mainline`) + Ubuntu Touch 24.04-2.x LTS (`armhf` Lomiri + Mesa Freedreno Wayland)** port for the **Samsung Galaxy Note 3 LTE (`SM-N9005` / `hlte`, Qualcomm Snapdragon 800 `MSM8974`, 3 GB RAM, 32 GB eMMC, `1080×1920` Super AMOLED, Adreno 330 GPU)** — booting safely via official **`lk2nd-msm8974` (`v23.1`)** in `recovery` with **zero Android 3.4 kernel / zero Halium**.

## Hardware Target
- **Model:** Samsung Galaxy Note 3 LTE (`SM-N9005` / `hlte`)
- **SoC:** Qualcomm Snapdragon 800 (`MSM8974`, 4× Krait 400 @ 2.3 GHz, `armv7l` / `armhf`, Adreno 330 GPU)
- **RAM / Storage:** 3 GB RAM, 32 GB internal eMMC (+ microSD slot)
- **Display:** 5.7" `1080×1920` Full HD Super AMOLED (`Samsung S6E3FA0` MIPI DSI)
- **Bootloader:** `lk2nd-msm8974` (`v23.1`) flashed to `recovery` via Heimdall/Odin (stock Android `boot` untouched during bring-up)
- **Mainline Base:** `msm8974-mainline/linux` (`qcom-msm8974-6.16.y`, `qcom-msm8974-samsung-hlte.dts`)

## Bring-Up Milestones
1. **Stage 1 (Kernel & Hardware Bring-Up):** Flash `prebuilt/lk2nd-msm8974.img` to `recovery` via Heimdall, boot `prebuilt/boot-bringup-sm-n9005.img` safely via `sudo fastboot boot` to verify `1080×1920` display (`S6E3FA0`/Adreno 330), Synaptics touchscreen, eMMC, fuel gauge, and USB RNDIS (`172.16.42.1`).
2. **Stage 2 (Ubuntu Touch 24.04-2.x `armhf` Rootfs):** Build & flash `armhf` Ubuntu 24.04 + UBports `24.04-2.x` `ubuntu-touch-mainline` + Lomiri + `GLIBC_TUNABLES` static TLS fix + `samsung-hlte.yaml` (`handset`, `GridUnit: 21`) to `userdata`.
3. **Stage 3 (Hardware Polish):** Adreno 330 Mesa Freedreno 3D acceleration, Broadcom `BCM4339` Wi-Fi/BT firmware extraction from local eMMC, audio, sensors, and Wacom S Pen DTS enablement.

## Safety Rules
- Never touch `sbl1`, `aboot`, `tz`, `rpm`, `sdi`, `efs`, `modemst1`, `modemst2`, or GPT boundaries.
- Keep `lk2nd-msm8974` in `recovery` and test kernels via `sudo fastboot boot` before ever touching `boot`.
- Never redistribute proprietary Qualcomm/Samsung/Broadcom firmware binaries in this repository.
