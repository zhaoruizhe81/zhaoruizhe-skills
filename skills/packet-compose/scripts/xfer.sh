#!/usr/bin/env bash
# xfer.sh - move files between the Mac and the Windows Packet Tracer box, with proof.
#
# Every transfer ends with a SHA256 comparison on both sides. Use a new
# filename for each revision so an old PT window cannot mask a changed file.
#
#   xfer.sh push [--versioned] FILE [NAME]    add a hash suffix for new PT revisions
#   xfer.sh pull REMOTE-NAME... LOCAL         LOCAL is a file for a single name,
#                                             an existing directory for several
#   Different content at an existing destination is never overwritten.
#   xfer.sh sync-ps1                      copy scripts/win/*.ps1 to C:\Users\Public\ptctl\
#   xfer.sh run SCRIPT.ps1 [args..]       run pt_kill/pt_hash over ssh (non-GUI only)
#
# Env: PT_HOST (ssh alias, default xhkt), PT_REMOTE_DIR (default C:/Users/Public).
set -euo pipefail

HOST="${PT_HOST:-xhkt}"
REMOTE_DIR="${PT_REMOTE_DIR:-C:/Users/Public}"
REMOTE_DIR="${REMOTE_DIR%/}"
HERE="$(cd "$(dirname "$0")" && pwd)"

# Errors go to stdout on purpose: an agent usually captures stdout, and an ERR=
# line that only lands on stderr reads as a silent failure (it did, once).
die() { echo "ERR=$*"; exit 1; }

# These values are interpolated into commands for the remote MSYS bash.
export LC_ALL=C
[[ $HOST =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.@-]*$ ]] || die 'invalid PT_HOST'
[[ $REMOTE_DIR =~ ^[a-zA-Z]:(/[a-zA-Z0-9_][a-zA-Z0-9_.-]*)+$ ]] || die 'invalid PT_REMOTE_DIR'

mac_sha() { shasum -a 256 < "$1" | cut -d' ' -f1; }

pt_ssh() {
  ssh -o BatchMode=yes -o ConnectTimeout=12 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 "$HOST" "$@"
}

