#!/bin/sh
# Container entrypoint: ensure the mounted uploads volume is writable by appuser,
# then drop privileges before starting the application process.
#
# Why: Dockerfile chown of /app/uploads is overwritten by a fresh named volume
# mount (often root:root). Without this step, non-root appuser cannot upload.
#
# Fail-closed: if ownership/writability cannot be established for uid 1001,
# refuse to start uvicorn (do not swallow chown failures).
set -e

UPLOADS_DIR="${UPLOAD_DIR:-/app/uploads}"

_fail() {
  echo "entrypoint: $*" >&2
  exit 1
}

_assert_writable_as_appuser() {
  # Probe as uid/gid 1001 without permanently dropping the entrypoint shell.
  setpriv --reuid=1001 --regid=1001 --clear-groups -- sh -c "
    test -d \"$UPLOADS_DIR\" || exit 11
    test -w \"$UPLOADS_DIR\" || exit 12
    probe=\"$UPLOADS_DIR/.entrypoint_write_probe_\$\$\"
    touch \"\$probe\" || exit 13
    rm -f \"\$probe\" || exit 14
  " || {
    code=$?
    case "$code" in
      11) _fail "$UPLOADS_DIR is missing after prepare; refusing to start" ;;
      12) _fail "$UPLOADS_DIR is not writable by appuser (uid 1001); refusing to start" ;;
      13) _fail "appuser (uid 1001) cannot create files in $UPLOADS_DIR; refusing to start" ;;
      14) _fail "appuser (uid 1001) cannot remove probe file in $UPLOADS_DIR; refusing to start" ;;
      *) _fail "writability probe as appuser failed (exit $code) for $UPLOADS_DIR; refusing to start" ;;
    esac
  }
}

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$UPLOADS_DIR" || _fail "cannot create $UPLOADS_DIR"
  # Fail closed: do not continue if ownership cannot be fixed.
  chown -R appuser:appgroup "$UPLOADS_DIR" || _fail "chown appuser:appgroup failed for $UPLOADS_DIR"
  _assert_writable_as_appuser
  # Drop to the non-root runtime user (uid/gid 1001) for the app process (PID 1 after exec).
  # --clear-groups and --init-groups are mutually exclusive; clear is enough here.
  exec setpriv --reuid=1001 --regid=1001 --clear-groups -- "$@"
fi

# Already non-root (for example local override): cannot chown; require writability.
mkdir -p "$UPLOADS_DIR" 2>/dev/null || _fail "cannot create $UPLOADS_DIR as uid $(id -u)"
test -w "$UPLOADS_DIR" || _fail "$UPLOADS_DIR not writable as uid $(id -u); refusing to start"
exec "$@"
