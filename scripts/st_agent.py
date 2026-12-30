#!/usr/bin/env python3
"""Runs Syncthing for fpp-plugin-syncthing. Started by the systemd unit as user fpp.

The agent owns a private Syncthing instance (its own home folder, API on
127.0.0.1 only) and is the only thing that configures it:

  config/plugin.fpp-plugin-syncthing        settings, written by the plugin page
  plugindata/fpp-plugin-syncthing/devices.json   the computers to sync with

Both are re-read when they change, so the page never has to restart anything.

Two modes:

  backup   one send-only folder on the media directory, limited by .stignore to
           the parts the user picked. Nothing is ever written to the player.
  player   one receive-only folder in plugindata/.../incoming. Finished files are
           hard-linked into sequences/, music/, ... by file type while the player
           is idle. Syncthing never works inside FPP's own media folders, so its
           marker and temporary files don't show up in FPP's file manager.

While FPP plays something, the folder is paused (no hashing, no SD card writes).
"""

import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

REPO = "fpp-plugin-syncthing"
MEDIA = os.environ.get("MEDIADIR", "/home/fpp/media")
LOGDIR = os.environ.get("LOGDIR", os.path.join(MEDIA, "logs"))
DATA = os.path.join(MEDIA, "plugindata", REPO)
HOME = os.path.join(DATA, "syncthing")
INCOMING = os.path.join(DATA, "incoming")
DEVICES = os.path.join(DATA, "devices.json")
INSTALLED = os.path.join(DATA, "installed.json")
SETTINGS = os.path.join(MEDIA, "config", "plugin." + REPO)
RUNDIR = os.environ.get("ST_RUNDIR", "/dev/shm/" + REPO)
STATE = os.path.join(RUNDIR, "state.json")
LOG = os.path.join(LOGDIR, "plugin-" + REPO + ".log")

FPP_STATUS = os.environ.get("ST_FPP_STATUS", "http://127.0.0.1/api/fppd/status")
GUI = "127.0.0.1:" + os.environ.get("ST_GUI_PORT", "28384")
LISTEN_PORT = os.environ.get("ST_LISTEN_PORT", "22000")
TICK = float(os.environ.get("ST_TICK", "5"))
IDLE_SECS = float(os.environ.get("ST_IDLE_SECS", "30"))     # idle this long before syncing resumes
INSTALL_RESCAN = 300                                        # re-check incoming/ at least this often

DEFAULTS = {
    "Enabled": "0",
    "Mode": "backup",
    "BackupItems": "config,playlists,sequences,music,videos,images,effects,scripts",
    "PlayerTypes": "fseq,audio",
    "ShowId": "fpp-show",
    "PauseWhilePlaying": "1",
    "InternetSync": "0",
    "DeleteRemoved": "0",
}

BACKUP_DIRS = ("config", "playlists", "sequences", "music", "videos", "images", "effects", "scripts")

# Player mode: file type -> (extensions, media folder)
PLAYER_TYPES = {
    "fseq": (("fseq",), "sequences"),
    "eseq": (("eseq",), "effects"),
    "audio": (("mp3", "ogg", "m4a", "m4p", "wav", "au", "wma", "flac", "aac"), "music"),
    "video": (("mp4", "mkv", "avi", "mov", "mpg", "mpeg"), "videos"),
    "image": (("jpg", "jpeg", "png", "gif"), "images"),
}

IGNORE_HEADER = "// Written by " + REPO + ". Changes here are overwritten."

DEVICE_ID = re.compile(r"^[A-Z2-7]{7}(-[A-Z2-7]{7}){7}$")

stopping = threading.Event()
wake = threading.Event()
_last_logged = {}


def log(msg):
    # Opened for every write so it follows FPP's log rotation.
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def log_limited(key, msg, every=3600):
    """Log msg at most once per `every` seconds, so a lasting fault can't fill the log."""
    now = time.monotonic()
    if key not in _last_logged or now - _last_logged[key] >= every:
        if len(_last_logged) > 500:
            _last_logged.clear()
        _last_logged[key] = now
        log(msg)


def write_atomic(path, text, mode=0o600):
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


# ---------------------------------------------------------------- settings

def read_settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8", errors="replace") as f:
            for line in f:
                key, sep, val = line.partition("=")
                if sep and key.strip() in s:
                    s[key.strip()] = val.strip().strip('"')
    except OSError:
        pass
    if s["Mode"] not in ("backup", "player"):
        s["Mode"] = "backup"
    if not re.match(r"^[A-Za-z0-9._-]{1,64}$", s["ShowId"]):
        s["ShowId"] = DEFAULTS["ShowId"]
    return s


