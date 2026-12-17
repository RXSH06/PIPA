"""Export an Android ext4 image to a PAX tar without mounting it."""

import base64
import re
import stat
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Entry:
    path: PurePosixPath
    inode: int
    mode: int
    uid: int
    gid: int
    size: int


def debugfs(image, directory, commands):
    script = directory / "commands"
    script.write_text("\n".join(commands) + "\n")
    result = subprocess.run(["debugfs", "-f", script.name, str(image)],
                            cwd=directory, capture_output=True, check=True)
    errors = result.stderr.splitlines()
    if errors and errors[0].startswith(b"debugfs "):
        errors.pop(0)
    if errors:
        raise ValueError(b"\n".join(errors).decode(errors="replace"))
    sections = re.split(rb"^debugfs: (.+)\n", result.stdout, flags=re.MULTILINE)
    responses = dict(zip(sections[1::2], sections[2::2]))
    if sections[0].strip() or set(responses) != {cmd.encode() for cmd in commands}:
        raise ValueError("Unexpected debugfs batch output")
    return [responses[cmd.encode()] for cmd in commands]


def scan(image, directory):
    pending = [(PurePosixPath("."), 2)]
    entries = {}
    while pending:
        commands = [f"ls -p <{inode}>" for _, inode in pending]
        following = []
        for (parent, _), listing in zip(pending, debugfs(image, directory, commands)):
            for row in listing.decode().splitlines():
                if not row:
                    continue
                _, inode, mode, uid, gid, name, size, _ = row.split("/")
                if inode == "0" or name == ".." or (name == "." and parent != PurePosixPath(".")):
                    continue
                if not name or "\x00" in name:
                    raise ValueError(f"Invalid ext4 directory entry in {parent}")
                path = parent / name
                entry = Entry(path, int(inode), int(mode, 8), int(uid), int(gid), int(size or 0))
                entries[path] = entry
                if name != "." and stat.S_ISDIR(entry.mode):
                    following.append((path, entry.inode))
        pending = following
    return entries


def make_tar(image, entries, archive_path, prefix, mountpoints=()):
    mount_dirs = {PurePosixPath("system", name): PurePosixPath(name) for name in mountpoints}
    mount_links = {target: source for source, target in mount_dirs.items()}
    entries = [entry for entry in entries.values()
               if entry.path.is_relative_to(prefix)
               and not any(entry.path != path and entry.path.is_relative_to(path) for path in mount_dirs)]
    entries = [replace(entry, path=mount_dirs.get(entry.path, mount_links.get(entry.path, entry.path)))
               for entry in entries]
    unique = {entry.inode: entry for entry in entries}
    with tempfile.TemporaryDirectory(prefix="ext4-export-", dir=archive_path.parent) as tmp:
        directory = Path(tmp)
        reports = debugfs(image, directory, [f"stat <{inode}>" for inode in unique])
        commands = []
        attributes = {}
        fast_links = {}
        metadata = dict(zip(unique, reports))
        for inode, report in metadata.items():
            record = unique[inode]
            if stat.S_ISLNK(record.mode):
                fast = re.search(rb'^Fast link dest: "(.*)"$', report, re.MULTILINE)
                if fast:
                    fast_links[inode] = fast[1]
            if stat.S_ISREG(record.mode) or (stat.S_ISLNK(record.mode) and inode not in fast_links):
                commands.append(f"dump <{inode}> data-{inode}")
            attrs = []
            _, separator, xattrs = report.partition(b"Extended attributes:\n")
            if separator:
                for line in xattrs.splitlines():
                    if not line.startswith(b"  "):
                        break
                    match = re.match(rb"^  ([\w.-]+) \((\d+)\)(?:\s|$)", line)
                    if not match:
                        raise ValueError(f"Cannot parse xattr on inode {inode}: {line!r}")
                    name, size = match[1].decode(), int(match[2])
                    filename = f"attr-{inode}-{len(attrs)}"
                    commands.append(f"ea_get -f {filename} <{inode}> {name}")
                    attrs.append((name, size, filename))
            attributes[inode] = attrs
        if commands:
            debugfs(image, directory, commands)

        linked = {}
        with tarfile.open(archive_path, "w", format=tarfile.PAX_FORMAT) as archive:
            for record in entries:
                inode = record.inode
                name = record.path.relative_to(prefix).as_posix()
                entry = tarfile.TarInfo(name)
                entry.mode, entry.uid, entry.gid = stat.S_IMODE(record.mode), record.uid, record.gid
                match = re.search(rb"^ mtime: 0x([\da-f]+):([\da-f]+)", metadata[inode], re.MULTILINE)
                if not match:
                    raise ValueError(f"No mtime for {record.path}")
                seconds = int.from_bytes(bytes.fromhex(match[1].decode()), "big", signed=True)
                extra = int(match[2], 16)
                entry.mtime = seconds + ((extra & 3) << 32)
                for key, size, filename in attributes[inode]:
                    value = (directory / filename).read_bytes()
                    if len(value) != size:
                        raise ValueError(f"Wrong size for {key} on {record.path}")
                    entry.pax_headers[f"LIBARCHIVE.xattr.{key}"] = base64.b64encode(value).decode()
                data = directory / f"data-{inode}"
                if stat.S_ISDIR(record.mode):
                    entry.type = tarfile.DIRTYPE
                elif stat.S_ISLNK(record.mode):
                    entry.type = tarfile.SYMTYPE
                    target = fast_links[inode] if inode in fast_links else data.read_bytes()
                    if len(target) != record.size:
                        raise ValueError(f"Wrong symlink size on {record.path}")
                    if record.path in mount_dirs:
                        entry.linkname = "/" + mount_dirs[record.path].as_posix()
                    else:
                        entry.linkname = target.decode()
                elif stat.S_ISREG(record.mode):
                    if inode in linked:
                        entry.type = tarfile.LNKTYPE
                        entry.linkname = linked[inode]
                    else:
                        if data.stat().st_size != record.size:
                            raise ValueError(f"Wrong file size for {record.path}")
                        entry.size = record.size
                        with data.open("rb") as content:
                            archive.addfile(entry, content)
                        linked[inode] = name
                        continue
                elif stat.S_ISFIFO(record.mode):
                    entry.type = tarfile.FIFOTYPE
                else:
                    raise ValueError(f"Unsupported inode type at {record.path}: {record.mode:o}")
                archive.addfile(entry)
