# Installing wiim-cast (instructions for an AI agent)

You are installing wiim-cast for a user on an Omarchy laptop. It has two parts: `wiim-cast`, a
Python script that switches the sound between the laptop, a WiiM Amp Pro over Wi-Fi, AirPods and
the amp's Line In (for a digital piano), and `kivan.sound`, an Omarchy shell plugin that is the
picker for it. Both are symlinks into the cloned repo. Nothing runs until a mode is picked; then a
transient systemd user unit, `wiim-cast`, serves the stream. Follow the steps in order. Do not use
sudo without asking the user first, and show them each sudo command before you run it. If a step
fails, stop and explain why; don't retry in a loop or work around it. Only report something as
working if you checked it.

## 1. Look before you change anything (no sudo)

```sh
command -v omarchy omarchy-shell; ls ~/.config/hypr/bindings.lua
command -v wiim-cast; ls -d ~/.local/src/wiim-cast 2>/dev/null
```

The first line must print all three paths: the picker needs Omarchy's shell and its Lua Hyprland
config. If it doesn't, stop and tell the user. If the second line prints anything, wiim-cast is
already installed: go to **Updating**.

Ask the user for the amp's IP address on the local network, and suggest reserving it on the router,
because the script uses a fixed address. Check that it answers:

```sh
curl -sk --max-time 5 'https://AMP_IP/httpapi.asp?command=getPlayerStatus'
```

Expect a line of JSON with `"vol"` and `"curpos"`. `-k` is there because the amp has a self-signed
certificate. Only the WiiM Amp Pro has been tested.

## 2. Install the dependencies (needs sudo)

| Distro | Command |
|---|---|
| Omarchy (Arch) | `sudo pacman -S --needed git python python-numpy python-gobject pipewire pipewire-audio pipewire-pulse libpulse ffmpeg bluez-utils` |
| Other | Not supported: the picker is an Omarchy plugin |

## 3. Get wiim-cast and set the addresses (no sudo)

```sh
git clone https://github.com/vaknin/wiim-cast ~/.local/src/wiim-cast
cd ~/.local/src/wiim-cast
```

In `bin/wiim-cast`, change these constants near the top:

- `AMP_IP`: the amp's address from step 1.
- `EARBUDS`: the Bluetooth address of the user's AirPods, from `bluetoothctl devices`. They must be
  paired and trusted already. Without AirPods, leave it; that row will only show "failed" if picked.

Then link both parts into place:

```sh
./install.sh
```

It links `~/.local/bin/wiim-cast` and `~/.config/omarchy/plugins/kivan.sound`, and stops if a real
file is already there. Keep the clone: the links point into it.

## 4. Turn on the picker and its keys (no sudo)

This edits the user's own config: tell the user before running it.

```sh
omarchy plugin enable kivan.sound
```

Check that Super+Shift+R isn't taken (`grep -n 'SHIFT + R"' ~/.config/hypr/bindings.lua`, and
`hyprctl binds`). If it is, ask the user which key to use. Then add the lines of `hypr/bindings.lua`
to the end of `~/.config/hypr/bindings.lua`. The binds on letting go of Super and Shift are needed:
they are what makes the switch.

## 5. Let the amp reach the laptop (needs sudo)

The amp pulls the stream from the laptop on TCP port 8765, so a firewall must allow it. The stream
is all of the laptop's sound, so open the port to the amp's address only. With ufw:

```sh
sudo ufw allow from AMP_IP to any port 8765 proto tcp
```

With nftables, add `ip saddr AMP_IP tcp dport 8765 accept` to the input chain in
`/etc/nftables.conf` and reload it. With no firewall, skip this step.

## 6. Check it works (no sudo)

This moves the laptop's sound to the amp: tell the user before running it, and ask for a low volume.

```sh
wiim-cast on wifi; wiim-cast status
sleep 10; journalctl --user -u wiim-cast -n 5 --no-pager
```

Expect `on wifi`, then `delay 2500 ms, correcting to 700` (roughly) and `sync: estimated 700 ms`.

- "Receiver not reachable": `AMP_IP` is wrong, or the amp is off.
- "The amp never pulled …": the firewall is blocking port 8765 (step 5).

Then ask the user to play a talking-head video on YouTube and say whether the lips match. You
can't check that yourself. `wiim-cast off` puts the sound back on the laptop.

## 7. Tell the user how to use it

1. Hold **Super+Shift** and tap **R** to open the picker.
2. Keep tapping **R** to move down to **WiiM over Wi-Fi**.
3. Let go, and the sound moves to the amp. The laptop's volume keys now turn the amp's volume.

Also tell them: a video takes about 0.7 seconds to start or to continue after a seek, which is the
sound's trip to the amp. Games and calls can't be held back like a video, so use the laptop or
AirPods for those. **Piano** plays whatever is plugged into the amp's Line In, at a fixed volume set
with `wiim-cast piano-volume 0-100`.

## If the sound and picture drift apart

```sh
journalctl --user -u wiim-cast -g 'sync:|resume:|correcting|stretching|amp poll:' -n 25 --no-pager
```

While playing, the service logs its estimate of the delay once a minute, and holds it at 700 ms by
changing the speed by 0.3 %, or 1 % after a pause.

- `the capture stalled, measuring anew`: the laptop stopped feeding the amp for a moment, for example
  when it ran out of memory. The excess is cut within a few seconds and the sound skips forward once.
- `uncertain delay`: the amp's position moved more than the sound sent can explain. Once is
  harmless. If it repeats and the sync is off, pause the video and restart the stream:
  `wiim-cast off && wiim-cast on wifi`.

The log can't see the picture or hear the speakers, so trust the user's eyes over it. Leave
`wiim-cast delay` at 700 unless the sound breaks up on weak Wi-Fi; then try 900.

The design is in the docstring of `bin/wiim-cast`. The tests run without an amp, from the repo folder:
`python3 -m unittest discover -s tests`.

## Updating

```sh
wiim-cast off
cd ~/.local/src/wiim-cast && git pull --rebase --autostash && ./install.sh
```

`--autostash` keeps the addresses set in step 3. If it reports a conflict, keep the user's addresses.

## Uninstalling

```sh
wiim-cast off
omarchy plugin disable kivan.sound
rm -f ~/.local/bin/wiim-cast ~/.config/omarchy/plugins/kivan.sound
rm -f ~/.local/state/wiim-cast.*
```

Then remove the lines added to `~/.config/hypr/bindings.lua` and the firewall rule from step 5, and
delete the clone in `~/.local/src/wiim-cast`.
