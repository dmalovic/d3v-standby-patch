#!/usr/bin/env python3
"""
d3v_standby_patch.py - change the auto-standby timeout of ADAM Audio D3V speakers.

Unofficial. Not made, checked or supported by ADAM Audio. Use at your own risk.

The D3V goes to standby after 20 minutes without an input signal. In firmware 1.7
(file D3V_MCU+DSP_V1_7_RC4.bin, shipped inside ADAM's "D3V Updater" for macOS and
Windows) that limit is one 32-bit number. This script makes a copy of YOUR OWN firmware
file with a new limit. It does not include or download any ADAM software.

How the number works:
  - The app image is linked at flash address 0x2000 (a bootloader sits below it).
  - Timer0 ticks 10,000 times a second.
  - The idle check at address 0x416C does:  if (now - idle_start) > LIMIT: standby()
  - LIMIT is loaded from the literal at address 0x41C8 = file offset 0x21C8.
  - Stock LIMIT = 12,000,000 ticks = 20 minutes. The tick counter is 32-bit, so the
    largest useful value is about 119 hours.

Usage (use "py" instead of "python3" on Windows):
  python3 d3v_standby_patch.py --hours 4                  # write a patched .bin here
  python3 d3v_standby_patch.py --hours 4 --make-updater   # also build a patched copy of
                                                          # ADAM's updater (macOS or Windows)
  python3 d3v_standby_patch.py --minutes 90 --input path/to/D3V_MCU+DSP_V1_7_RC4.bin
  python3 d3v_standby_patch.py --info some_file.bin       # show the timeout inside a file

Python 3.8+, no extra packages.
"""
import argparse
import glob
import hashlib
import os
import shutil
import struct
import subprocess
import sys

FW_NAME = "D3V_MCU+DSP_V1_7_RC4.bin"
FW_REL = os.path.join("resources", "firmware", FW_NAME)   # inside the updater's resource folder
MAC_FW_REL = os.path.join("Contents", "Resources", FW_REL)
WIN_EXE = "D3V Updater.exe"

STOCK_SHA256 = "f2486dae4ef2399db12fcb255eeab227e1533bf1eed96c9a2eaa3ef822388a38"
STOCK_SIZE = 22124
OFFSET = 0x21C8            # literal pool word read by the idle check
LDR_OFFSET = 0x216C        # "ldr r1, [pc, #0x58]" that loads it (Thumb 0x4916)
STOCK_TICKS = 12_000_000   # 20 minutes at 10 kHz
TICKS_PER_SEC = 10_000
MIN_TICKS = 60 * TICKS_PER_SEC   # 1 minute
MAX_TICKS = 0xFFFFFFFE           # 32-bit counter, about 119.3 hours

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")


def fail(msg):
    sys.exit("refusing: " + msg)


def describe(ticks):
    s = ticks / TICKS_PER_SEC
    return f"{s / 3600:g} h" if s >= 3600 else f"{s / 60:g} min"


# ---------------------------------------------------------------- finding ADAM's updater