def read_devices():
    out = []
    for d in read_json(DEVICES, []):
        if isinstance(d, dict) and DEVICE_ID.match(str(d.get("id", ""))):
            out.append(d)
    return out


def split(csv, allowed):
    have = [x.strip() for x in csv.split(",")]
    return [a for a in allowed if a in have]


# ---------------------------------------------------------------- Syncthing

class ApiError(Exception):
    pass


class Syncthing:
    def __init__(self):
        self.key = ""
        self.proc = None
        self.my_id = ""

    def prepare(self, settings):
        """Create the instance if needed, and set what must be right before
        it first touches the network."""
        cfg = os.path.join(HOME, "config.xml")
        if not os.path.isfile(cfg):
            os.makedirs(HOME, mode=0o700, exist_ok=True)
            r = subprocess.run(["syncthing", "generate", "--home=" + HOME, "--no-default-folder"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               timeout=120, check=False)
            if r.returncode != 0 or not os.path.isfile(cfg):
                raise ApiError("syncthing generate failed: " + r.stdout[-400:])
            log("created a new Syncthing identity for this player")
        os.chmod(HOME, 0o700)

        tree = ET.parse(cfg)
        root = tree.getroot()
        gui = root.find("gui")
        if gui is None:
            gui = ET.SubElement(root, "gui")
        gui.set("enabled", "true")
        gui.set("tls", "false")
        self._set(gui, "address", GUI)
        node = gui.find("apikey")
        if node is None or not node.text:
            self._set(gui, "apikey", secrets.token_urlsafe(24))
        self.key = gui.find("apikey").text

        opts = root.find("options")
        if opts is None:
            opts = ET.SubElement(root, "options")
        for k, v in self.options(settings).items():
            if isinstance(v, list):
                for old in opts.findall(self._xml_name(k)):
                    opts.remove(old)
                for item in v:
                    ET.SubElement(opts, self._xml_name(k)).text = item
            else:
                self._set(opts, k, str(v).lower() if isinstance(v, bool) else str(v))

        # Come up paused: the player may be booting straight into a show.
        for folder in root.findall("folder"):
            self._set(folder, "paused", "true")

        tmp = cfg + ".new"
        tree.write(tmp, encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, cfg)

    @staticmethod
    def _set(parent, name, value):
        node = parent.find(name)
        if node is None:
            node = ET.SubElement(parent, name)
        node.text = value

    @staticmethod
    def _xml_name(key):
        return {"listenAddresses": "listenAddress"}.get(key, key)

    @staticmethod
    def options(s):
        net = s["InternetSync"] == "1"
        listen = ["tcp://:" + LISTEN_PORT, "quic://:" + LISTEN_PORT]
        if net:
            listen.append("dynamic+https://relays.syncthing.net/endpoint")
        return {
            "listenAddresses": listen,
            "globalAnnounceEnabled": net,
            "relaysEnabled": net,
            "natEnabled": net,
            "localAnnounceEnabled": True,
            "urAccepted": -1,                 # no usage reports
            "crashReportingEnabled": False,
            "autoUpgradeIntervalH": 0,        # apt updates it
            "startBrowser": False,
            "maxFolderConcurrency": 1,
            "progressUpdateIntervalS": -1,    # no per-file progress events
        }

    def start(self):
        env = dict(os.environ, STNOUPGRADE="1", STNODEFAULTFOLDER="1")
        self.proc = subprocess.Popen(
            ["syncthing", "serve", "--home=" + HOME, "--no-browser", "--no-restart", "--logflags=0"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", env=env)
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()

    @staticmethod
    def _pump(proc):
        # Only problems go to the plugin log, and a repeating one once an hour.
        for line in proc.stdout:
            line = line.strip()
            if re.search(r"\b(WARNING|ERROR|FATAL|WRN|ERR|panic)\b", line):
                log_limited(re.sub(r"\d+", "#", line)[:120], "syncthing: " + line[:400])

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def call(self, method, path, body=None, timeout=15):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request("http://" + GUI + "/rest/" + path, data=data, method=method)
        req.add_header("X-API-Key", self.key)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise ApiError("%s %s: %s %s" % (method, path, e.code,
                                             e.read(300).decode("utf-8", "replace").strip())) from e
        except (OSError, ValueError) as e:
            raise ApiError("%s %s: %s" % (method, path, e)) from e
        try:
            return json.loads(raw) if raw.strip() else None
        except ValueError:
            return None

    def wait_ready(self, limit=120):
        end = time.monotonic() + limit
        while time.monotonic() < end and not stopping.is_set():
            if self.proc.poll() is not None:
                raise ApiError("syncthing exited with code %s" % self.proc.returncode)
            try:
                self.my_id = self.call("GET", "system/status", timeout=5)["myID"]
                return
            except (ApiError, KeyError, TypeError):
                stopping.wait(0.5)
        raise ApiError("syncthing did not start answering")


# ---------------------------------------------------------------- folders

def device_short(my_id):
    return my_id.split("-")[0].lower()


def folder_for(settings, my_id):
    """The one folder this mode uses: (folder settings, .stignore text)."""
    host = socket.gethostname()
    if settings["Mode"] == "player":
        lines = [IGNORE_HEADER, "// Only show files; the rest of the show folder stays on the computer.",
                 "(?i)Backup", "(?i)/.trash*"]
        for t in split(settings["PlayerTypes"], PLAYER_TYPES):
            lines += ["(?i)!*." + ext for ext in PLAYER_TYPES[t][0]]
        lines.append("*")
        return {
            "id": settings["ShowId"],
            "label": "FPP show",
            "path": INCOMING,
            "type": "receiveonly",
            "rescanIntervalS": 3600,
            "maxConflicts": 0,
            "minDiskFree": {"value": 5, "unit": "%"},
        }, "\n".join(lines) + "\n"

    lines = [IGNORE_HEADER, "// Only the parts of the media folder chosen on the plugin page."]
    items = split(settings["BackupItems"], BACKUP_DIRS)
    if "config" in items:
        lines.append("!/settings")          # FPP's main settings file
    lines += ["!/" + d for d in items]
    lines.append("*")
    return {
        "id": "fpp-backup-" + device_short(my_id),
        "label": host + " backup",
        "path": MEDIA,
        "type": "sendonly",
        "rescanIntervalS": 900,
        "maxConflicts": 0,
        "minDiskFree": {"value": 1, "unit": "%"},
    }, "\n".join(lines) + "\n"


def write_ignores(path, text):
    """Returns True if the file changed. Never overwrites somebody else's."""
    f = os.path.join(path, ".stignore")
    try:
        with open(f, encoding="utf-8", errors="replace") as h:
            old = h.read()
    except FileNotFoundError:
        old = None
    if old == text:
        return False
    if old and not old.startswith(IGNORE_HEADER):
        raise ApiError(f + " was not written by this plugin. Move it away to use this mode.")
    write_atomic(f, text, 0o644)
    return True


def subset_equal(have, want):
    return all(have.get(k) == v for k, v in want.items())


class Agent:
    def __init__(self):
        self.st = Syncthing()
        self.settings = read_settings()
        self.devices = read_devices()
        self.stamp = self._stamp()
        self.folder = None
        self.paused = True
        self.playing = None          # None = FPP's status is not known
        self.idle_since = None
        self.error = ""
        self.install_key = None
        self.last_install = 0
        self.last_result = {"installed": 0, "problems": [], "time": 0}

    @staticmethod
    def _stamp():
        return (mtime(SETTINGS), mtime(DEVICES))

    # -- configuration

    def apply(self):
        """Make Syncthing's configuration match the settings and device list."""
        st, s = self.st, self.settings

        want = st.options(s)
        if not subset_equal(st.call("GET", "config/options"), want):
            st.call("PATCH", "config/options", want)

        have = {d["deviceID"]: d for d in st.call("GET", "config/devices")}
        ids = [st.my_id]
        for d in self.devices:
            if d["id"] == st.my_id:
                continue
            ids.append(d["id"])
            addr = d.get("address") or "dynamic"
            # A fixed address is tried as well as, not instead of, discovery.
            want = {"deviceID": d["id"], "name": d.get("name") or d["id"][:7],
                    "addresses": ["dynamic"] if addr == "dynamic" else [addr, "dynamic"],
                    "introducer": False, "autoAcceptFolders": False, "paused": False}
            base = have.get(d["id"]) or st.call("GET", "config/defaults/device") or {}
            if d["id"] not in have or not subset_equal(base, want):
                st.call("PUT", "config/devices/" + d["id"], dict(base, **want))
        host = socket.gethostname()
        if st.my_id in have and have[st.my_id].get("name") != host:
            st.call("PATCH", "config/devices/" + st.my_id, {"name": host})

        want, ignores = folder_for(s, st.my_id)
        folders = {f["id"]: f for f in st.call("GET", "config/folders")}
        # Remove the other mode's folder before touching this one. That only
        # forgets the share; no files are deleted.
        for fid in folders:
            if fid != want["id"]:
                st.call("DELETE", "config/folders/" + urllib.parse.quote(fid))
                log("stopped sharing folder " + fid)

        os.makedirs(want["path"], exist_ok=True)
        changed = write_ignores(want["path"], ignores)
        # Made here so Syncthing doesn't make it with a file inside.
        os.makedirs(os.path.join(want["path"], ".stfolder"), exist_ok=True)
        base = folders.get(want["id"])
        full = dict(want, ignorePerms=True, fsWatcherEnabled=False, hashers=1)
        if base is None or not subset_equal(base, full) or \
                {d["deviceID"] for d in base.get("devices", [])} != set(ids):
            body = dict(base or st.call("GET", "config/defaults/folder") or {})
            body.update(full, paused=self.paused, devices=[{"deviceID": i} for i in ids])
            st.call("PUT", "config/folders/" + urllib.parse.quote(want["id"]), body)
            log("folder %s (%s) shared with %d device(s)" % (want["id"], want["type"], len(ids) - 1))
        elif changed and not self.paused:
            self.scan(want["id"])
        for did in have:
            if did not in ids:
                st.call("DELETE", "config/devices/" + did)
        self.folder = want
        self.install_key = None

    def scan(self, fid):
        # The reply comes when the scan is over, which can take a long time.
        path = "db/scan?folder=" + urllib.parse.quote(fid)

        def run():
            try:
                self.st.call("POST", path, timeout=3600)
            except ApiError as e:
                log_limited("scan", str(e))
        threading.Thread(target=run, daemon=True).start()

    # -- keeping out of the way of a show

    @staticmethod
    def fpp_playing():
        try:
            with urllib.request.urlopen(FPP_STATUS, timeout=4) as r:
                j = json.loads(r.read())
        except (OSError, ValueError):
            return None
        if not isinstance(j, dict) or "status_name" not in j:
            return None
        try:
            if int(j.get("status", 0)) != 0:
                return True
        except (TypeError, ValueError):
            pass
        # "playing background" is background audio with no show running.
        return j["status_name"] not in ("idle", "stopped", "testing", "playing background")

    def update_pause(self):
        now = time.monotonic()
        self.playing = self.fpp_playing()
        if self.settings["PauseWhilePlaying"] != "1":
            pause = False
        elif self.playing is False:
            if self.idle_since is None:
                self.idle_since = now
            pause = self.paused and now - self.idle_since < IDLE_SECS
        else:
            # Playing, or FPP isn't answering: assume a show could be running.
            self.idle_since = None
            pause = True
        if pause != self.paused:
            # Folder settings alone; devices stay connected so the other
            # end can see the player is there.
            self.st.call("PATCH", "config/folders/" + urllib.parse.quote(self.folder["id"]), {"paused": pause})
            self.paused = pause

    # -- player mode: put finished files where FPP looks for them

    def install_files(self):
        if self.settings["Mode"] != "player" or self.paused:
            return
        try:
            d = self.st.call("GET", "db/status?folder=" + urllib.parse.quote(self.folder["id"]))
        except ApiError:
            return
        key = (d.get("sequence"), d.get("localFiles"), mtime(INSTALLED))
        now = time.monotonic()
        if key == self.install_key and now - self.last_install < INSTALL_RESCAN:
            return
        # Deletions are only believed once Syncthing has nothing left to do.
        settled = d.get("state") == "idle" and not d.get("needTotalItems")
        self.last_result = install_pass(self.settings, settled)
        self.install_key = (d.get("sequence"), d.get("localFiles"), mtime(INSTALLED))
        self.last_install = now

    # -- main loop

    def save_state(self):
        os.makedirs(RUNDIR, mode=0o755, exist_ok=True)
        write_atomic(STATE, json.dumps({
            "time": int(time.time()),
            "myID": self.st.my_id,
            "mode": self.settings["Mode"],
            "folder": self.folder["id"] if self.folder else "",
            "paused": self.paused,
            "playing": self.playing,
            "error": self.error,
            "install": self.last_result,
        }), 0o644)

    def run(self):
        self.save_state()
        self.st.prepare(self.settings)
        self.st.start()
        self.st.wait_ready()
        log("syncthing started, mode " + self.settings["Mode"])
        pending = True
        while not stopping.is_set():
            if self.st.proc.poll() is not None:
                raise ApiError("syncthing exited with code %s" % self.st.proc.returncode)
            stamp = self._stamp()
            if stamp != self.stamp:
                self.stamp = stamp
                self.settings, self.devices = read_settings(), read_devices()
                pending = True
            try:
                if pending:
                    self.apply()
                    pending = False
                self.update_pause()
                self.install_files()
                self.error = ""
            except (ApiError, OSError) as e:
                self.error = str(e)
                log_limited("loop:" + self.error[:80], self.error)
            self.save_state()
            wake.wait(TICK)
            wake.clear()


def valid_sequence(path):
    """xLights fills in an FSEQ as it renders; don't hand FPP one with no header yet."""
    try:
        with open(path, "rb") as f:
            return f.read(4) in (b"PSEQ", b"FSEQ", b"ESEQ")
    except OSError:
        return False


def place(src, dst):
    """Make dst the same file as src without FPP ever seeing half of it.
    A hard link needs no extra space; copy where the file system has none."""
    tmp = os.path.join(os.path.dirname(dst), "." + REPO + ".tmp")
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    try:
        try:
            os.link(src, tmp)
        except OSError:
            shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def install_pass(settings, settled):
    """Copy new and changed files from incoming/ into FPP's folders.

    installed.json remembers what was put where. A file is only replaced when
    the computer's copy changes, so a file the user replaces or deletes on the
    player stays that way until then.
    """
    ext_dir = {}
    for t in split(settings["PlayerTypes"], PLAYER_TYPES):
        exts, d = PLAYER_TYPES[t]
        ext_dir.update({e: d for e in exts})

    found, problems = {}, []
    for base, dirs, files in os.walk(INCOMING):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            ext = name.rpartition(".")[2].lower()
            if name.startswith((".", "~syncthing~")) or ext not in ext_dir:
                continue
            target = ext_dir[ext] + "/" + name       # FPP's folders are flat
            src = os.path.join(base, name)
            if target in found:                      # the one nearest the top wins
                problems.append("%s is in more than one folder; using %s" % (
                    name, os.path.relpath(found[target], INCOMING)))
                continue
            found[target] = src

    old = read_json(INSTALLED, {})
    new = {}
    count = 0
    for target, src in found.items():
        dst = os.path.join(MEDIA, target)
        rec = old.get(target)
        try:
            st = os.stat(src)
            sig = [st.st_mtime_ns, st.st_size]
            if rec == sig:
                new[target] = rec
                continue
            if target.startswith(("sequences/", "effects/")) and not valid_sequence(src):
                problems.append(os.path.basename(src) + " is not a finished sequence yet")
                if rec:
                    new[target] = rec
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            place(src, dst)
            new[target] = sig
            count += 1
            log("updated " + target)
        except OSError as e:
            problems.append("%s: %s" % (target, e.strerror or e))
            if rec:
                new[target] = rec

    for target, rec in old.items():
        if target in found:
            continue
        if not settled:
            new[target] = rec
            continue
        if settings["DeleteRemoved"] == "1" and target.rpartition(".")[2].lower() in ext_dir:
            dst = os.path.join(MEDIA, target)
            try:
                st = os.stat(dst)
                if [st.st_mtime_ns, st.st_size] == rec:      # still the copy we put there
                    os.unlink(dst)
                    log("deleted " + target + " (deleted on the computer)")
            except OSError:
                pass

    if new != old:
        write_atomic(INSTALLED, json.dumps(new, indent=0, sort_keys=True))
    for p in problems:
        log_limited("install:" + p, p, 86400)
    return {"installed": len(new), "updated": count, "problems": problems[:10], "time": int(time.time())}


def main():
    def on_signal(_sig, _frame):
        stopping.set()
        wake.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    os.umask(0o022)
    os.makedirs(DATA, exist_ok=True)
    agent = Agent()
    rc = 0
    try:
        agent.run()
    except (ApiError, OSError, subprocess.SubprocessError, ET.ParseError) as e:
        if not stopping.is_set():
            agent.error = str(e)
            log("stopped: " + agent.error)
            agent.save_state()
            rc = 1          # systemd starts us again after a while
    finally:
        agent.st.stop()
    if rc == 0:
        shutil.rmtree(RUNDIR, ignore_errors=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
