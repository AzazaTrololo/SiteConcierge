#!/usr/bin/env bash
# Deploy HEAD to the VM. Usage: DEPLOY_HOST=my-server ./scripts/deploy.sh
# where my-server is a host you can `ssh` to, with sudo.
# Does NOT touch nginx, systemd unit files, DNS or certificates: those are
# one-time manual steps (see deploy/ and README).
#
# Every release is self-contained (code, virtualenv, index); going live is one
# atomic switch of the `current` symlink, and rolling back is switching it back.
set -euo pipefail

HOST="${DEPLOY_HOST:?set DEPLOY_HOST to the ssh name of your server}"

cd "$(git rev-parse --show-toplevel)"

if [ -n "$(git status --porcelain)" ]; then
    echo "Refusing to deploy: working tree is dirty. Commit or stash first." >&2
    exit 1
fi

RELEASE="$(date -u +%Y%m%d%H%M%S)-$(git rev-parse --short HEAD)"
ARCHIVE="/tmp/ragbot-${RELEASE}.tar.gz"
echo "Deploying ${RELEASE} to ${HOST}"

git archive --format=tar.gz HEAD | ssh "${HOST}" "cat > '${ARCHIVE}'"

ssh "${HOST}" bash -s -- "${RELEASE}" "${ARCHIVE}" <<'REMOTE'
set -Eeuo pipefail

RELEASE="$1"
ARCHIVE="$2"
BASE=/opt/ragbot
STATE=/var/lib/ragbot
ENV_FILE=/etc/ragbot/env
CURRENT="${BASE}/current"
NEW="${BASE}/releases/${RELEASE}"
INDEX="${STATE}/${RELEASE}"
PREVIOUS=""
SWITCHED=0

switch_to() {
    sudo ln -sfn "$1" "${CURRENT}.tmp"
    sudo mv -T "${CURRENT}.tmp" "${CURRENT}"
}

restart() {
    sudo systemctl reset-failed ragbot 2>/dev/null || true
    sudo systemctl restart ragbot
}

healthy() {
    for _ in $(seq 1 60); do
        if curl -fsS --max-time 5 http://127.0.0.1:8001/ >/dev/null 2>&1; then return 0; fi
        sleep 1
    done
    return 1
}

fail() {
    trap - ERR
    set +e
    echo "Deploy of ${RELEASE} FAILED" >&2
    if [ "${SWITCHED}" = 1 ]; then
        sudo systemctl status ragbot --no-pager >&2
        sudo journalctl -u ragbot -n 30 --no-pager >&2
        if [ -n "${PREVIOUS}" ]; then
            switch_to "${PREVIOUS}"
            restart
            if healthy; then
                echo "Rolled back to ${PREVIOUS}, which is healthy" >&2
            else
                echo "ROLLED BACK to ${PREVIOUS}, BUT IT IS NOT HEALTHY - check by hand" >&2
            fi
        else
            sudo systemctl stop ragbot
            sudo rm -f "${CURRENT}"
            echo "There was no previous release; the service is stopped" >&2
        fi
    else
        echo "The live release was not touched" >&2
    fi
    sudo rm -rf "${NEW}" "${INDEX}"
    rm -f "${ARCHIVE}"
    exit 1
}

main() {
    trap fail ERR
    cd /

    # 1. Build the release beside the live one.
    sudo install -d -o ragbot -g ragbot -m 755 "${BASE}/releases" "${NEW}" "${NEW}/app"
    sudo install -d -o ragbot -g ragbot -m 750 "${STATE}"
    sudo tar -xzf "${ARCHIVE}" -C "${NEW}/app" --no-same-owner
    rm -f "${ARCHIVE}"
    sudo -u ragbot python3 -m venv "${NEW}/venv"
    sudo -u ragbot "${NEW}/venv/bin/pip" install --quiet --disable-pip-version-check \
        -r "${NEW}/app/requirements.txt"

    # 2. Build its index if data/ needs one. Root reads the env file, the build itself runs as ragbot.
    sudo bash -c 'set -ae; . "$1"; set +a; cd "$2/app"
        exec runuser -u ragbot -- env CHROMA_PERSIST_DIR="$3" "$2/venv/bin/python" scripts/build_index.py' \
        _ "${ENV_FILE}" "${NEW}" "${INDEX}"
    sudo ln -s "${INDEX}" "${NEW}/chroma_db"

    # 3. Go live. Any failure from here on switches back.
    PREVIOUS="$(readlink "${CURRENT}" || true)"
    SWITCHED=1
    switch_to "${NEW}"
    restart
    healthy

    # 4. Keep only the live release and the one before it.
    trap - ERR
    for dir in "${BASE}/releases"/*/; do
        dir="${dir%/}"
        if [ "${dir}" = "${NEW}" ] || [ "${dir}" = "${PREVIOUS}" ]; then continue; fi
        sudo rm -rf "${dir}" "${STATE:?}/$(basename "${dir}")" || echo "Could not remove ${dir}" >&2
    done
    echo "Deployed ${RELEASE}: health check OK"
}

# Defined first, then run without stdin: this script itself arrives on stdin,
# so a command that read from it would swallow the remaining lines.
main </dev/null
REMOTE
