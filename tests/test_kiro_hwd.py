"""Unit tests: python3 -m unittest discover -s tests (from the repo root)."""

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "usr" / "lib" / "kiro-hwd"))

from kiro_hwd import apply, detect, profiles, repos  # noqa: E402

DATA = REPO / "usr" / "share" / "kiro-hwd"
INTEL = ("0000:00:02.0", "0x8086", "0x9bc5", "0x030000")
AMD = ("0000:05:00.0", "0x1002", "0x1638", "0x030000")


def fake_sysfs(root: Path, *devices: tuple[str, str, str, str]) -> Path:
    """A /sys/bus/pci/devices tree with the given (slot, vendor, device, class) entries plus a non-GPU."""
    for slot, vendor, device, pci_class in (*devices, ("0000:00:1f.3", "0x8086", "0x02c8", "0x040380")):
        dev = root / slot
        dev.mkdir(parents=True)
        (dev / "vendor").write_text(vendor + "\n")
        (dev / "device").write_text(device + "\n")
        (dev / "class").write_text(pci_class + "\n")
    return root


class ChooseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.profiles, self.prime = profiles.load_profiles(DATA / "profiles.toml")
        self.ids = profiles.load_ids(DATA / "ids")

    def tearDown(self):
        self.tmp.cleanup()

    def pick(self, chassis, *devices):
        gpus = detect.read_gpus(fake_sysfs(self.root, *devices))
        return profiles.choose(gpus, self.profiles, self.prime, self.ids, chassis)

    def test_turing_desktop_gets_open(self):
        c = self.pick(3, ("0000:01:00.0", "0x10de", "0x1f08", "0x030000"))
        self.assertEqual((c.profile.name, c.prime), ("nvidia-open", False))

    def test_ampere_desktop_with_igpu_is_not_prime(self):
        c = self.pick(3, INTEL, ("0000:01:00.0", "0x10de", "0x2504", "0x030000"))
        self.assertEqual((c.profile.name, c.prime), ("nvidia-open", False))

    def test_pascal_laptop_gets_580xx_prime(self):
        c = self.pick(10, INTEL, ("0000:01:00.0", "0x10de", "0x1c8c", "0x030200"))
        self.assertEqual((c.profile.name, c.prime), ("nvidia-580xx", True))

    def test_amd_igpu_laptop_is_prime(self):
        c = self.pick(10, AMD, ("0000:01:00.0", "0x10de", "0x2520", "0x030200"))
        self.assertEqual((c.profile.name, c.prime), ("nvidia-open", True))

    def test_fermi_laptop_stays_on_nouveau(self):
        c = self.pick(10, INTEL, ("0000:01:00.0", "0x10de", "0x1140", "0x030200"))
        self.assertEqual((c.profile.name, c.prime), ("nouveau", False))

    def test_vm_has_no_nvidia(self):
        c = self.pick(1, ("0000:00:02.0", "0x80ee", "0xbeef", "0x030000"))
        self.assertIsNone(c.profile)

    def test_newest_driver_wins_with_two_cards(self):
        c = self.pick(3, ("0000:01:00.0", "0x10de", "0x1c82", "0x030000"),
                      ("0000:02:00.0", "0x10de", "0x1f08", "0x030000"))
        self.assertEqual(c.profile.name, "nvidia-open")


