#!/bin/sh
# Starts scripts/sonarr_titles.py. Works on common Linux systems and on Unraid.
# SONARR_TITLES_YES=1     install Python without asking
# SONARR_TITLES_DOCKER=1  use a Python container even if Python is installed
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SCRIPT=scripts/sonarr_titles.py
IMAGE=python:3-alpine

has() { command -v "$1" >/dev/null 2>&1; }

python_ok() {
    has python3 && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null
}

confirm() {
    [ -n "${SONARR_TITLES_YES:-}" ] && return 0
    [ -t 0 ] || return 1
    printf '%s [y/N] ' "$1"
    read -r answer || return 1
    case "$answer" in [yYjJ]*) return 0 ;; *) return 1 ;; esac
}

as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"
    elif has sudo; then sudo "$@"
    else echo "Root rights are required for: $*" >&2; return 1
    fi
}

run_python() { exec python3 "$DIR/$SCRIPT" "$@"; }

run_docker() {
    tty=-i
    [ -t 0 ] && [ -t 1 ] && tty=-it
    exec docker run --rm "$tty" --network host --user "$(id -u):$(id -g)" \
        -e SONARR_URL -e SONARR_API_KEY -e SONARR_DEFAULT_URL -e PYTHONDONTWRITEBYTECODE=1 \
        -v "$DIR:/app" -w /app "$IMAGE" python "$SCRIPT" "$@"
}

install_python() {
    if has apt-get; then as_root apt-get update && as_root apt-get install -y python3
    elif has dnf; then as_root dnf install -y python3
    elif has yum; then as_root yum install -y python3
    elif has pacman; then as_root pacman -Sy --noconfirm python
    elif has zypper; then as_root zypper --non-interactive install python3
    elif has apk; then as_root apk add python3
    else echo "No known package manager found." >&2; return 1
    fi
}

if [ -f /etc/unraid-version ]; then
    # Sonarr usually runs on the same machine.
    SONARR_DEFAULT_URL=${SONARR_DEFAULT_URL:-http://localhost:8989}
    export SONARR_DEFAULT_URL
fi

if [ -n "${SONARR_TITLES_DOCKER:-}" ]; then run_docker "$@"; fi
if python_ok; then run_python "$@"; fi

# Unraid has no package manager and loses installed programs at a restart.
if [ -f /etc/unraid-version ]; then
    if ! docker info >/dev/null 2>&1; then
        echo "Please start Docker in Unraid (Settings > Docker) and try again." >&2
        exit 1
    fi
    echo "Python is not installed. Using the temporary container $IMAGE."
    run_docker "$@"
fi

echo "Python 3.9 or newer is required, but was not found."
if confirm "Install Python with the package manager?"; then
    install_python || true
    if python_ok; then run_python "$@"; fi
    echo "The installed Python is missing or too old."
fi
if docker info >/dev/null 2>&1 && confirm "Use the temporary container $IMAGE instead?"; then
    run_docker "$@"
fi
echo "Please install Python 3.9 or newer and try again." >&2
exit 1