def windows_install_dirs():
    """Folders where ADAM's Windows installer may have put "D3V Updater.exe"."""
    dirs = []
    try:
        import winreg
        roots = [(winreg.HKEY_CURRENT_USER, 0), (winreg.HKEY_LOCAL_MACHINE, 0),
                 (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY)]
        base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
        for root, flag in roots:
            try:
                with winreg.OpenKey(root, base, 0, winreg.KEY_READ | flag) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        try:
                            with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                                name = winreg.QueryValueEx(sub, "DisplayName")[0]
                                if "D3V Updater" not in str(name):
                                    continue
                                for value in ("InstallLocation", "UninstallString"):
                                    try:
                                        v = str(winreg.QueryValueEx(sub, value)[0]).strip().strip('"')
                                    except OSError:
                                        continue
                                    if v:
                                        dirs.append(v if value == "InstallLocation" else os.path.dirname(v))
                        except OSError:
                            continue
            except OSError:
                continue
    except ImportError:
        pass
    for env in ("LOCALAPPDATA", "ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if os.environ.get(env):
            dirs.append(os.path.join(os.environ[env], "D3V Updater"))
    return dirs


def find_updater():
    """Return (kind, path) of an installed ADAM updater, or (None, None)."""
    if IS_MAC:
        for app in ("/Applications/D3V Updater.app", os.path.expanduser("~/Applications/D3V Updater.app")):
            if os.path.isfile(os.path.join(app, MAC_FW_REL)):
                return "mac", app
    if IS_WIN:
        for d in windows_install_dirs():
            if os.path.isfile(os.path.join(d, FW_REL)) and os.path.isfile(os.path.join(d, WIN_EXE)):
                return "win", d
    return None, None


def firmware_in(kind, path):
    return os.path.join(path, MAC_FW_REL if kind == "mac" else FW_REL)


# ---------------------------------------------------------------- checking and patching

def read_timeout(data):
    """Return (ticks, is_stock) if data is stock 1.7 RC4 or a copy patched by this script."""
    if len(data) != STOCK_SIZE or data[LDR_OFFSET:LDR_OFFSET + 2] != b"\x16\x49":
        return None, False
    ticks = struct.unpack_from("<I", data, OFFSET)[0]
    probe = bytearray(data)
    struct.pack_into("<I", probe, OFFSET, STOCK_TICKS)
    if hashlib.sha256(probe).hexdigest() != STOCK_SHA256:
        return None, False
    return ticks, ticks == STOCK_TICKS


def build_mac_updater(app_src, fw_file, tag):
    app = os.path.abspath(f"D3V Updater (standby {tag}).app")
    if os.path.exists(app):
        shutil.rmtree(app)
    run = lambda *cmd: subprocess.run(cmd, check=True)
    run("ditto", app_src, app)                                # copy; the original stays untouched
    shutil.copyfile(fw_file, os.path.join(app, MAC_FW_REL))   # same file name, patched bytes
    run("xattr", "-dr", "com.apple.quarantine", app)         # only on the copy
    run("codesign", "--force", "--deep", "--sign", "-", app)  # ad-hoc: the file swap breaks ADAM's seal
    run("codesign", "--verify", "--deep", "--strict", app)
    print(f"built        {app}")
    print("next         plug the D3V straight into the Mac (no dock or hub), open that app, follow its steps.")


def build_win_updater(dir_src, fw_file, tag):
    dst = os.path.abspath(f"D3V Updater (standby {tag})")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    # Copy the whole install folder; the original stays untouched. The updater finds its
    # firmware in resources\firmware next to its .exe, so the copy flashes the patched file.
    shutil.copytree(dir_src, dst, ignore=shutil.ignore_patterns("uninstall.exe", "Uninstall*.exe"))
    shutil.copyfile(fw_file, os.path.join(dst, FW_REL))
    print(f"built        {dst}")
    print(f'next         plug the D3V straight into the PC (no dock or hub), run "{WIN_EXE}" in that folder,')
    print("             follow its steps.")


def main():
    ap = argparse.ArgumentParser(description="Change the ADAM Audio D3V auto-standby timeout (unofficial).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--hours", type=float, help="new timeout in hours, for example 4")
    g.add_argument("--minutes", type=float, help="new timeout in minutes, for example 90")
    g.add_argument("--info", metavar="FILE", help="only show the timeout inside a firmware file")
    ap.add_argument("--input", help=f"stock {FW_NAME} (default: the copy inside ADAM's installed updater)")
    ap.add_argument("--output", help="where to write the patched .bin (default: current folder)")
    ap.add_argument("--make-updater", action="store_true",
                    help="also build a copy of ADAM's updater that flashes the patched file (macOS, Windows)")
    ap.add_argument("--updater", help="path to ADAM's updater (macOS: the .app, Windows: its install folder)")
    ap.add_argument("--mac-app", action="store_true", help=argparse.SUPPRESS)   # old name of --make-updater
    a = ap.parse_args()

    if a.info:
        data = open(a.info, "rb").read()
        ticks, is_stock = read_timeout(data)
        if ticks is None:
            fail(f"{a.info} is neither stock 1.7 RC4 nor a copy patched by this script.")
        print(f"{a.info}: auto-standby after {describe(ticks)}" + ("  (stock)" if is_stock else "  (patched)"))
        return

    kind, upd = (None, None)
    if a.updater:
        upd = os.path.abspath(a.updater)
        kind = "mac" if upd.rstrip("/").endswith(".app") else "win"
        if not os.path.isfile(firmware_in(kind, upd)):
            fail(f"no {FW_NAME} inside {upd}.")
    elif a.make_updater or a.mac_app or not a.input:
        kind, upd = find_updater()

    src = a.input or (firmware_in(kind, upd) if upd else FW_NAME)
    if not os.path.isfile(src):
        fail(f"cannot find {FW_NAME}. Install ADAM's D3V Updater (macOS or Windows), "
             f"or pass --input with the path to the file.")

    stock = open(src, "rb").read()
    if len(stock) != STOCK_SIZE or hashlib.sha256(stock).hexdigest() != STOCK_SHA256:
        ticks, _ = read_timeout(stock)
        if ticks is not None:
            fail(f"{src} was already patched ({describe(ticks)}). Start from the stock file.")
        fail(f"{src} is not the stock 1.7 RC4 image this patch was made for "
             f"(sha256 {hashlib.sha256(stock).hexdigest()}).")
    if stock[LDR_OFFSET:LDR_OFFSET + 2] != b"\x16\x49":
        fail("the instruction that loads the limit is not where expected.")
    old = struct.unpack_from("<I", stock, OFFSET)[0]
    if old != STOCK_TICKS:
        fail(f"value at {OFFSET:#x} is {old}, expected {STOCK_TICKS}.")

    seconds = a.hours * 3600 if a.hours is not None else a.minutes * 60
    ticks = int(round(seconds * TICKS_PER_SEC))
    if not MIN_TICKS <= ticks <= MAX_TICKS:
        fail(f"{describe(ticks)} is outside 1 min to {describe(MAX_TICKS)}.")

    data = bytearray(stock)
    struct.pack_into("<I", data, OFFSET, ticks)
    tag = describe(ticks).replace(" ", "")
    out = a.output or f"D3V_MCU+DSP_V1_7_RC4_standby-{tag}.bin"
    with open(out, "wb") as f:
        f.write(data)

    changed = [i for i in range(len(stock)) if stock[i] != data[i]]
    print(f"read         {src}")
    print(f"timeout      {describe(old)} -> {describe(ticks)}  ({old} -> {ticks} ticks)")
    print(f"bytes @{OFFSET:#06x} {stock[OFFSET:OFFSET + 4].hex(' ')} -> {data[OFFSET:OFFSET + 4].hex(' ')}")
    print(f"changed      {len(changed)} byte(s): {', '.join(hex(i) for i in changed)}")
    print(f"wrote        {out}  (sha256 {hashlib.sha256(data).hexdigest()})")

    if a.make_updater or a.mac_app:
        if not upd:
            fail("cannot find ADAM's D3V Updater here. It exists for macOS and Windows only. "
                 "Pass --updater if it is installed somewhere else, or copy the patched .bin "
                 "to a Mac or Windows PC and run this script there.")
        if kind == "mac":
            if not IS_MAC:
                fail("a macOS updater copy can only be built on macOS.")
            build_mac_updater(upd, out, tag)
        else:
            build_win_updater(upd, out, tag)


if __name__ == "__main__":
    main()
