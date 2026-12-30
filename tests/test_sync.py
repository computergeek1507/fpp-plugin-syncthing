#!/usr/bin/env python3
"""End-to-end test: the real agent and a second Syncthing playing the computer.

Not run on the player. Needs syncthing on PATH; uses only 127.0.0.1.
"""
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.join(HERE, "..", "scripts", "st_agent.py")
REPO = "fpp-plugin-syncthing"
T = tempfile.mkdtemp(prefix="sttest-")
MEDIA, PC = T + "/media", T + "/pc"
DATA = MEDIA + "/plugindata/" + REPO
STATUS = {"status": 0, "status_name": "idle"}
DEAD = [False]


class Fpp(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(500 if DEAD[0] else 200)
        self.end_headers()
        self.wfile.write(json.dumps(STATUS).encode())

    def log_message(self, *_):
        pass


def rest(base, key, method, path, body=None):
    r = urllib.request.Request("http://%s/rest/%s" % (base, path), method=method,
                               data=None if body is None else json.dumps(body).encode())
    r.add_header("X-API-Key", key)
    raw = urllib.request.urlopen(r, timeout=20).read()
    return json.loads(raw) if raw.strip() else None


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def get(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def until(what, fn, limit=60):
    end = time.time() + limit
    while time.time() < end:
        try:
            if fn():
                print("ok   " + what)
                return
        except Exception:
            pass
        time.sleep(0.3)
    print("FAIL " + what)
    print(get(MEDIA + "/logs/plugin-%s.log" % REPO).decode())
    print(get(T + "/run/state.json"))
    raise SystemExit(1)


def check(what, ok):
    until(what, lambda: ok, 0.1)


def settings(**kw):
    put(MEDIA + "/config/plugin." + REPO, "".join('%s = "%s"\n' % x for x in kw.items()).encode())


def state():
    return json.loads(get(T + "/run/state.json"))


def key_of(home):
    return re.search(r"<apikey>(.*?)</apikey>", get(home + "/config.xml").decode()).group(1)


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fpp)
threading.Thread(target=web.serve_forever, daemon=True).start()
procs = []
ENV = dict(os.environ, MEDIADIR=MEDIA, LOGDIR=MEDIA + "/logs", ST_RUNDIR=T + "/run", ST_TICK="0.5", ST_IDLE_SECS="1",
           ST_LISTEN_PORT="22901", ST_GUI_PORT="28901",
           ST_FPP_STATUS="http://127.0.0.1:%d/" % web.server_port)


def start_agent():
    p = subprocess.Popen([sys.executable, AGENT], env=ENV)
    procs.append(p)
    return p


try:
    for d in ("config", "logs", "sequences", "music", "playlists", "plugins/x"):
        os.makedirs(MEDIA + "/" + d)
    settings(Enabled="1", Mode="player")

    # The computer
    subprocess.run(["syncthing", "generate", "--home=" + T + "/pchome", "--no-default-folder"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cfg = get(T + "/pchome/config.xml").decode()
    cfg = re.sub(r"(<gui.*?<address>).*?(</address>)", r"\g<1>127.0.0.1:28902\2", cfg, flags=re.S)
    cfg = cfg.replace("<listenAddress>default", "<listenAddress>tcp://127.0.0.1:22902")
    for o in ("globalAnnounceEnabled", "localAnnounceEnabled", "relaysEnabled", "natEnabled", "crashReportingEnabled"):
        cfg = cfg.replace("<%s>true" % o, "<%s>false" % o)
    put(T + "/pchome/config.xml", cfg.replace("<reconnectionIntervalS>60", "<reconnectionIntervalS>5").encode())
    procs.append(subprocess.Popen(["syncthing", "serve", "--home=" + T + "/pchome", "--no-browser", "--no-restart"],
                                  stdout=subprocess.DEVNULL))
    pckey = key_of(T + "/pchome")

    def pc(m, p, b=None):
        return rest("127.0.0.1:28902", pckey, m, p, b)

    until("computer up", lambda: pc("GET", "system/ping"))
    pcid = pc("GET", "system/status")["myID"]

    # Player mode
    STATUS.update(status=1, status_name="playing")
    a = start_agent()
    until("agent up", lambda: state()["folder"] == "fpp-show")
    myid = state()["myID"]
    plkey = key_of(DATA + "/syncthing")

    def pl(m, p, b=None):
        return rest("127.0.0.1:28901", plkey, m, p, b)

    o = pl("GET", "config/options")
    check("no internet services or reports by default", not (
        o["globalAnnounceEnabled"] or o["relaysEnabled"] or o["natEnabled"] or o["crashReportingEnabled"]
        or o["urAccepted"] != -1 or o["autoUpgradeIntervalH"] or "default" in o["listenAddresses"]))
    check("home is private", os.stat(DATA + "/syncthing").st_mode & 0o77 == 0
          and os.stat(DATA + "/syncthing/config.xml").st_mode & 0o77 == 0)

    put(PC + "/Jingle.fseq", b"PSEQ" + b"1" * 300000)
    put(PC + "/sub/Carol.FSEQ", b"PSEQ" + b"2" * 1000)
    put(PC + "/sub/Jingle.fseq", b"PSEQ" + b"dup")
    put(PC + "/Audio/Jingle.mp3", b"mp3")
    put(PC + "/Partial.fseq", b"\0" * 5000)
    put(PC + "/Jingle.xsq", b"xsq")
    put(PC + "/picture.png", b"png")
    put(PC + "/Backup/Old.fseq", b"PSEQold")
    put(MEDIA + "/sequences/Jingle.fseq", b"PSEQ older one on the player")
    put(MEDIA + "/sequences/Mine.fseq", b"PSEQ only on the player")

    pc("PUT", "config/devices/" + myid, {"deviceID": myid, "name": "player", "addresses": ["tcp://127.0.0.1:22901"]})
    until("computer shows as pending on the player", lambda: pcid in pl("GET", "cluster/pending/devices"))
    put(DATA + "/devices.json", json.dumps([{"id": pcid, "name": "PC", "address": "tcp://127.0.0.1:22902"}]).encode())
    until("player offers the show folder", lambda: "fpp-show" in pc("GET", "cluster/pending/folders?device=" + myid))
    pc("PUT", "config/folders/fpp-show", {"id": "fpp-show", "path": PC, "type": "sendonly", "rescanIntervalS": 2,
                                          "fsWatcherEnabled": False, "devices": [{"deviceID": myid}]})
    until("connected", lambda: pl("GET", "system/connections")["connections"][pcid]["connected"])
    time.sleep(4)
    check("nothing arrives while playing", state()["paused"]
          and get(MEDIA + "/sequences/Jingle.fseq") == b"PSEQ older one on the player"
          and not any(f.endswith("seq") for f in os.listdir(DATA + "/incoming")))

    STATUS.update(status=0, status_name="idle")
    until("sequence replaces the player's", lambda: len(get(MEDIA + "/sequences/Jingle.fseq")) == 300004)
    until("subfolder and upper case extension", lambda: get(MEDIA + "/sequences/Carol.FSEQ"))
    until("audio goes to music", lambda: get(MEDIA + "/music/Jingle.mp3") == b"mp3")
    until("unfinished sequence reported", lambda: "Partial.fseq is not" in str(state()["install"]["problems"]))
    time.sleep(1)
    check("only show files", sorted(os.listdir(MEDIA + "/sequences")) == ["Carol.FSEQ", "Jingle.fseq", "Mine.fseq"]
          and not os.path.exists(DATA + "/incoming/Jingle.xsq") and not os.path.exists(DATA + "/incoming/Backup"))
    check("hard linked", os.stat(MEDIA + "/sequences/Carol.FSEQ").st_nlink == 2)

    put(PC + "/Jingle.fseq", b"PSEQ" + b"3" * 500)
    put(PC + "/Partial.fseq", b"PSEQ" + b"done")
    until("re-rendered sequence updates", lambda: get(MEDIA + "/sequences/Jingle.fseq") == b"PSEQ" + b"3" * 500)
    until("finished sequence arrives", lambda: get(MEDIA + "/sequences/Partial.fseq") == b"PSEQdone")

    os.unlink(PC + "/sub/Carol.FSEQ")
    until("deletion reaches staging", lambda: not os.path.exists(DATA + "/incoming/sub/Carol.FSEQ"))
    time.sleep(2)
    check("deletion ignored by default", get(MEDIA + "/sequences/Carol.FSEQ") is not None)
    settings(Enabled="1", Mode="player", DeleteRemoved="1")
    os.unlink(PC + "/Partial.fseq")
    until("deletion followed when asked", lambda: get(MEDIA + "/sequences/Partial.fseq") is None)
    check("player's own file untouched", get(MEDIA + "/sequences/Mine.fseq") is not None)

    os.unlink(MEDIA + "/music/Jingle.mp3")
    time.sleep(2)
    check("file deleted on the player stays deleted", get(MEDIA + "/music/Jingle.mp3") is None)
    os.unlink(DATA + "/installed.json")
    until("recopy brings it back", lambda: get(MEDIA + "/music/Jingle.mp3"))

    # Fail safe
    DEAD[0] = True
    until("paused when FPP's status can't be read", lambda: state()["paused"] and state()["playing"] is None)
    DEAD[0] = False
    until("resumes", lambda: not state()["paused"])
    STATUS.update(status_name="playing background")
    time.sleep(2)
    check("background audio doesn't pause it", not state()["paused"])
    STATUS.update(status_name="idle")

    # Restart: comes back by itself with the same identity
    a.send_signal(signal.SIGTERM)
    check("clean stop", a.wait(15) == 0 and not os.path.exists(T + "/run"))
    a = start_agent()
    until("restarts with the same ID", lambda: state()["myID"] == myid and not state()["paused"])

    # Backup mode
    put(MEDIA + "/settings", b"fppMode = player")
    put(MEDIA + "/playlists/Show.json", b"{}")
    put(MEDIA + "/config/backups/b.json", b"{}")
    put(MEDIA + "/plugins/x/code.php", b"x")
    put(MEDIA + "/videos/big.mp4", b"v")
    settings(Enabled="1", Mode="backup", BackupItems="config,playlists,sequences,music")
    fid = "fpp-backup-" + myid.split("-")[0].lower()
    until("player offers its backup", lambda: fid in pc("GET", "cluster/pending/folders?device=" + myid))
    check("show folder no longer shared", [f["id"] for f in pl("GET", "config/folders")] == [fid])
    B = T + "/nas"
    pc("PUT", "config/folders/" + fid, {"id": fid, "path": B, "type": "sendreceive", "rescanIntervalS": 2,
                                        "fsWatcherEnabled": False, "devices": [{"deviceID": myid}]})
    until("backup has the chosen parts", lambda: get(B + "/settings") and get(B + "/playlists/Show.json")
          and get(B + "/config/backups/b.json") and get(B + "/sequences/Mine.fseq"))
    until("backup is complete", lambda: pl("GET", "db/completion?folder=%s&device=%s" % (fid, pcid))["completion"] == 100)
    check("and nothing else", sorted(x for x in os.listdir(B) if x[0] != ".") ==
          ["config", "music", "playlists", "sequences", "settings"])
    check("nothing hidden in FPP's own folders", not [
        f for d in ("sequences", "music", "playlists", "config") for f in os.listdir(MEDIA + "/" + d) if f[0] == "."])
    put(B + "/playlists/Show.json", b"changed on the NAS")
    os.unlink(B + "/sequences/Mine.fseq")
    time.sleep(6)
    check("changes to the backup never reach the player", get(MEDIA + "/playlists/Show.json") == b"{}"
          and get(MEDIA + "/sequences/Mine.fseq") is not None)

    settings(Enabled="1", Mode="backup", InternetSync="1")
    until("internet services on when asked", lambda: pl("GET", "config/options")["relaysEnabled"])
    settings(Enabled="1", Mode="backup")
    until("and off again", lambda: not pl("GET", "config/options")["relaysEnabled"])
    put(DATA + "/devices.json", b"[]")
    until("removed computer is forgotten", lambda: [d["deviceID"] for d in pl("GET", "config/devices")] == [myid])

    a.send_signal(signal.SIGTERM)
    check("clean stop", a.wait(15) == 0)
    print("\nAll passed. Plugin log:\n" + get(MEDIA + "/logs/plugin-%s.log" % REPO).decode())
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
            p.wait(15)
    shutil.rmtree(T, ignore_errors=True)
