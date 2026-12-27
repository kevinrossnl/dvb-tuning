"""The archive of the folder of a format."""
import gzip
import io
import os
import tarfile


def unpack(path, folder, target, limit):
	"""The files of an archive of pack() in target (without <folder>/). Only regular files directly under <folder>/ and
	at most limit bytes together, anything else raises ValueError. -> their names."""
	names, total = [], 0
	with tarfile.open(path, mode="r:gz") as tar:  # NOSONAR - path from the caller (command line or workflow), not from external data
		for info in tar:
			name = os.path.basename(info.name)  # the only part of the member that is used for a path
			if not info.isreg() or info.name != f"{folder}/{name}" or not name or "\\" in name or name.startswith("."):
				raise ValueError(f"{info.name[:80]!r} does not belong in the archive")
			total += info.size
			if total > limit:
				raise ValueError(f"more than {limit} bytes unpacked")
			with open(os.path.join(target, name), "wb") as f:
				f.write(tar.extractfile(info).read())
			names.append(name)
	return names


def pack(directory, folder, archive):
	"""directory/<archive> with every file of directory and its folders (not SHA256SUMS or the archive itself) under
	<folder>/, in name order, without dates, owners or modes of this machine: the same files give the same bytes. -> its path."""
	names = []
	for entry in sorted(os.listdir(directory)):
		inside = os.path.join(directory, entry)
		if os.path.isdir(inside):
			names += [f"{entry}/{n}" for n in sorted(os.listdir(inside))]
		elif entry not in ("SHA256SUMS", archive):
			names.append(entry)
	buffer = io.BytesIO()
	with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
		for name in names:
			with open(os.path.join(directory, *name.split("/")), "rb") as f:  # NOSONAR - file name made by the format (sanitised), folder from the caller
				data = f.read()
			info = tarfile.TarInfo(f"{folder}/{name}")
			info.size, info.mtime, info.mode, info.uname, info.gname = len(data), 0, 0o644, "", ""
			tar.addfile(info, io.BytesIO(data))
	target = os.path.join(directory, archive)
	with open(target, "wb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as gz:
			gz.write(buffer.getvalue())
	return target
