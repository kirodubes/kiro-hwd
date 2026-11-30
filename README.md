# kiro-hwd

Kiro's own NVIDIA driver picker. It detects the NVIDIA card, picks a driver profile and installs it:

| Card | Profile | Driver |
|---|---|---|
| Turing and newer (RTX, GTX 16xx) | `nvidia-open` | `nvidia-open-dkms` from Arch `extra` |
| Maxwell, Pascal, Volta (GTX 9xx/10xx) | `nvidia-580xx` | `nvidia-580xx-dkms` from chaotic-aur, else cachyos |
| Kepler and older | `nouveau` | nothing: the open nouveau driver stays |

Laptops with an Intel or AMD iGPU also get `nvidia-prime` and `switcheroo-control` (render offload; no GPU
switching).

```
kiro-hwd detect               # what is in this machine, which profile, why
kiro-hwd install --dry-run    # which packages from which repo
sudo kiro-hwd install         # install it
sudo kiro-hwd power           # only the Turing laptop power option (runs on package upgrade)
sudo kiro-hwd flip-fix        # only the NVIDIA 620 flip-timeout option (pacman hook on nvidia-utils)
sudo kiro-hwd drm-wait        # only: the login screen waits for the NVIDIA driver (offline)
```

On a laptop with a Turing GPU (`usr/share/kiro-hwd/turing.ids`, Kiro's own list) kiro-hwd writes
`/etc/modprobe.d/10-kiro-hwd-nvidia.conf` with `NVreg_DynamicPowerManagement=0x02`; on every other machine it
removes that file.

While `nvidia-utils` is a 620.x build, kiro-hwd writes `/etc/modprobe.d/11-kiro-hwd-flip.conf` with
`options nvidia_modeset opportunistic_flip_sync=0`: NVIDIA bug 7126445
([open-gpu-kernel-modules #1553](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1553)) gives a black
screen at the Wayland login with two or more screens. The pacman hook `60-kiro-hwd-flip.hook` runs
`kiro-hwd flip-fix` whenever nvidia-utils is installed, upgraded or removed, so the file follows the driver on every
install path (also the ISO's baked-in driver, where `kiro-hwd install` doesn't run) and goes away with a fixed driver.
When nvidia is in the initramfs (`10-kiro-hwd.conf`), `flip-fix` rebuilds it; the hook passes `--no-initramfs`,
because a driver change also triggers `90-mkinitcpio-install.hook`, which rebuilds after DKMS.

**The login screen waits for the driver** (`kiro-hwd drm-wait`, also part of `install`). The NVIDIA modules load
from the disk, a few seconds into boot; SDDM's X server could start before that and crash ("Failed to read
display number from pipe", a black screen). kiro-hwd writes a udev rule (`71-kiro-hwd-nvidia-drm.rules`, the loaded
module becomes `sys-module-nvidia_drm.device`), `modules-load.d/kiro-hwd-nvidia.conf` (`nvidia_drm`), the target
`kiro-hwd-nvidia-drm.target` (waits for that device, 60 s at most) and a `display-manager.service` drop-in that
wants it; on a desktop `mkinitcpio.conf.d/10-kiro-hwd-kms.conf` keeps nouveau out of the initramfs. No early KMS:
it breaks hibernation (Arch wiki) and made the initramfs ~100 MB instead of ~20 MB on riker; CachyOS dropped it for the same kind of wait
in September 2026. kiro-hwd's old `10-kiro-hwd.conf` (MODULES nvidia…) is removed. Package upgrades run
`drm-wait --once` (installs that never ran kiro-hwd get it, a file you removed stays removed); the installer runs
it on the normal NVIDIA boot entry (`driver=nonfree`).

The Kiro installer runs `kiro-hwd install` on the boot entry "NVIDIA proprietary, auto-detect"
(`driver=nonfreechwd`).

## Credits

The PCI ID lists in `usr/share/kiro-hwd/ids/` come from [CachyOS chwd](https://github.com/CachyOS/chwd)
(GPL-3.0-or-later); `ids/UPSTREAM` names the commit they were taken from. The profiles, package choices and
install logic are Kiro's own. `tools/sync-chwd.sh` shows every upstream change since the last sync.
`tools/check-chwd.sh`, run daily by the user timer in `tools/systemd/`, sends a desktop notification when
upstream has moved past that commit:

```
ln -s "$PWD"/tools/systemd/kiro-hwd-chwd-check.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now kiro-hwd-chwd-check.timer
```

## Tests

```
python3 -m unittest discover -s tests
```

## License

GPL-3.0-or-later.
