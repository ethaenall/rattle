# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import doctor


def sample(**changes):
    facts = dict(system="Linux", machine="x86_64", cpus=4, avx2=True,
                 memory_bytes=32 * doctor.GIB, free_bytes=10 * doctor.GB,
                 python=[3, 9], tools=[*doctor.TOOLS, "/bin/bash"],
                 files=[*doctor.SOURCES, *doctor.EDITOR])
    return doctor.assess({**facts, **changes})


class DoctorTests(unittest.TestCase):
    def test_minima_and_reference_core_count(self):
        report = sample()
        self.assertEqual(report["bootstrap_issues"], [])
        self.assertEqual(report["bootstrap_commands"][-1], "./bootstrap.sh")
        self.assertIn("Install Bazelisk", report["reminders"][-1])

    def test_editor_only_mac(self):
        report = sample(system="Darwin", machine="arm64", avx2=None)
        self.assertEqual(report["editor_issues"], [])
        self.assertIn("x86-64 Linux", report["bootstrap_issues"][0])
        self.assertFalse(report["bootstrap_commands"])

    def test_missing_editor(self):
        report = sample(files=doctor.SOURCES, python=[3, 8])
        self.assertEqual(len(report["editor_issues"]), 2)
        self.assertFalse(report["editor_commands"])
        self.assertFalse(report["bootstrap_issues"])

    def test_missing_checkout_and_tools(self):
        issues = sample(files=[], tools=[])["bootstrap_issues"]
        self.assertIn("antt/Cargo.lock", issues[0])
        self.assertIn("x86-model", issues[0])
        self.assertIn("rustup", issues[1])
        self.assertIn("/bin/bash", issues[1])

    def test_missing_or_insufficient_hardware(self):
        for change in (dict(machine="aarch64"), dict(avx2=None), dict(avx2=False),
                       dict(memory_bytes=None), dict(free_bytes=None),
                       dict(memory_bytes=32 * doctor.GIB - 1), dict(free_bytes=10 * doctor.GB - 1)):
            with self.subTest(change=change):
                self.assertTrue(sample(**change)["bootstrap_issues"])

    def test_exact_cpu_flags(self):
        self.assertIsNone(doctor.avx2("CPU architecture: 8"))
        self.assertIsNone(doctor.avx2("processor: 0\nflags: avx2\nprocessor: 1"))
        self.assertTrue(doctor.avx2("flags\t: avx avx2 sse\nflags: avx2"))
        self.assertFalse(doctor.avx2("flags: avx2\nflags: avx20"))

    def test_linux_container_cap(self):
        with patch.object(os, "sysconf", side_effect=[16 * 1024 ** 2, 4096], create=True):
            with patch.object(doctor, "read", side_effect=[str(12 * doctor.GIB), ""]):
                self.assertEqual(doctor.memory(True), 12 * doctor.GIB)

    def test_no_programs_started(self):
        with patch("subprocess.Popen", side_effect=AssertionError("ran a tool")):
            with patch.object(os, "get_exec_path", return_value=[".", "local/bin"]):
                facts = doctor.inspect_host(Path(__file__).resolve().parent)
        self.assertNotIn("rustup", facts["tools"])

    def test_exit_status_and_json(self):
        facts = sample(system="Darwin")["host"]
        for args, status in [([], 1), (["--editor"], 0)]:
            output = io.StringIO()
            with patch.object(sys, "argv", ["doctor", "--json", *args]), \
                    patch.object(doctor, "inspect_host", return_value=facts), \
                    contextlib.redirect_stdout(output):
                self.assertEqual(doctor.main(), status)
            self.assertEqual(json.loads(output.getvalue())["host"], facts)


if __name__ == "__main__":
    unittest.main()
