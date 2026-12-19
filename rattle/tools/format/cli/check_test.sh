#!/bin/bash
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Run on copies. In particular, a late option must never cause an earlier file to be written.
set -euo pipefail
formatter=$(realpath "$1")
cd "$TEST_TMPDIR"

refuse() {
    if "$formatter" "$@" 2>errors; then
        echo "unexpected success: $*" >&2
        exit 1
    else
        test "$?" -eq 1
    fi
}

printf '  // Alone.' > original
printf '// Alone.\n' > tidy.rt
cp original first.rt
cp original 'other file.rt'
refuse first.rt --check tidy.rt 'other file.rt'
cmp original first.rt
cmp original 'other file.rt'
printf '%s\n' 'error: first.rt: needs formatting' 'error: other file.rt: needs formatting' > expected
cmp expected errors

refuse first.rt --chek
cmp original first.rt
grep -Fq 'unknown option' errors
refuse --check
grep -Fq 'usage:' errors

# After the separator, even a file named exactly like the option is a path.
cp original ./--check
refuse --check -- --check
cmp original ./--check
"$formatter" first.rt -- --check
cmp tidy.rt first.rt
cmp tidy.rt ./--check
"$formatter" --check first.rt tidy.rt -- --check

# A syntax error should keep its diagnostic and not hide failures in other files.
printf 'fn f() {} fn g() { let }' > broken.rt
refuse --check broken.rt 'other file.rt'
grep -Fq 'broken.rt: line 1: syntax error' errors
grep -Fq 'other file.rt: needs formatting' errors
cmp original 'other file.rt'
