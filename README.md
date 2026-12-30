# fpp-plugin-syncthing

Keeps an FPP 9.x or 10.x player in sync with your own computers, using [Syncthing](https://syncthing.net). Two modes:

| Mode | Direction | What it does |
|---|---|---|
| **Backup** | player → computer | Keeps a copy of the player's configuration, playlists and media on a computer or NAS. Never changes the player. |
| **xLights to player** | computer → player | Share your xLights show folder. Rendered `.fseq` files and audio land in FPP's `sequences` and `music` folders by themselves. |

Syncing pauses while FPP is playing and resumes after it has been idle for 30 seconds. Files go only to computers you add, encrypted, over your own network unless you turn on internet syncing.

## Setting it up

Install the plugin from FPP's **Plugin Manager**, then open **Content Setup → Syncthing**.

1. Pick a mode, press **Save**, then **Turn on**.
2. Install Syncthing on your computer, choose **Add Remote Device** and enter the player's ID (or scan the QR code).
3. The computer shows up on the plugin page. Press **Add**. If it doesn't, enter its device ID by hand.
4. Your computer now offers a folder. Accept it:
   - **Backup:** choose where to keep the copy.
   - **xLights to player:** set **Folder Path** to your show folder and, under Advanced, **Folder Type** to **Send Only**.

**More than one player:** in xLights to player mode they all use the folder ID `fpp-show`, so on the computer you share the one folder with each of them. In Backup mode each player gets its own folder.

## Good to know

- **Same names are replaced.** In xLights to player mode a file on the player is replaced by the computer's file of the same name. After that it is only replaced when the computer's file changes.
- **Deletions** on the computer are ignored unless you turn on *Delete from the player when deleted on the computer*. Even then only files the plugin put there, and that haven't changed since, are deleted.
- **Folders are flattened.** FPP doesn't use subfolders, so if two folders hold a file with the same name, the one nearest the top is used and the page says so. `Backup` folders are skipped.
- **MultiSync remotes** that get sparse sequences from FPP Connect will get the full `.fseq` instead. That plays the same but is larger.
- **A player that runs a playlist all day** never becomes idle. Turn off *Pause while FPP is playing* there.
- **Backups include passwords.** FPP's configuration files hold its Wi-Fi, e-mail and MQTT passwords. Only back up to a computer you trust, or untick *Configuration*.
- **A backup is a mirror.** A file deleted on the player is deleted from the copy too. Turn on **File Versioning** for the folder on the computer to keep old versions.
- **Restoring** is by hand: copy files from the backup to the player with FPP's File Manager, and settings from `config/backups` with FPP's Backup page.

## Settings

| Setting | Default | |
|---|---|---|
| Pause while FPP is playing | on | Also stays paused when FPP's status can't be read |
| Sync over the internet | off | Uses the Syncthing project's discovery servers, relays and STUN, and asks your router to forward a port |
| Delete from the player… | off | xLights to player mode |
| Folder ID | `fpp-show` | xLights to player mode |

## How it works

`scripts/st_agent.py` runs as user `fpp` in a systemd service at low CPU and disk priority. It starts with `fppd` and stops with it. It runs its own Syncthing, separate from any you installed, with its API on `127.0.0.1:28384`. The agent sets all of that Syncthing's configuration from the plugin's settings, so changes made to it directly are overwritten.

In xLights to player mode files arrive in `plugindata/fpp-plugin-syncthing/incoming` and are hard-linked into FPP's folders once complete, so they take no extra space. On a drive without hard links (FAT, exFAT) they are copied and use twice the space.

### Ports

22000 TCP and UDP for syncing, 21027 UDP for finding computers on your network. Open only while syncing is on.

### API

Under `/api/plugin/fpp-plugin-syncthing/`. POSTs need `Content-Type: application/json`. Like FPP's own API there is no password.

| Method | Endpoint | |
|---|---|---|
| GET | `status` | run state, progress, computers, settings |
| GET | `qr` | QR code of the player's ID |
| POST | `settings` | `Mode`, `BackupItems`, `PlayerTypes`, `ShowId`, `PauseWhilePlaying`, `InternetSync`, `DeleteRemoved` |
| POST | `start`, `stop` | turn syncing on or off |
| POST | `adddevice` | `{"id": "…", "name": "…", "address": "192.168.1.20"}` |
| POST | `removedevice` | `{"id": "…"}` |
| POST | `scan` | look for changed files now |
| POST | `recopy` | copy every synced file into FPP's folders again |
| POST | `install` | retry installing the `syncthing` package |

### Uninstalling

Removes the service, the plugin's Syncthing identity and settings, its `.stignore` and `.stfolder` in the media folder, and the `syncthing` package if the plugin installed it. Files already synced stay on the player.

## Tests

`python3 tests/test_sync.py` runs the real agent against a second Syncthing standing in for your computer. It needs `syncthing` and `python3`, no FPP.
