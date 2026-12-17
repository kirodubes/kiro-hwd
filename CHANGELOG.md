# CHANGELOG

## 2026.12.17

### What Changed
- Reviewed upstream CachyOS chwd `90ece32..5ef1c2a` (5 commits). No NVIDIA ID list changed, so no card moves to
  another driver; only the upstream pin moves. Nothing changes for users, so no build for this alone.

### Technical Details
- Not taken: intel-lpmd limited to portable chassis and Arrow Lake-H added (`5ef1c2a`, `af08b37`), MSI Claw
  intel-lpmd config (`f604958`, needs the cachyos-only `cachyos-handheld` files). kiro-hwd only picks NVIDIA drivers.
- Not taken: the fixed Turing `lspci` grep for `nvidia-powerd` (`879efbd`). kiro-hwd finds Turing through its own
  `turing.ids` and never enables `nvidia-powerd`, so it never had that bug.
- `3c4bf33` (bus ID in the device listing) is chwd code only.

### Files Modified
- `usr/share/kiro-hwd/ids/UPSTREAM`, `CHANGELOG.md`

## 2026.12.03

### What Changed
- **A machine that no longer has NVIDIA stops waiting for the NVIDIA driver at login.** When the SSD moves to a PC
  without NVIDIA, the card is taken out, or the driver is removed, kiro-hwd's drm-wait files stayed: the login screen
  waited up to 60 s for `nvidia_drm` at every boot and `modules-load` failed on it. Now `kiro-hwd install` (no
  NVIDIA GPU) and `kiro-hwd drm-wait` (no NVIDIA driver or GPU) remove them, and a new pacman hook runs that cleanup
  when nvidia-utils is removed. Made and tested in kiro-hwd-nemesis 26.12-01 first.

### Technical Details
- `apply.remove_drm_wait()` removes the four drm-wait files and `10-kiro-hwd-kms.conf`, only when they carry
  kiro-hwd's header. `drm-wait` and `install` (not `--dry-run`) call it when there is nothing to write, and also drop
  the `--once` mark so a driver reinstalled through pacman gets drm-wait again.
- `usr/share/libalpm/hooks/61-kiro-hwd-drm-wait.hook`: Remove of `nvidia-utils` / `nvidia-*xx-utils` →
  `kiro-hwd drm-wait --no-initramfs`, before `90-mkinitcpio-install.hook` rebuilds the initramfs (kms hook back).
- Man page: `drm-wait` documented, `install` updated. Two new tests (23 pass), ruff clean.
- Tested on riker (RTX 2060 + Intel, 2026-12-03): driver removed → files cleaned, SDDM 5.5 s after boot (no wait);
  driver back with `kiro-hwd install` → files back, SDDM 5.6 s. Same day: with a screen on the motherboard HDMI and
  the BIOS starting the iGPU, drm-wait alone is enough on Wayland (Hyprland lights all three screens); no
  `PrimaryGPU` file needed. Under X11 it is not: on the Kiro 26.12.03 ISO install (XFCE) X runs on the Intel iGPU
  and the two screens on the RTX 2060 stay black. Mixed setups only (P3); real users plug every screen into NVIDIA.

### Files Modified
- `usr/lib/kiro-hwd/kiro_hwd/apply.py`, `usr/lib/kiro-hwd/kiro_hwd/cli.py`
- `usr/share/libalpm/hooks/61-kiro-hwd-drm-wait.hook` (new), `usr/share/man/man8/kiro-hwd.8`
- `tests/test_kiro_hwd.py`, `CHANGELOG.md`

## 2026.11.30

### What Changed
- **The login screen now waits for the NVIDIA driver** (`kiro-hwd drm-wait`, also run by `install`). On riker
  (2026-11-30) three installs from the normal NVIDIA boot entry showed SDDM "Failed to read display number from
  pipe" after a kernel update, one with a black screen: Xorg started at 12.70 s while nvidia-modeset was still
  loading (12.66–12.80 s) and crashed in modesetting. Those installs never ran kiro-hwd.
