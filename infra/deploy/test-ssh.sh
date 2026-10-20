#!/bin/sh
# Stands in for `ssh TARGET COMMAND` in infra/deploy/test.sh: runs the command here,
# with what comes in, as the server's shell would.
#
# With the environment a login over SSH has, not this one: what ship.sh exports for the
# build (placeholders for the passwords the files require, COMPOSE_FILE) must not reach
# the "server", as it does not reach a real one. Only what a shell and Docker need to
# work on this machine is kept.
shift
command="$*"
set --
# Docker on Windows finds its plugins (compose) through the folders of the system.
for name in PATH HOME USER LANG TERM DOCKER_HOST DOCKER_CONFIG DOCKER_CONTEXT TMPDIR \
    SYSTEMROOT WINDIR USERPROFILE HOMEDRIVE HOMEPATH APPDATA LOCALAPPDATA ProgramData \
    PROGRAMFILES ProgramW6432 COMMONPROGRAMFILES CommonProgramW6432 TEMP TMP MSYSTEM; do
    eval "value=\${$name-}"
    # shellcheck disable=SC2154 # set by the eval above
    [ -n "$value" ] && set -- "$@" "$name=$value"
done
exec env -i "$@" sh -c "$command"
