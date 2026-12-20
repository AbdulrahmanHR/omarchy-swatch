#!/bin/bash
# The exit's landing probe, polled while the overlay holds its black.
#
#   land.sh <background>   prints three lines:
#     where the current-background link resolves
#     where <background> resolves
#     "pending" while the shell is mid theme intro, else "ready"
#
# The intro token is the staged theme directory's inode, which is what
# omarchy-theme-set hands prepareThemeIntro. It names next-theme until the swap
# and current/theme after it -- mv keeps the inode -- so both are asked, and an
# intro is seen from its first prepare rather than only once the link lands.
#
# From Omarchy 4.6 a background change plays its intro under a cover of its
# own, named background-<n>, which no inode reaches. themeIntroBusy answers
# for any cover, up or revealing; a shell without it answers nothing, and the
# inodes still decide.
set -u
o=$HOME/.local/state/omarchy/current
readlink -f -- "$o/background" 2>/dev/null || echo
readlink -f -- "${1:-}" 2>/dev/null || echo
# abdo: apply the shell queries run side by side, not one after another: each
# is a fresh omarchy-shell (~0.1 s, more under a theme switch's load), and the
# overlay waits on this probe. Same questions, same answer as asking in turn.
exec {busy}< <(timeout 1 omarchy-shell shell themeIntroBusy 2>/dev/null)
fds=()
for d in "$o/next-theme" "$o/theme"; do
  t=$(stat -Lc '%d:%i' -- "$d" 2>/dev/null) || continue
  exec {fd}< <(timeout 1 omarchy-shell shell themeIntroStatus "$t" 2>/dev/null)
  fds+=("$fd")
done
status=ready
[[ $(cat <&"$busy") == pending ]] && status=pending
for fd in "${fds[@]}"; do
  [[ $(cat <&"$fd") == pending ]] && status=pending
done
echo "$status"
