"""Select a local Pulse toolchain and describe the difference between actual tools and pins."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "stack.lock.json"
PINS = json.loads(LOCK.read_text())
SDK = PINS["bloodshot"]
STACK = ROOT / ".build" / "stack" / (SDK["revision"][:7] + "-" + PINS["bleed"]["revision"][:7])


def configure():
    """Respect a custom SDK. A regular checkout can also use the original SDK install."""
    if STACK.is_dir():
        os.environ.setdefault("BLOODSHOT_SDK", str(STACK / "sdk"))
        os.environ.setdefault("BLEED_CLI", str(STACK / "bin/bleed"))
        if Path(os.environ["BLOODSHOT_SDK"]).resolve() == (STACK / "sdk").resolve():
            folder = str(STACK / "bin")
            paths = os.environ.get("PATH", "").split(os.pathsep)
            os.environ["PATH"] = os.pathsep.join([folder, *(p for p in paths if p != folder)])
            os.environ.setdefault("BLOODSHOT_PROJECT_RENDER", str(STACK / "sdk/target/project_render"))
    return Path(os.environ.get("BLOODSHOT_SDK", Path.home() / ".local/lib/bloodshot-0.1.1-dev.c069a6e/sdk"))


def report():
    root = configure()
    data = {"pins": PINS, "sdk": str(root)}
    pin = root / "scripts/BLOOD_SHA"
    data["sdkBloodRevision"] = pin.read_text().strip() if pin.is_file() else None
    for name, cmd in (("bloodshot", "bloodshot"), ("bleed", os.environ.get("BLEED_CLI", "bleed"))):
        binary = shutil.which(cmd)
        data[name] = None if not binary else {
            "path": binary,
            "version": subprocess.check_output([binary, "--version"], text=True, timeout=10).strip(),
        }
    return data


if __name__ == "__main__":
    if sys.argv[1:] == ["--sdk"]:
        print(configure())
    elif sys.argv[1:]:
        sys.exit("Usage: python3 stack.py [--sdk]")
    else:
        print(json.dumps(report(), indent=2))
