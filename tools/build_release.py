"""Build a portable ZIP and SHA-256 file from an explicit distribution manifest."""
import hashlib
import io
import os
import runpy
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = "keepsrt"
FILES = (
    "keepsrt.py",
    "README.txt",
    "LICENSE",
    "examples/recording.srt",
    "examples/keep.csv",
    "examples/expected.srt",
)


def write_complete(path, data):
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(data)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def build_release(dist):
    version = runpy.run_path(str(ROOT / f"{NAME}.py"))["__version__"]
    prefix = f"{NAME}-{version}"
    dist.mkdir(exist_ok=True)
    archive = dist / f"{prefix}.zip"
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as package:
        for item in FILES:
            entry = ZipInfo(f"{prefix}/{item}", date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            package.writestr(entry, (ROOT / item).read_bytes())
    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    write_complete(archive, data)
    write_complete(archive.with_suffix(".zip.sha256"), f"{digest}  {archive.name}\n".encode("ascii"))
    return archive


if __name__ == "__main__":
    print(build_release(ROOT / "dist").name)
