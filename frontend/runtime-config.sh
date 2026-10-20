#!/bin/sh
# Run by nginx's image at start (/docker-entrypoint.d): writes what the installation
# says to the page, /runtime-config.js (nginx.conf), from the container's environment.
# The page reads it before the application starts (index.html). So the address errors
# of the browser go to (APP_FRONTEND_ERROR_REPORTING_DSN) is the installation's, and a
# new one takes a restart, not a new build.
set -eu

# A JSON string: what could end it or the script is escaped.
quoted() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/</\\u003c/g'; }

umask 022
{
    echo "// Written at start by runtime-config.sh; see frontend/public/runtime-config.js."
    printf 'window.__EASYMUSIC__ = { "errorReportingDsn": "%s" };\n' \
        "$(quoted "${APP_FRONTEND_ERROR_REPORTING_DSN:-}")"
} > /tmp/runtime-config.js.new
mv /tmp/runtime-config.js.new /tmp/runtime-config.js