class RepoTests(unittest.TestCase):
    CONF = ("[options]\nArchitecture = auto\n\n[extra]\nInclude = /etc/pacman.d/mirrorlist\n\n"
            "#[multilib]\n#Include = /etc/pacman.d/mirrorlist\n\n[chaotic-aur]\nInclude = /etc/pacman.d/chaotic\n\n"
            "#[cachyos]\n#Include = /etc/pacman.d/cachyos-mirrorlist\n")

    def test_enabled_repos_skips_commented(self):
        self.assertEqual(repos.enabled_repos(self.CONF), ["extra", "chaotic-aur"])

    def test_cachyos_turned_back_on_only(self):
        text = repos.with_repo_enabled(self.CONF, "cachyos")
        self.assertEqual(repos.enabled_repos(text), ["extra", "chaotic-aur", "cachyos"])
        self.assertIn("Include = /etc/pacman.d/cachyos-mirrorlist", text)
        self.assertIn("#[multilib]", text)

    def test_chaotic_before_cachyos_and_arch_first(self):
        contents = {"extra": {"nvidia-utils"}, "chaotic-aur": {"nvidia-580xx-dkms", "nvidia-utils"},
                    "cachyos": {"nvidia-580xx-dkms", "nvidia-470xx-dkms"}}
        found, missing = repos.resolve(["nvidia-utils", "nvidia-580xx-dkms", "nvidia-470xx-dkms", "nope"], contents)
        self.assertEqual(found, [("extra", "nvidia-utils"), ("chaotic-aur", "nvidia-580xx-dkms"),
                                 ("cachyos", "nvidia-470xx-dkms")])
        self.assertEqual(missing, ["nope"])


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        profile_list, self.prime = profiles.load_profiles(DATA / "profiles.toml")
        self.open = next(p for p in profile_list if p.name == "nvidia-open")
        self.gpu = detect.Gpu("0000:01:00.0", "10de", "1f08", "0300")

    def tearDown(self):
        self.tmp.cleanup()

    def test_package_list_headers_prime_no_lib32(self):
        choice = profiles.Choice(self.open, self.gpu, prime=True)
        pkgs = apply.package_list(choice, self.prime, headers=["linux-cachyos-headers"])
        self.assertNotIn("lib32-nvidia-utils", pkgs)
        self.assertIn("linux-cachyos-headers", pkgs)
        self.assertIn("switcheroo-control", pkgs)
        self.assertFalse([p for p in pkgs if p.startswith("lib32-")])

    def test_kernel_headers_from_pkgbase(self):
        for kver, base in (("6.17.1-1-cachyos", "linux-cachyos"), ("6.17.1-zen1", "linux-zen")):
            (self.root / kver).mkdir()
            (self.root / kver / "pkgbase").write_text(base + "\n")
        self.assertEqual(apply.kernel_headers(self.root), ["linux-cachyos-headers", "linux-zen-headers"])

    def test_other_branch_is_a_conflict(self):
        wanted = ["nvidia-580xx-dkms", "nvidia-580xx-utils", "nvidia-580xx-settings"]
        installed = {"nvidia-utils", "nvidia-prime", "nvidia-580xx-utils", "mesa"}
        self.assertEqual(apply.conflicting_drivers(installed, wanted), ["nvidia-utils"])

    def test_drm_wait_desktop_drops_kms_prime_keeps_it(self):
        etc = self.root / "etc"
        written, removed, initramfs = apply.write_drm_wait(profiles.Choice(self.open, self.gpu), etc)
        names = sorted(p.name for p in written)
        self.assertEqual(names, ["10-kiro-hwd-kms.conf", "10-kiro-hwd-nvidia.conf", "71-kiro-hwd-nvidia-drm.rules",
                                 "kiro-hwd-nvidia-drm.target", "kiro-hwd-nvidia.conf"])
        self.assertEqual((removed, initramfs), ([], True))
        target = (etc / "systemd/system/kiro-hwd-nvidia-drm.target").read_text()
        self.assertIn("After=sys-module-nvidia_drm.device", target)
        self.assertIn("JobTimeoutSec=60s", target)
        dropin = (etc / "systemd/system/display-manager.service.d/10-kiro-hwd-nvidia.conf").read_text()
        self.assertIn("Wants=kiro-hwd-nvidia-drm.target", dropin)
        self.assertIn('KERNEL=="nvidia_drm", TAG+="systemd"',
                      (etc / "udev/rules.d/71-kiro-hwd-nvidia-drm.rules").read_text())
        # the same again changes nothing in the initramfs
        self.assertEqual(apply.write_drm_wait(profiles.Choice(self.open, self.gpu), etc)[2], False)
        # a PRIME laptop keeps the kms hook (its iGPU needs it): the file goes, the initramfs changes
        _w, removed, initramfs = apply.write_drm_wait(profiles.Choice(self.open, self.gpu, prime=True), etc)
        self.assertEqual(([p.name for p in removed], initramfs), (["10-kiro-hwd-kms.conf"], True))
        self.assertFalse((etc / "mkinitcpio.conf.d/10-kiro-hwd-kms.conf").exists())

    def test_drm_wait_removes_only_kiro_hwds_own_early_kms_file(self):
        conf_dir = self.root / "etc/mkinitcpio.conf.d"
        conf_dir.mkdir(parents=True)
        old = conf_dir / apply.OLD_EARLY_KMS
        old.write_text(apply.HEADER + "MODULES+=(nvidia nvidia_modeset nvidia_uvm nvidia_drm)\n")
        _w, removed, _i = apply.write_drm_wait(profiles.Choice(self.open, self.gpu), self.root / "etc")
        self.assertEqual(removed, [old])
        old.write_text("MODULES+=(nvidia_drm)  # my own\n")
        _w, removed, _i = apply.write_drm_wait(profiles.Choice(self.open, self.gpu), self.root / "etc")
        self.assertEqual(removed, [])
        self.assertTrue(old.exists())

    def test_drm_wait_only_with_an_nvidia_driver_and_gpu(self):
        desktop = profiles.Choice(self.open, self.gpu)
        nouveau = profiles.Choice(profiles.Profile("nouveau", "open", [], [], headers=False), self.gpu)
        self.assertIsNone(apply.drm_wait_skip_reason(desktop, {"nvidia-utils", "mesa"}))
        self.assertIsNone(apply.drm_wait_skip_reason(desktop, {"nvidia-580xx-utils"}))
        self.assertIn("no NVIDIA driver", apply.drm_wait_skip_reason(desktop, {"mesa", "nvidia-prime"}))
        self.assertIn("no GPU", apply.drm_wait_skip_reason(nouveau, {"nvidia-utils"}))
        self.assertIn("no GPU", apply.drm_wait_skip_reason(profiles.Choice(None, None), {"nvidia-utils"}))

    def test_drm_wait_command_runs_once_and_respects_a_removed_file(self):
        import io
        import os
        from contextlib import redirect_stdout
        from unittest import mock

        from kiro_hwd import cli
        sysfs = fake_sysfs(self.root / "sys", ("0000:01:00.0", "0x10de", "0x1f08", "0x030000"))
        etc, mark = self.root / "etc", self.root / "drm-wait-done"
        env = {"KIRO_HWD_SYSFS": str(sysfs), "KIRO_HWD_CHASSIS": "3", "KIRO_HWD_ETC": str(etc),
               "KIRO_HWD_DRM_WAIT_MARK": str(mark)}

        def run(*argv):
            out = io.StringIO()
            with mock.patch.dict(os.environ, env), redirect_stdout(out), \
                    mock.patch.object(apply, "installed_packages", return_value={"nvidia-utils"}):
                self.assertEqual(cli.main(["drm-wait", "--no-initramfs", *argv]), 0)
            return out.getvalue()

        dropin = etc / "systemd/system/display-manager.service.d/10-kiro-hwd-nvidia.conf"
        self.assertIn("Wrote", run("--once"))
        self.assertTrue(dropin.is_file() and mark.is_file())
        dropin.unlink()
        self.assertIn("done once before", run("--once"))
        self.assertFalse(dropin.exists())
        self.assertIn("Wrote", run())

    def _hwd(self, sysfs, argv, installed):
        import io
        import os
        from contextlib import redirect_stdout
        from unittest import mock

        from kiro_hwd import cli
        env = {"KIRO_HWD_SYSFS": str(sysfs), "KIRO_HWD_CHASSIS": "3", "KIRO_HWD_ETC": str(self.root / "etc"),
               "KIRO_HWD_MODPROBE_DIR": str(self.root / "modprobe"),
               "KIRO_HWD_DRM_WAIT_MARK": str(self.root / "drm-wait-done")}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), redirect_stdout(out), mock.patch("os.geteuid", return_value=0), \
                mock.patch.object(apply, "installed_packages", return_value=installed):
            self.assertEqual(cli.main(argv), 0)
        return out.getvalue()

    def test_drm_wait_removes_its_files_when_the_driver_is_gone(self):
        nvidia = fake_sysfs(self.root / "sys", ("0000:01:00.0", "0x10de", "0x1f08", "0x030000"))
        etc, mark = self.root / "etc", self.root / "drm-wait-done"
        self.assertIn("Wrote", self._hwd(nvidia, ["drm-wait", "--no-initramfs", "--once"], {"nvidia-utils"}))
        own = etc / "systemd/system/display-manager.service.d/20-mine.conf"
        own.write_text("[Unit]\n")
        out = self._hwd(nvidia, ["drm-wait", "--no-initramfs"], set())
        self.assertIn("Nothing to write (no NVIDIA driver installed)", out)
        self.assertEqual(out.count("Removed"), 5)
        for path in apply.drm_wait_files(etc):
            self.assertFalse(path.exists(), path)
        self.assertFalse((etc / "mkinitcpio.conf.d/10-kiro-hwd-kms.conf").exists())
        self.assertFalse(mark.exists())
        self.assertTrue(own.is_file())
        self.assertNotIn("Removed", self._hwd(nvidia, ["drm-wait", "--no-initramfs"], set()))

    def test_install_without_nvidia_removes_the_drm_wait_files_but_not_on_dry_run(self):
        nvidia = fake_sysfs(self.root / "sys", ("0000:01:00.0", "0x10de", "0x1f08", "0x030000"))
        intel = fake_sysfs(self.root / "sys-intel", ("0000:00:02.0", "0x8086", "0x5912", "0x030000"))
        self._hwd(nvidia, ["drm-wait", "--no-initramfs"], {"nvidia-utils"})
        dropin = self.root / "etc/systemd/system/display-manager.service.d/10-kiro-hwd-nvidia.conf"
        self.assertIn("Nothing to install.", self._hwd(intel, ["install", "--dry-run"], set()))
        self.assertTrue(dropin.is_file())
        out = self._hwd(intel, ["install"], set())
        self.assertIn("Nothing to install.", out)
        self.assertIn("mkinitcpio -P", out)
        self.assertFalse(dropin.exists())

    def test_turing_list_has_gpus_only(self):
        turing = profiles.load_id_file(DATA / "turing.ids")
        self.assertTrue({"1f95", "1f08", "2191"} <= turing)
        self.assertFalse({"1c8c", "2504", "10f8"} & turing)
        self.assertFalse([i for i in turing if len(i) != 4])

    def test_modprobe_only_on_turing_laptop(self):
        turing = profiles.load_id_file(DATA / "turing.ids")
        conf = self.root / apply.MODPROBE_FILE
        cases = (("1f95", True, True), ("1f08", False, False), ("1c8c", True, False), ("2520", True, False))
        for device, prime, wanted in cases:
            gpu = detect.Gpu("0000:01:00.0", "10de", device, "0302")
            written = apply.write_modprobe(profiles.Choice(self.open, gpu, prime=prime), turing, self.root)
            with self.subTest(device=device, prime=prime):
                self.assertEqual(bool(written), wanted)
                self.assertEqual(conf.exists(), wanted)
                if wanted:
                    self.assertIn("NVreg_DynamicPowerManagement=0x02", conf.read_text())

    def test_flip_fix_follows_nvidia_utils_version(self):
        conf = self.root / apply.FLIP_FILE
        self.assertEqual(apply.write_flip_fix("620.73.04-1", self.root), (conf, True))
        self.assertIn("opportunistic_flip_sync=0", conf.read_text())
        self.assertEqual(apply.write_flip_fix("620.73.04-2", self.root), (conf, False))
        for version in ("615.78.08-2", "625.10.01-1", None):
            apply.write_flip_fix("620.70.06-1", self.root)
            with self.subTest(version=version):
                self.assertEqual(apply.write_flip_fix(version, self.root), (None, True))
                self.assertFalse(conf.exists())
                self.assertEqual(apply.write_flip_fix(version, self.root), (None, False))

    def test_state_file(self):
        state = self.root / "state"
        apply.write_state(profiles.Choice(self.open, self.gpu), [("extra", "nvidia-utils")], "kiro-hwd 26.11-01", state)
        self.assertIn('"extra/nvidia-utils"', state.read_text())


if __name__ == "__main__":
    unittest.main()