- No early KMS any more: the NVIDIA modules stay out of the initramfs. Early loading breaks hibernation (Arch wiki,
  NVIDIA "Early loading" note) and made the initramfs ~100 MB instead of ~20 MB. CachyOS made the same switch
  (chwd ea6252d, 2026-09-27, "Eliminate early KMS usage in favor of proper systemd chainload"); Manjaro and Garuda
  load nvidia_drm from modules-load.d. Erik chose the wait over early KMS (2026-11-30).
- Package upgrades run `drm-wait --once`: existing installs get it once, a file someone removed stays removed, and
  kiro-hwd's old `10-kiro-hwd.conf` early-KMS file goes.

### Technical Details
- `apply.write_drm_wait()`: udev rule `71-kiro-hwd-nvidia-drm.rules` (`SUBSYSTEM=="module", KERNEL=="nvidia_drm",
  TAG+="systemd"` → `sys-module-nvidia_drm.device`), `modules-load.d/kiro-hwd-nvidia.conf` (`nvidia_drm`),
  `kiro-hwd-nvidia-drm.target` (`Wants=/After=` that device, `JobTimeoutSec=60s`) and
  `display-manager.service.d/10-kiro-hwd-nvidia.conf` (`Wants=/After=` the target: soft, a driver that never loads
  delays the login screen 60 s, never blocks it). Desktop: `10-kiro-hwd-kms.conf` drops the kms hook (unchanged);
  PRIME: removed. Only a `10-kiro-hwd.conf` that starts with kiro-hwd's header is removed. Returns whether the
  initramfs changed, so `drm-wait` runs `mkinitcpio -P` only then (`--no-initramfs` for the installer).
- `drm_wait_skip_reason()`: nothing without an installed `nvidia(-NNNxx)-utils` or a GPU that needs it (the free
  boot entry, VMs). `--once` uses `/var/lib/kiro-hwd/drm-wait-done`. Test hooks `KIRO_HWD_ETC`,
  `KIRO_HWD_DRM_WAIT_MARK`. `write_mkinitcpio()` and `NVIDIA_MODULES` are gone.
- Proven first in kiro-hwd-nemesis 57b5b38 / kiro-iso-next (riker: live line 2 twice, fresh install with
  line 2: Calamares ran drm-wait, initramfs 18 MB, nvidia_drm 5.08 s → sddm 5.87 s → Xorg on nvidia, 0 errors).
- Tested on riker (Hyprland Caelestia SSD, RTX 2060, 3 screens, 620.73.04) from a working copy: the old file
  removed, initramfs 20 MB, `nvidia_drm` device 4.66 s → target 4.66 s → sddm 6.27 s → Xorg 6.44 s on the nvidia
  driver; two checked reboots, 0 pipe errors, 0 Xorg crashes.
- 4 new tests (21 in all).

### Files Modified
- `usr/lib/kiro-hwd/kiro_hwd/apply.py`, `usr/lib/kiro-hwd/kiro_hwd/cli.py`, `tests/test_kiro_hwd.py`
- `README.md`, `CHANGELOG.md`; build dir: `kiro-hwd.install` (post_upgrade `drm-wait --once`)

## 2026.11.30

### What Changed
- Synced with upstream CachyOS chwd `93a2117..90ece32`. No card was added or removed: the four NVIDIA ID lists are
  unchanged, so every machine lands on the same profile as before. Only the pin in `ids/UPSTREAM` moves.

