<?php
// REST endpoints, served by FPP at /api/plugin/fpp-plugin-syncthing/<endpoint>
//
//   GET  status        install/run state, this player's ID, computers, progress, settings
//   GET  qr            {"png": base64} QR code of this player's ID
//   POST settings      save settings (see syncthingSettingDefaults)
//   POST start         turn syncing on
//   POST stop          turn it off
//   POST adddevice     {"id":"...","name":"...","address":"dynamic" or "tcp://host:port"}
//   POST removedevice  {"id":"..."}
//   POST scan          look for changed files now
//   POST recopy        player mode: copy every synced file into FPP's folders again
//   POST install       install syncthing if fpp_install.sh couldn't (offline)
//
// This file only writes the settings and devices.json; scripts/st_agent.py
// notices and configures Syncthing. Every function is prefixed syncthing so it
// can't clash with FPP's own.

function getEndpointsfppPluginSyncthing() {
    return array(
        array('method' => 'GET',  'endpoint' => 'status',       'callback' => 'syncthingApiStatus'),
        array('method' => 'GET',  'endpoint' => 'qr',           'callback' => 'syncthingApiQr'),
        array('method' => 'POST', 'endpoint' => 'settings',     'callback' => 'syncthingApiSettings'),
        array('method' => 'POST', 'endpoint' => 'start',        'callback' => 'syncthingApiStart'),
        array('method' => 'POST', 'endpoint' => 'stop',         'callback' => 'syncthingApiStop'),
        array('method' => 'POST', 'endpoint' => 'adddevice',    'callback' => 'syncthingApiAddDevice'),
        array('method' => 'POST', 'endpoint' => 'removedevice', 'callback' => 'syncthingApiRemoveDevice'),
        array('method' => 'POST', 'endpoint' => 'scan',         'callback' => 'syncthingApiScan'),
        array('method' => 'POST', 'endpoint' => 'recopy',       'callback' => 'syncthingApiRecopy'),
        array('method' => 'POST', 'endpoint' => 'install',      'callback' => 'syncthingApiInstall'),
    );
}

define('SYNCTHING_REPO', 'fpp-plugin-syncthing');
define('SYNCTHING_API', 'http://127.0.0.1:28384/');

// Setting name => default. Keep in step with DEFAULTS in scripts/st_agent.py.
function syncthingSettingDefaults() {
    return array(
        'Enabled' => '0',
        'Mode' => 'backup',               // backup (player -> computer) or player (computer -> player)
        'BackupItems' => 'config,playlists,sequences,music,videos,images,effects,scripts',
        'PlayerTypes' => 'fseq,audio',    // of fseq, eseq, audio, video, image
        'ShowId' => 'fpp-show',           // Syncthing folder ID in player mode
        'PauseWhilePlaying' => '1',
        'InternetSync' => '0',            // discovery servers, relays, UPnP
        'DeleteRemoved' => '0',           // player mode: follow deletions
    );
}

function syncthingSettings() {
    $out = array();
    foreach (syncthingSettingDefaults() as $k => $def) {
        $v = ReadSettingFromFile($k, SYNCTHING_REPO);
        $out[$k] = ($v === false) ? $def : $v;
    }
    return $out;
}

function syncthingDataDir() {
    global $settings;
    $media = isset($settings['mediaDirectory']) ? $settings['mediaDirectory'] : '/home/fpp/media';
    $dir = $media . '/plugindata/' . SYNCTHING_REPO;
    if (!is_dir($dir)) {
        @mkdir($dir, 0775, true);
    }
    return $dir;
}

function syncthingError($msg, $code = 400) {
    http_response_code($code);
    return json(array('status' => 'ERROR', 'message' => $msg));
}

// The JSON body of a POST, or null. Requiring the JSON content type stops
// another website's form from posting here through the user's browser.
function syncthingInput() {
    $type = isset($_SERVER['CONTENT_TYPE']) ? $_SERVER['CONTENT_TYPE'] : '';
    if (stripos($type, 'application/json') !== 0) {
        return null;
    }
    $in = json_decode(file_get_contents('php://input'), true);
    return is_array($in) ? $in : null;
}

function syncthingBadInput() {
    return syncthingError('Send a JSON body with Content-Type: application/json');
}

