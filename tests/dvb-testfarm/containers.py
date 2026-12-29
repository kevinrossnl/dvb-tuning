"""A container next to dvb-testfarm, for what its own places can not do: the internet, or another image. It has a limit on its
memory and is gone afterwards."""
import io
import subprocess
import tarfile
import uuid

LIMIT = 1500


def docker(*words, **more):
	done = subprocess.run(["docker", *map(str, words)], capture_output=True, check=False, timeout=LIMIT, **more)
	assert done.returncode == 0, "docker %s: %s" % (words[0], done.stderr.decode(errors="replace")[-2000:])
	return done.stdout


def packed(files):
	"""A tar file with {name in it: a folder, a file or bytes}."""
	data = io.BytesIO()
	with tarfile.open(fileobj=data, mode="w", format=tarfile.GNU_FORMAT) as archive:
		for name, what in files.items():
			if isinstance(what, bytes):
				member = tarfile.TarInfo(name)
				member.size, member.mode = len(what), 0o755
				archive.addfile(member, io.BytesIO(what))
			else:
				archive.add(what, name)
	return data.getvalue()


def build(name, folder):
	"""Build a Dockerfile with only its own folder -> the name of the image."""
	image = "dvb-tuning-tests-" + name
	docker("build", "--quiet", "--tag=" + image, "-", input=packed({".": folder}))
	return image


def run(image, command, content, options=(), memory="2g"):
	"""Unpack content (packed) in a new container, run a command there and return (exit code, what it said)."""
	name = "dvb-tuning-tests-" + uuid.uuid4().hex[:12]
	try:
		docker("create", "--name=" + name, "--init", "--memory=" + memory, "--memory-swap=" + memory, *options, image, *command)
		docker("cp", "-", name + ":/", input=content)
		done = subprocess.run(["docker", "start", "--attach", name], capture_output=True, check=False, timeout=LIMIT)
		return done.returncode, (done.stdout + done.stderr).decode(errors="replace")
	finally:
		subprocess.run(["docker", "rm", "--force", "--volumes", name], capture_output=True, check=False)