### Technical Details
- `90ece32` (profiles/graphic_drivers: install VA-API drivers for 0380 class, #302) changes chwd's Intel VA-API pick:
  it also matches Intel GPUs of PCI class 0380 and skips the ID lookup when no Intel device is found. Ignored, as
  decided with Erik: kiro-hwd is NVIDIA-only and has no Intel VA-API handling.

### Files Modified
- `usr/share/kiro-hwd/ids/UPSTREAM`
- `CHANGELOG.md`

## 2026.11.28

### What Changed
- **NVIDIA 620: no more black screen at the Wayland login with two or more screens.** NVIDIA's 620.70.06 and
  620.73.04 drivers lose the first frame when a Wayland compositor (Hyprland, KWin, …) takes over the screens: the
  desktop runs, the screens stay black. NVIDIA tracks it as bug 7126445
  ([open-gpu-kernel-modules #1553](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1553)); no fixed driver
  yet. While `nvidia-utils` is a 620.x build, kiro-hwd now writes `/etc/modprobe.d/11-kiro-hwd-flip.conf` with
  `options nvidia_modeset opportunistic_flip_sync=0`, and removes it again with any other driver.
- Found on riker (RTX 2060, two screens) with a fresh KIROTUX Hyprland DMS v26.11.28 install: black at the first
  login. With the option: 4 of 4 boots + logins clean, 3 suspends clean, 10 screen sleep/wake cycles with the picture
  back every time. Promised to KiroTux buyers in kiro-discussions #137.

### Technical Details
- `apply.py`: `nvidia_utils_version()` (`pacman -Q nvidia-utils`), `needs_flip_fix()` (`FLIP_BRANCHES = ("620.",)`;
  drop the branch once NVIDIA ships a fix in it), `write_flip_fix()` returns the file and whether it changed.
- New command `kiro-hwd flip-fix`; when the file changed and nvidia is in the initramfs (`10-kiro-hwd.conf`), it runs
  `mkinitcpio -P`, because the modprobe options are baked into the initramfs then (the kiro-hwd upgrade path). The
  hook passes `--no-initramfs`: `nvidia-utils` never changes without `nvidia-open-dkms`, whose `dkms.conf` triggers
  `90-mkinitcpio-install.hook` after `70-dkms-*`; a rebuild from our 60- hook would run before the new modules exist. `kiro-hwd install` writes the file
  too, and `detect`/`install` print the reason.
- New pacman hook `usr/share/libalpm/hooks/60-kiro-hwd-flip.hook` on install, upgrade and removal of `nvidia-utils`.
  Version-based on purpose: the installer's default `driver=nonfree` entry keeps the ISO's baked-in driver and never
  runs `kiro-hwd install`, so only a hook reaches that path (also the ISO build itself, hence the live session).
  It runs before `90-mkinitcpio-install.hook`.
- Build recipe `kiro-hwd.install`: `post_install` and `post_upgrade` run `flip-fix` too (safe in the ISO chroot).
- Test: `test_flip_fix_follows_nvidia_utils_version` (620 written, unchanged rerun, 615 / 625 / none removed).

### Files Modified
- `usr/lib/kiro-hwd/kiro_hwd/apply.py`, `usr/lib/kiro-hwd/kiro_hwd/cli.py`
- `usr/share/libalpm/hooks/60-kiro-hwd-flip.hook` (new)
- `tests/test_kiro_hwd.py`, `usr/share/man/man8/kiro-hwd.8`, `README.md`, `CHANGELOG.md`
- Outside this repo: `~/KIRO-PKG-BUILD-APPS/kiro-hwd/kiro-hwd.install`

## 2026.11.24

### What Changed
- Synced with CachyOS chwd `b5278a3..93a2117` (6 commits, CachyOS 2611 release). No ID list changed, so no card
  moves to a different profile; only the `ids/UPSTREAM` pin moved to `93a2117` (2026-11-22).
- All three upstream profile changes reviewed and left out (decided with Erik).
- **Turing laptops get fine-grained GPU power saving from kiro-hwd.** `NVreg_DynamicPowerManagement=0x02` is now
  written to `/etc/modprobe.d/10-kiro-hwd-nvidia.conf` only on a PRIME laptop with a Turing GPU (GTX 16xx, RTX 20xx,
  MX450/550). kiro-system-files used to set it on every NVIDIA machine, desktops and pre-Turing cards included,
  where it does nothing useful; Ampere and newer already get it from the driver default. Same split as CachyOS chwd
  `2305306`, and CachyOS's 2611 release dropped the global value too.
- New `kiro-hwd power`: writes or removes only that file, offline. The package runs it on upgrade, so a Turing laptop
  installed from v26.11.03 keeps the setting when kiro-system-files drops its global line.

### Technical Details
- `usr/share/kiro-hwd/turing.ids` is Kiro-owned, outside `ids/` (which stays upstream-only): 112 GPU device IDs
  whose pci.ids name starts with `TU1` (hwdata 0.412-1), without the TU10x/TU116 audio, USB and UCSI functions.
  Turing is a finished generation, so it is never synced. Read by `profiles.load_id_file()`, which skips `#` lines.
- `apply.write_modprobe()` sits beside `write_mkinitcpio()` and follows the same write-or-unlink pattern; the
  installer's initramfs rebuild picks it up through the `modconf` hook. On an upgraded system the option takes
  effect at the next initramfs rebuild (next kernel update or `mkinitcpio -P`), together with the removal in
  kiro-system-files, so there is no window with neither.
- PKGBUILD gets `kiro-hwd.install` with `post_upgrade` only: `post_install` also runs in the ISO build chroot, where
  sysfs would be the build host's hardware.
- Test hook `KIRO_HWD_MODPROBE_DIR`, like `KIRO_HWD_SYSFS`. Two new tests: the list holds GPUs only; the file is
  written on a Turing laptop and removed on a Turing desktop, a Pascal laptop and an Ampere laptop.
- No Turing laptop among the test boxes: the write path is covered by the tests and a fake-sysfs run on hq only.
- `6de7e5c` (580xx uses prebuilt `linux-cachyos-nvidia-580xx` on linux-cachyos kernels, DKMS as fallback): skipped.
  With kiro-hwd's repo order the kernel comes from chaotic-aur (7.3.6-1 at review time) while the prebuilt module in
  cachyos is built against cachyos's own kernel (7.3.5-2); mixing them gives a module that doesn't match the kernel
  or a forced downgrade. `nvidia-580xx-dkms` + `<kernel>-headers` builds against whatever kernel is installed.
  Revisit only if Kiro takes linux-cachyos from the cachyos repo.
  Second reason, independent of repo order: upstream installs prebuilt modules only for `linux-cachyos*` kernels and
  uses DKMS only when none is installed, so v26.12.01's backup kernel `linux-lts` would boot without the NVIDIA
  driver on Maxwell/Pascal/Volta. DKMS builds the module for every installed kernel.
- `03fb451` (fallback profile for every GPU vendor, installs mesa): skipped. kiro-hwd handles NVIDIA only; the ISO
  already ships mesa.
- `be77fd9` (Arrow Lake added to the intel-lpmd profile): skipped. kiro-hwd has no power-management profile;
  adding intel-lpmd would be a new feature, not a sync.
- `93a2117`, `151a128`, `200c16f`: translations only (Basque, French, Italian).
- `ruff check .` clean, 17 unit tests pass.

### Files Modified
- `usr/share/kiro-hwd/ids/UPSTREAM`
- `usr/share/kiro-hwd/turing.ids` (new)
- `usr/lib/kiro-hwd/kiro_hwd/apply.py`, `cli.py`, `profiles.py`
- `tests/test_kiro_hwd.py`
- `README.md`, `CHANGELOG.md`
- `~/KIRO-PKG-BUILD-APPS/kiro-hwd/PKGBUILD`, `kiro-hwd.install` (new)

## 2026.11.03

### What Changed
- **New: kiro-hwd v1**, Kiro's own NVIDIA driver picker, to replace CachyOS chwd in the installer. It takes only
  chwd's PCI ID lists; the profiles, packages and install steps are Kiro's choices.
- `kiro-hwd detect` shows the GPUs, the chosen profile and why; `kiro-hwd install [--dry-run]` installs it.
- Profiles: `nvidia-open` (Turing and newer, from Arch `extra`), `nvidia-580xx` (Maxwell/Pascal/Volta, chaotic-aur
  first, cachyos as fallback), `nouveau` (Kepler and older: nothing installed, like upstream's 470xx drop at
  b5278a3 and Kiro's newer-machines rule). Laptops with an iGPU add `nvidia-prime` + `switcheroo-control`.
- `tools/sync-chwd.sh` follows upstream: shows every chwd commit since the last sync, `--apply` copies the ID lists.
- New `tools/check-chwd.sh` + daily user timer (`tools/systemd/kiro-hwd-chwd-check.{service,timer}`): sends a
  desktop notification when CachyOS chwd has commits past `ids/UPSTREAM`, saying whether the ID lists, the
  profiles or only code changed, and points to the `/kiro-hwd-sync` Claude Code command that runs the whole
  review → apply → test → CHANGELOG → push flow. Not part of the package; it is a maintainer tool.
- **Tested on real hardware the same day** (KiroTux v26.11.03 test ISOs, installer boot entries):
  - Pascal laptop (Intel UHD 630 + GTX 1050 Ti), auto-detect entry: profile `nvidia-580xx + prime`, all four
    580xx packages from chaotic-aur, `nvidia-prime` + `switcheroo-control` added; the `nvidia` module loads,
    `prime-run` renders on the GTX 1050 Ti and `switcherooctl` lists both GPUs with Intel as default.
  - Turing desktop (RTX 2060), auto-detect entry: profile `nvidia-open`, the baked `nvidia-open-dkms` kept and only
    `nvidia-settings` + `opencl-nvidia` added; both mkinitcpio drop-ins written; `nvidia-smi` reports 615.78.08.
  - Same desktop, open-drivers entry (`driver=free`): kiro-hwd skipped, NVIDIA stack removed, nouveau + NVK
    renders. `kiro-hwd detect` and `install --dry-run` on that install still pick `nvidia-open` correctly.
  - Not yet tested: the `nouveau` profile on a Kepler-or-older card, and a run with no NVIDIA GPU (VM).
    _Both tested later the same day:_ `nouveau` on a Fermi GT 620M laptop (legacy BIOS, Kiro v26.11.03 line 3:
    stack removed, "Nothing to install.", nouveau + `DRI_PRIME=1` → NVC1, kiro-audit 131/0/0), and no NVIDIA GPU in
    VirtualBox (Kiro) and QEMU (KiroTux hyprland-dms): "no NVIDIA GPU found", "Nothing to install.".

### Technical Details
- Python 3, standard library only (`tomllib`); GPUs come from `/sys/bus/pci/devices`, so `lspci` output is not
  parsed. With several NVIDIA cards the newest driver wins (profiles.toml runs oldest to newest).
- Packages install as explicit `repo/package` names in the order core/extra/multilib → chaotic-aur → cachyos.
  When [cachyos] is commented out (installed Kiro), a temporary pacman.conf with it enabled is used; the full
  `-Syu` runs first with the system's own config, so no cachyos rebuild replaces a base package.
- No `lib32-*` packages: Kiro supports x86_64 only (chwd's profiles always asked for them, and Kiro ships
  [multilib] off, so chwd's install could not complete).
- `<pkgbase>-headers` for every installed kernel. Early KMS through `/etc/mkinitcpio.conf.d/10-kiro-hwd.conf`; the
  kms hook is dropped on desktops only (as chwd 1.23); no `cachyos-drm-awaiter`, no RTD3 workaround (upstream
  removed it, #283). `nvidia-powerd` is left off in v1.
- Stops instead of removing another installed NVIDIA branch; `/var/lib/kiro-hwd/state` records the result.
- 15 unit tests with fake sysfs trees (RTX 2060, Ampere, GTX 1050 Ti laptop, AMD iGPU laptop, GT 620M, VM, two
  cards). `KIRO_HWD_SYSFS` / `KIRO_HWD_CHASSIS` let a dry run on any box act as another machine.

### Files Modified
- `usr/bin/kiro-hwd`, `usr/lib/kiro-hwd/kiro_hwd/{__init__,cli,detect,profiles,repos,apply}.py`
- `usr/share/kiro-hwd/profiles.toml`, `usr/share/kiro-hwd/ids/{nvidia-580,nvidia-470,nvidia-390,nouveau}.ids`,
  `usr/share/kiro-hwd/ids/UPSTREAM`
- `usr/share/man/man8/kiro-hwd.8`, `tools/sync-chwd.sh`, `tests/test_kiro_hwd.py`
- `tools/check-chwd.sh`, `tools/systemd/kiro-hwd-chwd-check.{service,timer}`, `README.md`
- `README.md`, `CHANGELOG.md`, `CLAUDE.md`, `LICENSE`, `ruff.toml`, `setup.sh`, `up.sh`, `.gitignore`
