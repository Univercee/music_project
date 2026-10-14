#!/bin/sh
# Stands in for `ssh TARGET COMMAND` in infra/deploy/test.sh: runs the command here,
# with what comes in, as the server's shell would.
shift
exec sh -c "$*"
