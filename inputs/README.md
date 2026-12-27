# Sources in the repository

These folders hold the sources that the generator does not download itself (`scripts/results/compare.sh`). Each has a README.

- `feeds/`: transponder data that the maintainers deliver, so that not every user has to ask those websites.
- `fleets/`: the satellites of an operator, with their names and positions.
- `receivers/`: receiver scans, one folder per GitHub account. They arrive by pull request from the plugin or its command
  line.
- `denylist.json`: accounts and receivers that may no longer contribute (`scripts/checks/denylist.py`).

Only the maintainers change the feeds, the fleet lists and the denylist.
