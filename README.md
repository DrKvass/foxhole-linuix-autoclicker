# Foxhole Clicker

A small background clicker for Foxhole on Linux. Pick a point, set a rate, and
keep using your mouse elsewhere. Supports left click and Shift + left click.
Each game in a separate Proton prefix can have its own target, input mode, and click rate.

### Flatpak/sandboxed Steam setups are NOT supported!

## Setup

You'll need **x86-64 Linux**, Python 3.10+, Steam with Foxhole running through
Proton, and [native Protontricks](https://github.com/Matoking/protontricks).
`protontricks-launch` must be on your PATH. Use X11, or Wayland with Xwayland.

Extract the folder anywhere, open a terminal there, and run:

```bash
bash ./setup.sh
```

Setup uses your installed PySide6, or installs it in a local `.venv`. It also
downloads the official AutoHotkey v1 runtime and checks its SHA-256. No root
access is needed. If Python reports that venv is missing, install your distro's
Python venv package and retry.

Start Foxhole first, then:

```bash
bash ./launch.sh
```

For an application-menu shortcut, run `bash ./install-shortcut.sh`. Run it again
after moving the folder. Keep the whole folder together.

## Use

Choose an **Instance**, press **Set Target**, and click the desired point in that
game within 15 seconds. The selection click reaches the game. Press **Start / Pause**
to start clicking. Press **Stop** to pause and keep the target.

To run a second instance, select its entry and repeat. Switching the dropdown
leaves the first instance running. Use **Refresh** after starting another game.
Hover over an entry to see its Proton prefix.

**Alt+Backspace** controls the instance selected in the dropdown, even when
another window has focus. It selects a target if none is set, starts if paused,
and pauses if running. **Stop All** pauses every connected instance. **Exit**
closes all workers.

- **Input:** left click or Shift + left click.
- **Clicks per second:** switches units. 20 ms = 50 clicks/s. The minimum is 1 ms,
  but actual speed depends on Proton and the game.
- **Remember last point:** saves coordinates between launches.
- **Use saved coordinates:** your next selection identifies the game window but
  reuses the saved point. Leave this off to pick a new position.

On **KDE**, the desktop-wide hotkey is automatic if `dbus-python` is installed.
On **other desktops**, bind Alt+Backspace to `bash "/full/path/to/foxhole-clicker/helpers/toggle.sh"`
in keyboard settings. The controller buttons also remain available. Desktop hotkeys require the controller to be open.

## Notes

Tested in game on CachyOS/KDE with Proton; other distros haven't been tested in
game. 

Pure Wayland without Xwayland isn't supported.

Settings and logs live in `~/.local/share/foxhole-clicker/`. If startup fails,
check `controller.log` and the selected instance’s `sessions/<id>/launch.log`.
Each instance stores its own settings beside its log. Reselect after changing the game's layout
or resolution. Keep the game restored, not minimized.

For an unresponsive clicker, run `python3 ./helpers/emergency-kill.py --terminate`
(Linux 5.3+). Don't kill the entire Wine server—it would close Foxhole too.

This ZIP contains source only: no personal settings, binaries or fonts. The
project code is MIT licensed; downloaded dependencies keep their own licenses.
Use it where automation is allowed.
