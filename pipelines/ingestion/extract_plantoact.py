"""Fetch selected PLANtoACT V2.0.0 files or its complete archive.

The lightweight path extracts summary CSVs and region notes by byte range. The
full path supports resumable downloads up to 5 GiB, verifies the published
archive MD5, and extracts supported regional Parquet, CSV, and documentation
members with ZIP CRC32 and member SHA-256 provenance.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib
import zipfile


RECORD_ID = "22671729"
RECORD_API = f"https://zenodo.org/api/records/{RECORD_ID}"
ARCHIVE_NAME = "t2.2-building-stock.zip"
PILOTS = ("deu", "fra", "ita", "por", "rou")
DEFAULT_MEMBERS = ("summary-final.csv", "README-Data.md")
ARCHIVE_MEMBERS = (
    "README-Data.md",
    "global_buildings.parquet",
    "local_buildings.parquet",
    "service_buildings.parquet",
    "summary-residential.csv",
    "summary-service.csv",
    "summary-final.csv",
)
RANGE_RETRIES = 4
MAX_ARCHIVE_BYTES = 5 * 1024**3
DOWNLOAD_SEGMENT_BYTES = 32 * 1024**2
DEFAULT_ARCHIVE_PATH = Path("datasets/raw/plantoact/v2.0.0/t2.2-building-stock.zip")
USER_AGENT = "EuropeanBuildingStockCarbonAtlas/0.1 (reproducible research ingestion)"


class SourceError(RuntimeError):
    """Raised when source metadata or a ranged archive member is invalid."""


def _request(
    url: str,
    byte_range: tuple[int, int] | None = None,
    total_size: int | None = None,
) -> tuple[bytes, dict[str, str]]:
    headers = {"User-Agent": USER_AGENT}
    if byte_range:
        headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
    request = urllib.request.Request(url, headers=headers)
    last_error: Exception | None = None
    for attempt in range(RANGE_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = response.read()
                response_headers = {key.lower(): value for key, value in response.headers.items()}
                if byte_range and response.status != 206:
                    raise SourceError(f"Range request returned HTTP {response.status}, expected 206")
                if byte_range:
                    expected = byte_range[1] - byte_range[0] + 1
                    if len(payload) != expected:
                        raise SourceError(f"Range returned {len(payload)} bytes, expected {expected}")
                if byte_range:
                    content_range = response_headers.get("content-range", "")
                    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                    expected_range = (*byte_range, total_size) if total_size is not None else None
                    if not match or (expected_range is not None and tuple(map(int, match.groups())) != expected_range):
                        raise SourceError(f"Unexpected Content-Range header: {content_range!r}")
                return payload, response_headers
        except (TimeoutError, urllib.error.URLError, SourceError) as exc:
            last_error = exc
            if attempt + 1 == RANGE_RETRIES:
                break
    raise SourceError(f"Unable to fetch {url}: {last_error}")


def discover_archive() -> dict[str, object]:
    payload, _ = _request(RECORD_API)
    record = json.loads(payload)
    metadata = record.get("metadata", {})
    if metadata.get("version") != "V2.0.0":
        raise SourceError(f"Unexpected PLANtoACT release: {metadata.get('version')!r}")
    archive = next((item for item in record.get("files", []) if item.get("key") == ARCHIVE_NAME), None)
    if not archive:
        raise SourceError(f"{ARCHIVE_NAME} is missing from Zenodo record {RECORD_ID}")
    content_url = archive.get("links", {}).get("self")
    if not isinstance(content_url, str) or not content_url.startswith("https://zenodo.org/api/records/"):
        raise SourceError("Zenodo returned an unexpected archive content URL")
    return {
        "title": metadata.get("title"),
        "version": metadata.get("version"),
        "doi": f"10.5281/zenodo.{RECORD_ID}",
        "size": archive.get("size"),
        "checksum": archive.get("checksum"),
        "content_url": content_url,
    }


def _download_segment(
    url: str,
    start: int,
    end: int,
    total_size: int,
    path: Path,
    attempts: int = 8,
) -> int:
    expected_size = end - start + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(attempts):
        existing_size = path.stat().st_size if path.exists() else 0
        if existing_size > expected_size:
            raise SourceError(f"Partial download exceeds expected range: {path}")
        if existing_size == expected_size:
            return existing_size
        range_start = start + existing_size
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Range": f"bytes={range_start}-{end}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                if response.status != 206:
                    raise SourceError(f"Archive range returned HTTP {response.status}, expected 206")
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
                expected_range = (range_start, end, total_size)
                if not match or tuple(map(int, match.groups())) != expected_range:
                    raise SourceError(f"Unexpected Content-Range header: {content_range!r}")
                with path.open("ab") as output:
                    while chunk := response.read(1024 * 1024):
                        output.write(chunk)
            if path.stat().st_size == expected_size:
                return expected_size
        except (TimeoutError, urllib.error.URLError, SourceError, OSError) as exc:
            if attempt + 1 == attempts:
                raise SourceError(f"Unable to download archive range {range_start}-{end}: {exc}") from exc
        time.sleep(min(2**attempt, 30))
    raise SourceError(f"Archive range {start}-{end} did not reach its expected length")


def _md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_archive_locked(
    output_path: Path = DEFAULT_ARCHIVE_PATH,
    workers: int = 8,
    segment_size: int = DOWNLOAD_SEGMENT_BYTES,
) -> dict[str, object]:
    """Download and verify the complete source archive using resumable ranges."""
    if workers < 1 or workers > 32:
        raise SourceError("Download workers must be between 1 and 32")
    if segment_size < 1024 * 1024:
        raise SourceError("Download segments must be at least 1 MiB")
    source = discover_archive()
    total_size = int(source["size"])
    if total_size > MAX_ARCHIVE_BYTES:
        raise SourceError(
            f"Archive size {total_size} exceeds the configured 5 GiB download limit"
        )
    checksum = str(source.get("checksum", ""))
    if not checksum.startswith("md5:"):
        raise SourceError("Zenodo did not provide the MD5 checksum required for archive verification")
    expected_md5 = checksum.removeprefix("md5:").lower()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists() and output_path.stat().st_size == total_size:
        digest = _md5_file(output_path)
        if digest == expected_md5:
            result = {
                "source": source,
                "path": str(output_path),
                "bytes": total_size,
                "md5": digest,
                "integrity": "full_archive_md5_verified",
            }
            output_path.with_name("archive-integrity.json").write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8"
            )
            return result

    parts_dir = output_path.with_name(output_path.name + ".parts")
    parts_dir.mkdir(parents=True, exist_ok=True)
    ranges = [
        (start, min(start + segment_size, total_size) - 1)
        for start in range(0, total_size, segment_size)
    ]

    def fetch(item: tuple[int, tuple[int, int]]) -> tuple[int, int]:
        index, (start, end) = item
        part_path = parts_dir / f"{index:05d}.part"
        size = _download_segment(str(source["content_url"]), start, end, total_size, part_path)
        print(f"Downloaded archive segment {index + 1}/{len(ranges)}", file=sys.stderr, flush=True)
        return index, size

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(fetch, enumerate(ranges)))

    assembling_path = output_path.with_name(output_path.name + ".assembling")
    with assembling_path.open("wb") as assembled:
        for index, (start, end) in enumerate(ranges):
            part_path = parts_dir / f"{index:05d}.part"
            if part_path.stat().st_size != end - start + 1:
                raise SourceError(f"Downloaded archive segment has an invalid size: {part_path.name}")
            with part_path.open("rb") as part:
                shutil.copyfileobj(part, assembled, length=4 * 1024 * 1024)
        assembled.flush()
        os.fsync(assembled.fileno())

    if assembling_path.stat().st_size != total_size:
        raise SourceError("Assembled archive size does not match Zenodo metadata")
    digest = hashlib.md5()
    with assembling_path.open("rb") as archive_file:
        for chunk in iter(lambda: archive_file.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    actual_md5 = digest.hexdigest()
    if actual_md5 != expected_md5:
        shutil.rmtree(parts_dir, ignore_errors=True)
        assembling_path.unlink(missing_ok=True)
        raise SourceError(f"Archive MD5 mismatch: expected {expected_md5}, received {actual_md5}")

    os.replace(assembling_path, output_path)
    shutil.rmtree(parts_dir)
    result = {
        "source": source,
        "path": str(output_path),
        "bytes": total_size,
        "md5": actual_md5,
        "integrity": "full_archive_md5_verified",
    }
    output_path.with_name("archive-integrity.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def download_archive(
    output_path: Path = DEFAULT_ARCHIVE_PATH,
    workers: int = 8,
    segment_size: int = DOWNLOAD_SEGMENT_BYTES,
) -> dict[str, object]:
    """Download the archive while preventing concurrent writers to its resume parts."""
    lock_path = output_path.with_name(output_path.name + ".download.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a", encoding="utf-8") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SourceError(f"Another archive download is already active for {output_path}") from exc
        return _download_archive_locked(output_path, workers, segment_size)


def extract_full_archive(
    archive_path: Path = DEFAULT_ARCHIVE_PATH,
    output_dir: Path = Path("datasets/raw/plantoact/v2.0.0"),
    regions: tuple[str, ...] = PILOTS,
) -> dict[str, object]:
    """Extract documented pilot data from a fully MD5-verified source archive."""
    if not archive_path.is_file():
        raise SourceError(f"PLANtoACT archive is missing: {archive_path}")
    if archive_path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise SourceError("Archive exceeds the configured 5 GiB extraction limit")
    for region in regions:
        if region not in PILOTS:
            raise SourceError(f"Unsupported PLANtoACT pilot code: {region}")

    integrity_path = archive_path.with_name("archive-integrity.json")
    if not integrity_path.is_file():
        raise SourceError("Full archive integrity manifest is missing; download through this pipeline first")
    integrity = json.loads(integrity_path.read_text(encoding="utf-8"))
    source = integrity.get("source", {})
    source_size = int(source.get("size", -1))
    expected_md5 = str(source.get("checksum", "")).removeprefix("md5:").lower()
    if (
        integrity.get("integrity") != "full_archive_md5_verified"
        or source.get("doi") != f"10.5281/zenodo.{RECORD_ID}"
        or source.get("version") != "V2.0.0"
        or source_size != archive_path.stat().st_size
        or not expected_md5
    ):
        raise SourceError("Archive manifest does not verify the expected PLANtoACT V2.0.0 release")
    actual_md5 = _md5_file(archive_path)
    if actual_md5 != expected_md5 or integrity.get("md5") != expected_md5:
        raise SourceError("Archive MD5 does not match the verified download manifest")

    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    missing_optional: list[str] = []
    with zipfile.ZipFile(archive_path) as archive:
        archive_names = set(archive.namelist())
        for region in regions:
            for filename in ARCHIVE_MEMBERS:
                member_path = f"t2.2-building-stock/{region}/{filename}"
                if member_path not in archive_names:
                    if filename == "local_buildings.parquet":
                        missing_optional.append(member_path)
                        continue
                    raise SourceError(f"Required source member is missing: {member_path}")
                info = archive.getinfo(member_path)
                target = output_dir / region / filename
                target.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                byte_count = 0
                with archive.open(info, "r") as source_file, target.open("wb") as target_file:
                    while chunk := source_file.read(4 * 1024 * 1024):
                        target_file.write(chunk)
                        digest.update(chunk)
                        byte_count += len(chunk)
                if byte_count != info.file_size:
                    raise SourceError(f"Extracted length mismatch for {member_path}")
                records.append(
                    {
                        "region": region,
                        "filename": filename,
                        "path": str(target),
                        "bytes": byte_count,
                        "sha256": digest.hexdigest(),
                        "zip_crc32": f"{info.CRC:08x}",
                    }
                )

    manifest: dict[str, object] = {
        "source": source,
        "archive_integrity": "full_archive_md5_verified",
        "member_integrity": "zip_crc32_verified",
        "missing_optional_members": missing_optional,
        "members": records,
    }
    (output_dir / "ingestion-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def _parse_directory(tail: bytes, archive_size: int) -> dict[str, dict[str, int | str]]:
    eocd_sig = b"PK\x05\x06"
    eocd_pos = tail.rfind(eocd_sig)
    if eocd_pos < 0 or len(tail) - eocd_pos < 22:
        raise SourceError("ZIP end-of-central-directory record is missing from downloaded tail")
    _, disk_no, cd_disk, entries_disk, entries_total, cd_size, cd_offset, comment_len = struct.unpack_from(
        "<IHHHHIIH", tail, eocd_pos
    )
    if disk_no or cd_disk or entries_disk != entries_total:
        raise SourceError("Multi-disk ZIP archives are not supported")
    if len(tail) - eocd_pos < 22 + comment_len:
        raise SourceError("ZIP comment is truncated")
    cd_start = eocd_pos - cd_size
    if (
        cd_start < 0
        or cd_offset + cd_size > archive_size
        or archive_size - len(tail) + cd_start != cd_offset
    ):
        raise SourceError("ZIP central directory does not fit within fetched tail or source archive")

    entries: dict[str, dict[str, int | str]] = {}
    pos = cd_start
    central = struct.Struct("<4s6H3I5H2I")
    for _ in range(entries_total):
        if pos + central.size > len(tail) or tail[pos : pos + 4] != b"PK\x01\x02":
            raise SourceError("Malformed ZIP central-directory entry")
        fields = central.unpack_from(tail, pos)
        filename_len, extra_len, entry_comment_len = fields[10:13]
        entry_end = pos + central.size + filename_len + extra_len + entry_comment_len
        if entry_end > len(tail):
            raise SourceError("ZIP central-directory entry extends beyond downloaded tail")
        name = tail[pos + central.size : pos + central.size + filename_len].decode("utf-8")
        entries[name] = {
            "crc32": fields[7],
            "compressed_size": fields[8],
            "uncompressed_size": fields[9],
            "compression": fields[4],
            "local_offset": fields[16],
            "filename_length": filename_len,
        }
        pos = entry_end
    return entries


def _extract_member(url: str, archive_size: int, entry: dict[str, int | str]) -> bytes:
    local_offset = int(entry["local_offset"])
    header, _ = _request(url, (local_offset, local_offset + 29), archive_size)
    if header[:4] != b"PK\x03\x04":
        raise SourceError("Malformed local ZIP header")
    _, _, _, method, _, _, _, _, _, filename_len, extra_len = struct.unpack("<IHHHHHIIIHH", header)
    if filename_len != entry["filename_length"] or method != entry["compression"]:
        raise SourceError("Local and central ZIP headers disagree")
    compressed_size = int(entry["compressed_size"])
    data_start = local_offset + 30 + filename_len + extra_len
    data_end = data_start + compressed_size - 1
    if data_end >= archive_size:
        raise SourceError("ZIP member exceeds the advertised archive size")
    compressed, _ = _request(url, (data_start, data_end), archive_size)
    method = int(entry["compression"])
    if method == 0:
        content = compressed
    elif method == 8:
        content = zlib.decompress(compressed, -zlib.MAX_WBITS)
    else:
        raise SourceError(f"Unsupported ZIP compression method {method}")
    if len(content) != int(entry["uncompressed_size"]):
        raise SourceError("Extracted member length does not match the ZIP directory")
    if zlib.crc32(content) & 0xFFFFFFFF != int(entry["crc32"]):
        raise SourceError("Extracted member failed ZIP CRC32 validation")
    return content


def extract_selected(
    output_dir: Path,
    regions: tuple[str, ...] = PILOTS,
    members: tuple[str, ...] = DEFAULT_MEMBERS,
) -> dict[str, object]:
    source = discover_archive()
    size = int(source["size"])
    url = str(source["content_url"])
    tail_size = min(size, 65_536)
    tail, _ = _request(url, (size - tail_size, size - 1), size)
    directory = _parse_directory(tail, size)
    fetched: list[tuple[str, str, dict[str, int | str]]] = []
    for region in regions:
        if region not in PILOTS:
            raise SourceError(f"Unsupported PLANtoACT pilot code: {region}")
        for member in members:
            if Path(member).name != member:
                raise SourceError(f"Member must be a file name, not a path: {member}")
            member_path = f"t2.2-building-stock/{region}/{member}"
            if member_path not in directory:
                raise SourceError(f"Source ZIP member is missing: {member_path}")
            fetched.append((region, member, directory[member_path]))

    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "source": source,
        "archive_integrity": "not_verified_full_archive_not_downloaded",
        "member_integrity": "zip_crc32_verified",
        "members": [],
    }

    def fetch(item: tuple[str, str, dict[str, int | str]]) -> dict[str, object]:
        region, filename, entry = item
        content = _extract_member(url, size, entry)
        target = output_dir / region / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        import hashlib

        return {
            "region": region,
            "filename": filename,
            "path": str(target),
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "zip_crc32": f"{int(entry['crc32']):08x}",
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(fetched) or 1)) as pool:
        manifest["members"] = list(pool.map(fetch, fetched))
    manifest_path = output_dir / "ingestion-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("datasets/raw/plantoact/v2.0.0"))
    parser.add_argument("--regions", nargs="+", choices=PILOTS, default=list(PILOTS))
    parser.add_argument("--members", nargs="+", choices=DEFAULT_MEMBERS, default=list(DEFAULT_MEMBERS))
    parser.add_argument("--discover-only", action="store_true", help="Print live Zenodo file metadata without extracting members")
    parser.add_argument(
        "--download-archive",
        nargs="?",
        const=DEFAULT_ARCHIVE_PATH,
        type=Path,
        metavar="PATH",
        help="Download the complete archive (up to 5 GiB) and verify its published MD5",
    )
    parser.add_argument(
        "--extract-archive",
        nargs="?",
        const=DEFAULT_ARCHIVE_PATH,
        type=Path,
        metavar="PATH",
        help="Extract supported regional files from the verified full archive",
    )
    parser.add_argument("--workers", type=int, default=8, help="Parallel archive range downloads (1–32)")
    args = parser.parse_args(argv)
    try:
        if args.discover_only:
            print(json.dumps(discover_archive(), indent=2))
            return 0
        if args.download_archive:
            print(json.dumps(download_archive(args.download_archive, args.workers), indent=2))
            return 0
        if args.extract_archive:
            result = extract_full_archive(args.extract_archive, args.output, tuple(args.regions))
            print(json.dumps(result, indent=2))
            return 0
        result = extract_selected(args.output, tuple(args.regions), tuple(args.members))
    except (OSError, SourceError, urllib.error.URLError, zlib.error) as exc:
        print(f"data extraction failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
