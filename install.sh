#!/bin/sh
# Link this repo's files to where they run, so editing here is editing the live copy.
set -eu
here=$(cd "$(dirname "$0")" && pwd)

link() {  # link <target in repo> <place>
  mkdir -p "$(dirname "$2")"
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    echo "$2 exists and is not a link; move it away first" >&2
    exit 1
  fi
  ln -sfn "$1" "$2"
  echo "$2 -> $1"
}

link "$here/bin/wiim-cast" "$HOME/.local/bin/wiim-cast"
link "$here/plugins/kivan.sound" "$HOME/.config/omarchy/plugins/kivan.sound"