check_ascii_name() {
  [[ $1 =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ && $1 != *. && ${#1} -le 240 ]] || die 'use a simple ASCII filename such as lab6.pkt'
  case "$(printf '%s' "${1%%.*}" | tr 'a-z' 'A-Z')" in
    CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]) die 'reserved Windows filename' ;;
  esac
}

tmp=''
cleanup() { if [ -n "$tmp" ]; then rm -rf -- "$tmp"; fi; }
trap cleanup EXIT

cmd="${1:-}"; shift || true
case "$cmd" in
  push)
    versioned=0
    if [ "${1:-}" = '--versioned' ]; then versioned=1; shift; fi
    [ $# -ge 1 ] && [ $# -le 2 ] || die "usage: xfer.sh push [--versioned] FILE [ASCII-NAME]"
    src="$1"; name="${2:-${src##*/}}"
    [ -f "$src" ] || die "no such file: $src"
    check_ascii_name "$name"
    l="$(mac_sha "$src")"
    if [ "$versioned" = 1 ]; then
      case "$name" in
        *.*) name="${name%.*}-${l:0:12}.${name##*.}" ;;
        *) name="$name-${l:0:12}" ;;
      esac
      check_ascii_name "$name"
    fi
    # Stage on the same volume. The hard link publishes only a verified file,
    # and fails if someone else claimed the name during the transfer.
    pt_ssh "set -eu
      cd '$REMOTE_DIR'
      t=\$(mktemp .pt-transfer-XXXXXXXX)
      trap 'rm -f -- \"\$t\"' EXIT
      cat > \"\$t\"
      verify() { printf '%s  %s\n' '$l' \"\$1\" | sha256sum -c --status; }
      verify \"\$t\"
      if [ ! -e '$name' ]; then ln -T -- \"\$t\" '$name'; fi
      test -f '$name' && test ! -L '$name' && verify '$name'" < "$src" \
      || die "push failed or different file exists: $name (use --versioned for a revision)"
    echo "PUSH-OK $name $(wc -c < "$src" | tr -d ' ')B sha=$l"
    ;;
  pull)
    [ $# -ge 2 ] || die "usage: xfer.sh pull REMOTE-NAME... LOCAL  (LOCAL = file for one name, existing directory for several)"
    dst="${@: -1}"
    set -- "${@:1:$(( $# - 1 ))}"
    [ $# -eq 1 ] || [ -d "$dst" ] || die 'LOCAL must be a directory for multiple files'
    names=(); quoted=""
    for n in "$@"; do
      n="${n#"$HOST:"}"; n="${n#"$REMOTE_DIR/"}"; check_ascii_name "$n"
      names+=("$n"); quoted="$quoted '$n'"
    done
    before="$(pt_ssh "cd '$REMOTE_DIR' && sha256sum --$quoted" < /dev/null)" \
      || die "nothing to pull on $HOST under $REMOTE_DIR: $*"
    parent="$dst"
    if [ ! -d "$dst" ]; then parent="$(dirname "$dst")"; fi
    tmp="$(mktemp -d "$parent/.pt-transfer-XXXXXXXX")"
    pt_ssh "cd '$REMOTE_DIR' && tar cf - --no-recursion --$quoted" < /dev/null | tar xf - -C "$tmp" -- "${names[@]}" || die "tar transfer failed: $*"
    for n in "${names[@]}"; do
      r="$(printf '%s\n' "$before" | awk -v n="$n" '{f=$2; sub(/^\*/, "", f); if (f == n) print $1}')"
      [ -f "$tmp/$n" ] && [ ! -L "$tmp/$n" ] || die "$n did not arrive as a regular file"
      l="$(mac_sha "$tmp/$n")"
      [ -n "$r" ] && [ "$l" = "$r" ] || die "SHA mismatch for $n: win=$r mac=$l"
      target="$dst"; if [ -d "$dst" ]; then target="$dst/$n"; fi
      if [ -e "$target" ] || [ -L "$target" ]; then
        [ ! -L "$target" ] && [ -f "$target" ] && cmp -s "$tmp/$n" "$target" || die "destination already exists: $target"
      fi
    done
    for n in "${names[@]}"; do
      target="$dst"; if [ -d "$dst" ]; then target="$dst/$n"; fi
      [ -e "$target" ] || ln "$tmp/$n" "$target"
      cmp -s "$tmp/$n" "$target" || die "destination changed: $target"
      echo "PULL-OK $n $(wc -c < "$tmp/$n" | tr -d ' ')B sha=$(mac_sha "$tmp/$n")"
    done
    ;;
  sync-ps1)
    tmp="$(mktemp -d)"
    files=()
    for f in "$HERE"/win/*.ps1; do
      name="${f##*/}"; check_ascii_name "$name"
      files+=("$name")
      printf '%s  %s\n' "$(mac_sha "$f")" "$name" >> "$tmp/SHA256SUMS"
    done
    COPYFILE_DISABLE=1 tar cf - -C "$HERE/win" "${files[@]}" -C "$tmp" SHA256SUMS | pt_ssh "set -eu
      mkdir -p '$REMOTE_DIR/ptctl'
      cd '$REMOTE_DIR/ptctl'
      t=\$(mktemp -d .pt-sync-XXXXXXXX)
      trap 'rm -rf -- \"\$t\"' EXIT
      tar xf - -C \"\$t\"
      (cd \"\$t\" && sha256sum -c --status SHA256SUMS)
      mv -f -- \"\$t\"/*.ps1 .
      sha256sum -c --status \"\$t/SHA256SUMS\"" || die 'script transfer or verification failed'
    echo "SYNC-OK ${#files[@]} scripts -> $REMOTE_DIR/ptctl/"
    ;;
  run)
    [ $# -ge 1 ] || die "usage: xfer.sh run SCRIPT.ps1 [args..]"
    script="$1"; shift
    check_ascii_name "$script"
    # An ssh session owns its own desktop: PT started there is invisible and
    # SendKeys never reach the console. GUI scripts go through the windows MCP
    # server (which lives in the interactive session).
    case "$script" in
      pt_kill.ps1|pt_hash.ps1) ;;
      *) die "$script touches the GUI: call it through the windows MCP PowerShell, not ssh" ;;
    esac
    win_args=""
    for a in "$@"; do
      [[ $a =~ ^[a-zA-Z0-9_./:-]+$ ]] || die 'invalid script argument'
      win_args="$win_args '$a'"
    done
    pt_ssh "powershell -NoProfile -ExecutionPolicy Bypass -File '$REMOTE_DIR/ptctl/$script'$win_args" < /dev/null
    ;;
  *)
    sed -n '2,14p' "$0"; exit 1 ;;
esac
