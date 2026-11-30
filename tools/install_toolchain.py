"""Install the tested MoonBit release into a new, isolated directory.

No user PATH or existing MoonBit installation is changed. CI uses this script.
Checksums were verified against the official binary release and core archive.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

VERSION = "1.0.0-rc1+3c0520448"
BASE = "https://cli.moonbitlang.com"
ARCHIVES = {
    "Windows": ("moonbit-windows-x86_64.zip", "6f2d0b32a2327decbcee14b39bd037c831ab055b6faf5bb9d1afe5db28fda0ab"),
    "Linux": ("moonbit-linux-x86_64.tar.gz", "113527a9037fe12e463e6ac1e7698116bf703730243096328e4ac7e2774307c0"),
}
CORE_SHA256 = "77e1b9c73a9aba7bfa7a5c06687ba7ab2335305c8328e168bdc25d9f6237a08c"


def download(url, target, expected):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response, target.open("wb") as output:
                shutil.copyfileobj(response, output)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if digest != expected:
                raise ValueError(f"Checksum mismatch: {target.name}: {digest}")
            return
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2)


def unpack(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                path = (destination / member.filename).resolve()
                if not path.is_relative_to(destination.resolve()):
                    raise ValueError("Archive path escapes installation directory")
            bundle.extractall(destination)
    else:
        with tarfile.open(archive) as bundle:
            bundle.extractall(destination, filter="data")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    destination = args.destination.resolve()
    if destination.exists() and any(destination.iterdir()):
        parser.error("choose an empty installation directory; existing toolchains are left intact")
    if platform.machine().lower() not in ("amd64", "x86_64") or platform.system() not in ARCHIVES:
        parser.error("this installer supports Windows/Linux x86_64 only")
    filename, checksum = ARCHIVES[platform.system()]
    version = VERSION.replace("+", "%2B")
    with tempfile.TemporaryDirectory(prefix="moonpv-toolchain-") as temporary:
        folder = Path(temporary)
        print("Downloading pinned MoonBit " + VERSION, flush=True)
        download(f"{BASE}/binaries/{version}/{filename}", folder / filename, checksum)
        download(f"{BASE}/cores/core-{version}.zip", folder / "core.zip", CORE_SHA256)
        unpack(folder / filename, destination)
        unpack(folder / "core.zip", destination / "lib")
    if os.name != "nt":
        # The official Unix installer explicitly restores these permissions;
        # the release tarball does not mark every executable as executable.
        for executable in [*(destination / "bin").iterdir(), destination / "bin" / "internal" / "tcc"]:
            executable.chmod(executable.stat().st_mode | 0o111)
        (destination / "bin" / "moonx").symlink_to("moon")
    environment = dict(os.environ, MOON_HOME=str(destination))
    environment["PATH"] = str(destination / "bin") + os.pathsep + environment["PATH"]
    executable = destination / "bin" / ("moon.exe" if os.name == "nt" else "moon")
    report = json.loads(subprocess.check_output([str(executable), "version", "--all", "--json"],
                                                cwd=destination, env=environment))
    compiler = next(item["version"].split()[0] for item in report["items"] if item["name"] == "moonc")
    if compiler != "v" + VERSION:
        raise SystemExit(f"Expected moonc v{VERSION}, got {compiler}")
    subprocess.run([str(executable), "bundle", "--all"], cwd=destination / "lib" / "core", env=environment, check=True)
    subprocess.run([str(executable), "version", "--all"], env=environment, check=True)
    print("Set MOON_HOME to", destination, "and add its bin directory to PATH.")


if __name__ == "__main__":
    main()