function syncthingHelper($action) {
    $out = array();
    $rc = 0;
    exec('timeout 40 sudo -n ' . escapeshellarg(__DIR__ . '/scripts/st_helper.sh') . ' '
        . escapeshellarg($action) . ' 2>&1', $out, $rc);
    return array($rc, implode("\n", $out));
}

function syncthingInstalled() {
    $rc = 0;
    $out = array();
    exec('command -v syncthing >/dev/null 2>&1', $out, $rc);
    return $rc == 0;
}

function syncthingActive() {
    $rc = 0;
    $out = array();
    exec('systemctl is-active --quiet ' . SYNCTHING_REPO, $out, $rc);
    return $rc == 0;
}

// What the agent last reported, or null if it isn't running.
function syncthingAgentState() {
    $j = json_decode((string)@file_get_contents('/dev/shm/' . SYNCTHING_REPO . '/state.json'), true);
    return is_array($j) ? $j : null;
}

// Call the local Syncthing. Returns the decoded reply (or the raw body), null on failure.
function syncthingRest($method, $path, $raw = false, $timeout = 4) {
    return syncthingHttp($method, 'rest/' . $path, $raw, $timeout);
}

function syncthingHttp($method, $path, $raw = false, $timeout = 4) {
    static $key = null;
    if ($key === null) {
        $key = '';
        $xml = (string)@file_get_contents(syncthingDataDir() . '/syncthing/config.xml');
        if (preg_match('#<apikey>([^<]+)</apikey>#', $xml, $m)) {
            $key = html_entity_decode($m[1], ENT_QUOTES | ENT_XML1);
        }
    }
    if ($key === '') {
        return null;
    }
    $ctx = stream_context_create(array('http' => array(
        'method' => $method,
        'header' => 'X-API-Key: ' . $key . "\r\nContent-Length: 0\r\nConnection: close",
        'timeout' => $timeout,
    )));
    $body = @file_get_contents(SYNCTHING_API . $path, false, $ctx);
    if ($body === false) {
        return null;
    }
    return $raw ? $body : json_decode($body, true);
}

function syncthingDevices() {
    $j = json_decode((string)@file_get_contents(syncthingDataDir() . '/devices.json'), true);
    return is_array($j) ? array_values(array_filter($j, 'is_array')) : array();
}

function syncthingSaveDevices($list) {
    $f = syncthingDataDir() . '/devices.json';
    if (@file_put_contents($f . '.new', json_encode(array_values($list), JSON_PRETTY_PRINT)) === false) {
        return false;
    }
    return @rename($f . '.new', $f);
}

function syncthingBool($v) {
    return ($v === true || $v === 1 || $v === '1' || $v === 'true' || $v === 'on') ? '1' : '0';
}

function syncthingApiStatus() {
    $agent = syncthingAgentState();
    $res = array(
        'installed' => syncthingInstalled(),
        'installState' => trim((string)@file_get_contents(syncthingDataDir() . '/install.state')),
        'running' => syncthingActive(),
        'ready' => false,
        'settings' => syncthingSettings(),
        'agent' => $agent,
        'devices' => array(),
        'pending' => array(),
        'folder' => null,
    );
    if (!$res['running']) {
        // The agent's last words, if it gave up and is waiting to be restarted.
        return json($res);
    }

    $folder = $agent && !empty($agent['folder']) ? $agent['folder'] : '';
    $conns = syncthingRest('GET', 'system/connections');
    $res['ready'] = is_array($conns);
    $stats = $res['ready'] ? syncthingRest('GET', 'stats/device') : null;

    if ($res['ready'] && $folder !== '') {
        $f = syncthingRest('GET', 'db/status?folder=' . rawurlencode($folder));
        if (is_array($f)) {
            foreach (array('state', 'error', 'globalFiles', 'globalBytes', 'localFiles', 'localBytes',
                           'needFiles', 'needBytes', 'pullErrors') as $k) {
                $res['folder'][$k] = isset($f[$k]) ? $f[$k] : null;
            }
        }
    }

    $known = array();
    foreach (syncthingDevices() as $d) {
        $id = isset($d['id']) ? $d['id'] : '';
        $known[$id] = true;
        $c = isset($conns['connections'][$id]) ? $conns['connections'][$id] : array();
        $row = array(
            'id' => $id,
            'name' => isset($d['name']) ? $d['name'] : '',
            'address' => isset($d['address']) ? $d['address'] : 'dynamic',
            'connected' => !empty($c['connected']),
            'type' => isset($c['type']) ? $c['type'] : '',
            'lastSeen' => isset($stats[$id]['lastSeen']) ? $stats[$id]['lastSeen'] : '',
            'completion' => null,
        );
        if ($row['connected'] && $folder !== '' && $agent['mode'] === 'backup') {
            $p = syncthingRest('GET', 'db/completion?folder=' . rawurlencode($folder) . '&device=' . rawurlencode($id));
            if (is_array($p) && isset($p['completion'])) {
                $row['completion'] = $p['completion'];
                $row['needBytes'] = isset($p['needBytes']) ? $p['needBytes'] : 0;
                // "valid" once the other end has accepted the folder (Syncthing 1.20+)
                $row['accepted'] = !isset($p['remoteState']) || $p['remoteState'] !== 'notSharing';
            }
        }
        $res['devices'][] = $row;
    }

    if ($res['ready']) {
        $pend = syncthingRest('GET', 'cluster/pending/devices');
        foreach (is_array($pend) ? $pend : array() as $id => $p) {
            if (!isset($known[$id])) {
                $res['pending'][] = array('id' => $id,
                    'name' => isset($p['name']) ? $p['name'] : '',
                    'address' => isset($p['address']) ? $p['address'] : '');
            }
        }
    }
    return json($res);
}

