"""Create a reproducible public research archive with explicit allowed inputs."""

import hashlib
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CONTENTS = """
docs/OLDER.md
scripts/older.py
scripts/older_external.py
scripts/older_provenance.py
scripts/older_archive.py
scripts/dayzero_czech.py
tests/test_older.py
data/dayzero/weekly.json
data/dayzero/daily.json
data/older/czech.json
data/older/literature.json
data/older/provenance.json
data/older/external.json
data/raw/older/provenance/pv-method.pdf
data/raw/older/provenance/pv-index.html
data/raw/older/provenance/pv-verification.json
data/raw/older/provenance/pv-schema.json
data/raw/older/provenance/pv-former-schema.json
data/raw/older/external/ons.xlsx
data/raw/older/external/ons.html
data/raw/older/external/netherlands.pdf
data/raw/older/external/netherlands-methods.pdf
data/raw/older/norway/bmjph-4-1-s002.docx
""".split()


def write(dest):
    manifest = ""
    with zipfile.ZipFile(dest, "w") as archive:

        def add(name, blob):
            entry = zipfile.ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            archive.writestr(entry, blob, compress_type=zipfile.ZIP_DEFLATED)

        for name in sorted(CONTENTS):
            f = ROOT / name
            allowed = (
                (ROOT / "data/raw/older").resolve()
                if name.startswith("data/raw/older/")
                else ROOT
            )
            assert not f.is_symlink() and f.resolve().is_relative_to(allowed)
            blob = f.read_bytes()
            manifest += f"{hashlib.sha256(blob).hexdigest()}  {name}\n"
            add(name, blob)
        add("SHA256SUMS", manifest.encode())


if __name__ == "__main__":
    write(sys.argv[1])
