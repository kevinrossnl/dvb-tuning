# Sourced by a workflow step that reads branches of this repository, or (in a job with contents: write) pushes to
# them, from a checkout without stored credentials (persist-credentials: false):  . scripts/common/git_read_auth.sh
# With GH_TOKEN set, git gets the token as an HTTP header through its environment (GIT_CONFIG_*, git 2.31 or newer)
# for this step only: never in .git/config, argv, a URL or the log. Without GH_TOKEN nothing changes.
if [ -n "${GH_TOKEN:-}" ]; then
	GIT_CONFIG_COUNT=1
	GIT_CONFIG_KEY_0=http.https://github.com/.extraheader
	GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 | tr -d '\n')"
	export GIT_CONFIG_COUNT GIT_CONFIG_KEY_0 GIT_CONFIG_VALUE_0
fi