function syncthingApiQr() {
    $agent = syncthingAgentState();
    $id = $agent && isset($agent['myID']) ? $agent['myID'] : '';
    if ($id === '') {
        return syncthingError('Syncthing is not running', 409);
    }
    $png = syncthingHttp('GET', 'qr/?text=' . rawurlencode($id), true);
    return $png ? json(array('png' => base64_encode($png))) : syncthingError('No QR code available', 500);
}

function syncthingApiSettings() {
    $in = syncthingInput();
    if ($in === null) {
        return syncthingBadInput();
    }
    $new = array();
    foreach (array('PauseWhilePlaying', 'InternetSync', 'DeleteRemoved') as $k) {
        if (array_key_exists($k, $in)) {
            $new[$k] = syncthingBool($in[$k]);
        }
    }
    if (array_key_exists('Mode', $in)) {
        if (!in_array($in['Mode'], array('backup', 'player'), true)) {
            return syncthingError('Mode must be backup or player');
        }
        $new['Mode'] = $in['Mode'];
    }
    $lists = array(
        'BackupItems' => array('config', 'playlists', 'sequences', 'music', 'videos', 'images', 'effects', 'scripts'),
        'PlayerTypes' => array('fseq', 'eseq', 'audio', 'video', 'image'),
    );
    foreach ($lists as $k => $allowed) {
        if (array_key_exists($k, $in)) {
            $have = is_array($in[$k]) ? $in[$k] : explode(',', (string)$in[$k]);
            $keep = array_values(array_intersect($allowed, $have));
            if (empty($keep)) {
                return syncthingError('Choose at least one kind of file');
            }
            $new[$k] = implode(',', $keep);
        }
    }
    if (array_key_exists('ShowId', $in)) {
        if (!is_string($in['ShowId']) || !preg_match('/^[A-Za-z0-9._-]{1,64}$/D', $in['ShowId'])) {
            return syncthingError('Folder ID may use letters, digits, dots, dashes and underscores (max 64)');
        }
        $new['ShowId'] = $in['ShowId'];
    }
    foreach ($new as $k => $v) {
        WriteSettingToFile($k, $v, SYNCTHING_REPO);
    }
    return json(array('status' => 'OK', 'settings' => syncthingSettings()));
}

function syncthingApiStart() {
    if (syncthingInput() === null) {
        return syncthingBadInput();
    }
    if (!syncthingInstalled()) {
        return syncthingError('Syncthing is not installed yet');
    }
    WriteSettingToFile('Enabled', '1', SYNCTHING_REPO);
    list($rc, $out) = syncthingHelper('start');
    return $rc == 0 ? json(array('status' => 'OK')) : syncthingError('Could not start: ' . $out, 500);
}

