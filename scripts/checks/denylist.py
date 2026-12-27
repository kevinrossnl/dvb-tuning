#!/usr/bin/env python3
"""Accounts and receivers that may no longer contribute: inputs/denylist.json, changed only by the maintainers.

	{"accounts": {"<GitHub account id>": {"login": "...", "since": "2026-12-12", "reason": "..."}},
	 "receivers": {"<GitHub account id>/<receiver>": {"login": "...", "since": "2026-12-12", "reason": "..."}}}

Keys are GitHub account ids: a login can be renamed, and a freed login can be taken by someone else, an id
stays. "login" only shows who it is. The id of a receiver folder is in inputs/receivers/<folder>/account.json (the
pull request check compares it with the author of every pull request).

Blocked scans stay in the repository (to look into, or to restore later); they are left out of the comparison and
pull requests of a blocked account, or for a blocked receiver, are refused.

	denylist.py filter [--denylist PATH] FILE...   prints the receiver files that are not blocked, one per line
"""
import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / "inputs" / "denylist.json"


def _id(text):
	text = str(text)
	if not text.isdigit() or int(text) <= 0:
		raise ValueError(f"denylist: {text!r} is no GitHub account id (a number; the login goes into \"login\")")
	return int(text)


class Denylist:
	def __init__(self, data=None):
		data = data or {}
		if not isinstance(data, dict):
			raise ValueError("the denylist must be a JSON object")
		accounts, receivers = data.get("accounts", {}), data.get("receivers", {})
		if not isinstance(accounts, dict) or not isinstance(receivers, dict):
			raise ValueError('"accounts" and "receivers" must be objects')
		self.accounts = {_id(a) for a in accounts}
		self.receivers = set()
		for key in receivers:
			owner, _, receiver = str(key).partition("/")
			if not receiver:
				raise ValueError(f"denylist: receiver {key!r} must be <GitHub account id>/<receiver>")
			self.receivers.add((_id(owner), receiver.lower()))

	@classmethod
	def parse(cls, text):
		return cls(json.loads(text) if text and text.strip() else {})

	@classmethod
	def load(cls, path=DEFAULT):
		path = Path(path)
		return cls.parse(path.read_text(encoding="utf-8")) if path.exists() else cls()

	def blocked(self, account, receiver=None, account_id=None):
		"""Whether the account (login; only its id counts) or one of its receivers is blocked. Without an id nothing
		is known to be blocked: the pull request check needs an id for every folder."""
		if account_id is None:
			return False
		return account_id in self.accounts or (receiver is not None and (account_id, receiver.lower()) in self.receivers)

	def blocked_file(self, path):
		"""path: inputs/receivers/<folder>/<receiver>.lamedb5 (or .json); the id from account.json of the folder."""
		p = Path(path)
		return self.blocked(p.parent.name, p.name.rsplit(".", 1)[0], folder_id(p.parent))


def folder_id(folder):
	"""The GitHub account id of a receiver folder (its account.json), or None."""
	try:
		data = json.loads((Path(folder) / "account.json").read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return None
	value = data.get("id") if isinstance(data, dict) else None
	return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def main(argv):
	if not argv or argv[0] != "filter":
		print(__doc__)
		return 2
	argv = argv[1:]
	path = DEFAULT
	if argv[:1] == ["--denylist"]:
		path, argv = argv[1], argv[2:]
	deny = Denylist.load(path)
	for f in argv:
		if not deny.blocked_file(f):
			print(f)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
