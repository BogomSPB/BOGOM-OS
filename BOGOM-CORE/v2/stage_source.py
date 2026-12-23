"""Verify a pinned source bundle and copy it into a new private directory."""
import argparse
import hashlib
import hmac
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import stat
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

MAX_TOTAL = 32 * 1024 * 1024
MAX_FILE = 4 * 1024 * 1024
MAX_MANIFEST = 512 * 1024
MAX_FILES = 1024
FORMAT = "bogom.core.source-stage/v1"
HEX = re.compile(r"[0-9a-f]{64}")
SEGMENT = re.compile(r"[A-Za-z0-9_.-]{1,120}")
RESERVED = {".git", ".env", ".venv", "__pycache__", "runtime_state", "local_state",
            "private", "secrets", "credentials", "profiles"}
EXTENSIONS = {".py", ".md", ".txt", ".json", ".yaml", ".yml", ".sh", ".toml", ".cfg", ".sha256"}


def _bounded(path, limit):
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name}: size limit exceeded")
    return data


def _check_digest(value, data):
    if (not isinstance(value, str) or not HEX.fullmatch(value)
            or not hmac.compare_digest(value, hashlib.sha256(data).hexdigest())):
        raise ValueError("SHA-256 mismatch")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = value
    return result


def _paths(files):
    prefixes = {}
    for name in files:
        if len(name) > 400:
            raise ValueError("unsupported source path")
        parts = name.split("/")
        if any(not SEGMENT.fullmatch(p) or p in {".", ".."} or p.endswith(".")
               or p.casefold() in RESERVED for p in parts):
            raise ValueError("unsupported source path")
        leaf = Path(parts[-1])
        if leaf.name not in {"LICENSE", ".gitignore"} and leaf.suffix not in EXTENSIONS:
            raise ValueError("unsupported source file type")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            state = (prefix, i == len(parts))
            if prefixes.setdefault(prefix.casefold(), state) != state:
                raise ValueError("colliding source paths")


def read_manifest(manifest, manifest_sha256):
    data = _bounded(manifest, MAX_MANIFEST)
    _check_digest(manifest_sha256, data)
    spec = json.loads(data, object_pairs_hook=_unique_pairs)
    if (not isinstance(spec, dict) or set(spec) != {"format", "archive_sha256", "files"}
            or spec["format"] != FORMAT or not isinstance(spec["files"], dict)
            or not 1 <= len(spec["files"]) <= MAX_FILES):
        raise ValueError("invalid source manifest")
    files = spec["files"]
    _paths(files)

    return spec


def stage(archive, manifest, manifest_sha256, destination):
    """The existing destination parent must be an owner-controlled directory."""
    spec = read_manifest(manifest, manifest_sha256)
    files = spec["files"]
    # Hash and open the same immutable bytes; never run code from the bundle.
    blob = _bounded(archive, MAX_TOTAL)
    _check_digest(spec["archive_sha256"], blob)
    verified = {}
    with ZipFile(BytesIO(blob)) as z:
        infos = z.infolist()
        if len(infos) != len(files) or {i.filename for i in infos} != files.keys():
            raise ValueError("archive members don't match the approved file list")
        if sum(i.file_size for i in infos) > MAX_TOTAL:
            raise ValueError("uncompressed size limit exceeded")
        for info in infos:
            kind = stat.S_IFMT(info.external_attr >> 16)
            if (info.filename != info.orig_filename or info.is_dir()
                    or kind not in {0, stat.S_IFREG} or info.flag_bits & 1
                    or info.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                    or info.file_size > MAX_FILE):
                raise ValueError("unexpected archive member metadata")
            with z.open(info) as f:
                content = f.read(MAX_FILE + 1)
            if len(content) != info.file_size:
                raise ValueError("archive member size mismatch")
            _check_digest(files[info.filename], content)
            verified[info.filename] = content

    destination.mkdir(mode=0o700, exist_ok=False)
    try:
        for name, content in sorted(verified.items()):
            target = destination.joinpath(*name.split("/"))
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(content)
    except OSError:
        shutil.rmtree(destination)
        raise
    return {"status": "staged_only", "files": len(verified),
            "archive_sha256": spec["archive_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        result = stage(args.archive, args.manifest, args.manifest_sha256, args.destination)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Source not staged: {exc}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