function syncthingApiStop() {
    if (syncthingInput() === null) {
        return syncthingBadInput();
    }
    WriteSettingToFile('Enabled', '0', SYNCTHING_REPO);
    list($rc, $out) = syncthingHelper('stop');
    return $rc == 0 ? json(array('status' => 'OK')) : syncthingError('Could not stop: ' . $out, 500);
}

function syncthingApiAddDevice() {
    $in = syncthingInput();
    if ($in === null) {
        return syncthingBadInput();
    }
    // Syncthing checks the ID's check digits and puts it in standard form.
    $id = isset($in['id']) && is_string($in['id']) ? strtoupper(trim($in['id'])) : '';
    if (!preg_match('/^[A-Z0-9 -]{52,80}$/D', $id)) {
        return syncthingError('That is not a Syncthing device ID');
    }
    $chk = syncthingRest('GET', 'svc/deviceid?id=' . rawurlencode($id));
    if (!is_array($chk)) {
        return syncthingError('Turn syncing on before adding a computer', 409);
    }
    if (empty($chk['id'])) {
        return syncthingError('That is not a valid Syncthing device ID; check it for typing mistakes');
    }
    $id = $chk['id'];
    $agent = syncthingAgentState();
    if ($agent && $agent['myID'] === $id) {
        return syncthingError("That is this player's own ID. Enter the ID of the computer.");
    }
    $name = isset($in['name']) && is_string($in['name']) ? trim(preg_replace('/[\x00-\x1f]/', '', $in['name'])) : '';
    $addr = isset($in['address']) && is_string($in['address']) ? trim($in['address']) : '';
    if ($addr === '') {
        $addr = 'dynamic';
    }
    if ($addr !== 'dynamic') {
        if (strpos($addr, '://') === false) {
            $addr = 'tcp://' . $addr;
        }
        if (!preg_match('#^(tcp|quic)://(\[[0-9a-fA-F:]+\]|[A-Za-z0-9.-]+)(:\d{1,5})?$#D', $addr)) {
            return syncthingError('Address should look like 192.168.1.20 or tcp://192.168.1.20:22000');
        }
    }
    $list = array();
    foreach (syncthingDevices() as $d) {
        if (isset($d['id']) && $d['id'] !== $id) {
            $list[] = $d;
        }
    }
    $list[] = array('id' => $id, 'name' => substr($name, 0, 64), 'address' => $addr);
    return syncthingSaveDevices($list) ? json(array('status' => 'OK', 'id' => $id))
                                       : syncthingError('Could not save the device list', 500);
}

function syncthingApiRemoveDevice() {
    $in = syncthingInput();
    if ($in === null) {
        return syncthingBadInput();
    }
    $id = isset($in['id']) ? $in['id'] : '';
    $list = array();
    foreach (syncthingDevices() as $d) {
        if (!isset($d['id']) || $d['id'] !== $id) {
            $list[] = $d;
        }
    }
    return syncthingSaveDevices($list) ? json(array('status' => 'OK'))
                                       : syncthingError('Could not save the device list', 500);
}

function syncthingApiScan() {
    if (syncthingInput() === null) {
        return syncthingBadInput();
    }
    $agent = syncthingAgentState();
    if (!$agent || empty($agent['folder'])) {
        return syncthingError('Syncing is off', 409);
    }
    if (!empty($agent['paused'])) {
        return syncthingError('Paused while the player is busy; it will scan when the player is idle', 409);
    }
    // Syncthing answers when the scan is done, so only wait long enough to ask.
    syncthingRest('POST', 'db/scan?folder=' . rawurlencode($agent['folder']), true, 2);
    return json(array('status' => 'OK'));
}

function syncthingApiRecopy() {
    if (syncthingInput() === null) {
        return syncthingBadInput();
    }
    @unlink(syncthingDataDir() . '/installed.json');
    return json(array('status' => 'OK'));
}

function syncthingApiInstall() {
    if (syncthingInput() === null) {
        return syncthingBadInput();
    }
    if (syncthingInstalled()) {
        return json(array('status' => 'OK', 'message' => 'Already installed'));
    }
    @file_put_contents(syncthingDataDir() . '/install.state', "running\n");
    exec('nohup sudo -n ' . escapeshellarg(__DIR__ . '/scripts/st_helper.sh') . ' install > /dev/null 2>&1 &');
    return json(array('status' => 'OK', 'message' => 'Installing'));
}
?>
