#!/usr/bin/env python3
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

"""Check local Rattle prerequisites without executing any tools or fetching files."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parents[2]
GIB = 1024**3
GB = 1000**3
# These are checkout landmarks, not a file integrity check.
SOURCES = ("rattle/bootstrap.sh", "rattle/bootstrap/steps.sh", "antt/Cargo.toml",
           "antt/Cargo.lock", "antt/rust-toolchain.toml", "x86-model/x86/antt/X86/Base/Bits.antt")
EDITOR = ("tools/rattle-lsp/server.py", "tools/rattle-lsp/outline.py", "tools/rattle-display/align.py")
TOOLS = ("rustup", "cargo", "gcc", "sha256sum", "realpath", "install", "env", "diff",
         "awk", "sed", "grep", "find", "xargs")


def read(path):
    try:
        return Path(path).read_text(encoding="ascii", errors="replace")
    except OSError:
        return ""


def avx2(cpuinfo):
    flags = [line.partition(":")[2].split() for line in cpuinfo.splitlines()
             if line.partition(":")[0].strip() == "flags"]
    cpus = sum(line.partition(":")[0].strip() == "processor" for line in cpuinfo.splitlines())
    if not flags or (cpus and len(flags) != cpus):
        return None
    return all("avx2" in row for row in flags)


def memory(linux):
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGESIZE")
        if pages <= 0 or page_size <= 0:
            return None
        size = pages * page_size
    except (AttributeError, ValueError, OSError):
        return None
    if linux:
        for file in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
            limit = read(file).strip()
            if limit.isdecimal():
                size = min(size, int(limit))
    return size if size > 0 else None


def inspect_host(root):
    if hasattr(os, "uname"):
        name, _, _, _, arch = os.uname()
    else:
        name, arch = os.name, os.environ.get("PROCESSOR_ARCHITECTURE", "unknown")
    linux = name == "Linux"
    # Skip relative PATH entries. Never run a checkout's version probes.
    path = os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))
    available = {tool for tool in (*TOOLS, "bazel") if path and shutil.which(tool, path=path)}
    if os.access("/bin/bash", os.X_OK) and Path("/bin/bash").is_file():
        available.add("/bin/bash")
    try:
        free = shutil.disk_usage(root / "rattle").free
    except OSError:
        free = None
    return dict(system=name, machine=arch, cpus=os.cpu_count(),
                avx2=avx2(read("/proc/cpuinfo")) if linux else None,
                memory_bytes=memory(linux), free_bytes=free,
                python=list(sys.version_info[:2]), tools=sorted(available),
                files=[p for p in (*SOURCES, *EDITOR) if (root / p).is_file()])


def assess(host):
    native, editor = [], []
    files, tools = set(host["files"]), set(host["tools"])
    if host["system"] != "Linux" or host["machine"].lower() not in ("x86_64", "amd64"):
        native.append("Use an x86-64 Linux host or VM exposing AVX2.")
    elif host["avx2"] is False:
        native.append("AVX2 is missing on at least one reported CPU. Use an AVX2-capable host or VM.")
    elif host["avx2"] is None:
        native.append("AVX2 support is unknown. Check the Linux CPU flags before building.")
    if host["memory_bytes"] is None or host["memory_bytes"] < 32 * GIB:
        native.append("Confirm the source build has its recommended 32 GiB of memory.")
    if host["free_bytes"] is None or host["free_bytes"] < 10 * GB:
        native.append("Confirm about 10 GB free on the checkout volume before starting.")
    missing = sorted(set(SOURCES) - files)
    if missing:
        native.append("Use a complete checkout. Missing " + ", ".join(missing))
    missing = sorted(set(TOOLS + ("/bin/bash",)) - tools)
    if missing:
        native.append("Install or check the executable paths for " + ", ".join(missing))
    if tuple(host["python"]) < (3, 9):
        editor.append("Use Python 3.9 or later.")
    missing = sorted(set(EDITOR) - files)
    if missing:
        editor.append("Restore the editor files " + ", ".join(missing))

    checks = ["Confirm network access, Bash 4.4+ at /bin/bash and GNU coreutils 8.31+.",
              "The published 4–6 hour build estimate uses 12 cores. Full tests allow 100 GB of disk."]
    if "bazel" not in tools:
        checks.append("Install Bazelisk as bazel to run examples and tests.")
    else:
        checks.append("Confirm bazel is Bazelisk before running examples and tests.")
    return dict(host=host, bootstrap_issues=native, editor_issues=editor, reminders=checks,
                bootstrap_commands=[] if native else [
                    "cd rattle", "(cd ../antt && rustup target add x86_64-unknown-linux-musl)",
                    "./bootstrap.sh"],
                editor_commands=[] if editor else [
                    "python3 tools/rattle-lsp/server.py --help",
                    "python3 tools/rattle-display/align.py --help"])


def capacity(value, divisor, units):
    return "unknown" if value is None else f"{value / divisor:.2f} {units}"


def show(report):
    h = report["host"]
    feature = {None: "unknown", True: "yes", False: "no"}[h["avx2"]]
    print(f"{h['system']} {h['machine']} | {h['cpus'] or 'unknown'} logical CPUs | "
          f"AVX2 {feature}")
    print("Memory", capacity(h["memory_bytes"], GIB, "GiB"), "| Disk free",
          capacity(h["free_bytes"], GB, "GB"), "| Python", ".".join(map(str, h["python"])))
    for mode, title in [("editor", "Editor and diagnostics"), ("bootstrap", "Native bootstrap")]:
        issues = report[mode + "_issues"]
        print("\n" + title + (" — needs attention" if issues else " — local probes passed"))
        for item in issues + report[mode + "_commands"]:
            print("  " + item)
    print("\nManual checks and estimates")
    for item in report["reminders"]:
        print("  " + item)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print both profiles as JSON")
    parser.add_argument("--editor", action="store_true", help="base exit status only on editor checks")
    args = parser.parse_args()
    report = assess(inspect_host(ROOT))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        show(report)
    return int(bool(report["editor_issues" if args.editor else "bootstrap_issues"]))


if __name__ == "__main__":
    sys.exit(main())
