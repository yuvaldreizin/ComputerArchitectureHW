#!/usr/bin/env python3
"""Freeze the hidden test suite: write test_manifest.sha256 with the SHA-256
of EVERY file under validation/private/ (except the manifest itself), in
sha256sum format ("<hash>  <relpath>", forward slashes, sorted), then print
the manifest hash (SHA-256 of test_manifest.sha256)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_all import manifest_entries, sha256_file

mpath = os.path.join(HERE, "test_manifest.sha256")
entries = manifest_entries()
with open(mpath, "w", encoding="utf-8", newline="\n") as f:
    for rel, h in entries:
        f.write("%s  %s\n" % (h, rel))
print("frozen files: %d" % len(entries))
print("manifest hash (sha256 of test_manifest.sha256): %s" % sha256_file(mpath))
