# Foxhole Clicker

Background left-click, Shift+left-click or Alt+left-click for Foxhole on Linux.

## Setup

Use native Steam, Proton, Protontricks, Python 3.10+, and X11 or Xwayland.

Run `bash ./setup.sh` once. 
Start Foxhole, then run `bash ./launch.sh`.
Run `install-shortcut.sh` to get a start menu shortcut.

## Multiboxing

Run each client under the same Linux user with its own Proton prefix. Clients
sharing a prefix appear as one instance.

All detected clients connect automatically. The account table shows each one's
connection, target, rate, input mode, and whether it is clicking.

1. Choose an **Account** in the table or dropdown. Use **Refresh** if you just started another client.
2. Choose the click rate and input mode. Press **Set Target** and click a point in that game.
3. Repeat for each client, then press **Start All**. Each uses its own target,
   rate, and input mode. Accounts still connecting, selecting a target, or missing
   a valid target are skipped. The window reports how many accounts were started
   and skipped.

**Start / Pause** and **Stop** control the selected account. Switching accounts
leaves the others running. **Pause All** pauses every account and retains targets.

**Shift+Backspace** starts or pauses only the **focused Foxhole account**, using
its already designated spot. It does nothing in other apps, during target
selection, or if that account has no valid target. This shortcut runs in each
game's worker and does not follow the controller dropdown.

**Alt+Backspace** controls the selected instance when the shortcut is configured.

Select **Alt + left click** in the account's **Input** dropdown to use that mode.
Modifier clicks send a complete key-down/click/key-up sequence to the designated
window. They do not hold modifiers between clicks. Games that read hardware key
state may ignore background modifier messages; check the intended action in-game.

## Connection troubleshooting

Gamescope and containerized Steam clients can keep their X11 socket outside the
desktop's `/tmp/.X11-unix`. The launcher now creates a temporary socket alias
for that instance and removes it when the worker exits. The game keeps its own
display; no container settings need changing.

If a worker exits or fails to start, press **Refresh** to reconnect to the same
running game. The controller stays open while Foxhole is running. Each instance's
`~/.local/share/foxhole-clicker/sessions/<id>/launch.log` records the game display,
worker display, and launch errors.
