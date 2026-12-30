<style>
#syncthing .card { margin-bottom: 1rem; }
#syncthing .st-id { word-break: break-all; }
#syncthing .st-actions { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; }
#syncthing .st-checks { display: flex; flex-wrap: wrap; gap: .25rem 1.25rem; }
#syncthing .st-checks .form-check { display: flex; align-items: center; gap: .5rem; padding-left: 0; }
#syncthing .st-checks .form-check-input { float: none; margin: 0; }
#syncthing .form-text { margin-top: 0; }
#syncthing #stQr { width: 10rem; max-width: 100%; image-rendering: pixelated; }
#syncthing table td, #syncthing table th { vertical-align: middle; }
</style>

<div id="syncthing" class="container-fluid">
  <h2>Syncthing <span id="stBadge" class="badge bg-secondary align-middle fs-6">…</span></h2>

  <div id="stInstallCard" class="card" style="display:none">
    <div class="card-body">
      <h5 class="card-title">Syncthing is not installed</h5>
      <p id="stInstallMsg">The syncthing package could not be installed with the plugin. The player may have been offline.</p>
      <button id="stInstall" class="buttons btn-success">Install Syncthing</button>
      <span id="stInstallBusy" class="ms-2" style="display:none"><span class="spinner-border spinner-border-sm"></span> Installing, this can take a few minutes…</span>
    </div>
  </div>

  <div id="stMain" style="display:none">
    <div class="card">
      <div class="card-body">
        <h5 class="card-title">Status</h5>
        <p id="stSummary" class="mb-2"></p>
        <div id="stProblems"></div>
        <div class="st-actions">
          <button id="stStart" class="buttons btn-success" style="display:none">Turn on</button>
          <button id="stStop" class="buttons" style="display:none">Turn off</button>
          <button id="stScan" class="buttons" style="display:none">Look for changes now</button>
          <button id="stRecopy" class="buttons" style="display:none" title="Copy every synced file into FPP's folders again, replacing what is there">Copy all files again</button>
          <span id="stBusy" style="display:none"><span class="spinner-border spinner-border-sm"></span></span>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-body">
        <h5 class="card-title">What to sync</h5>
        <div class="form-check">
          <input class="form-check-input" type="radio" name="stMode" id="stModeBackup" value="backup">
          <label class="form-check-label" for="stModeBackup"><b>Backup</b>: this player &rarr; your computer</label>
          <div class="form-text">Keeps a copy of this player on a computer or NAS. Nothing on the player is changed.</div>
        </div>
        <div id="stBackupOpts" class="ms-4 my-2">
          <div class="st-checks" id="stBackupItems"></div>
          <div class="form-text">Configuration includes FPP's saved passwords (Wi-Fi, e-mail, MQTT), so only back up to a computer you trust.</div>
        </div>
        <div class="form-check mt-2">
          <input class="form-check-input" type="radio" name="stMode" id="stModePlayer" value="player">
          <label class="form-check-label" for="stModePlayer"><b>xLights to player</b>: your computer &rarr; this player</label>
          <div class="form-text">Share your xLights show folder. Rendered sequences and audio are put in the right FPP folders; everything else stays on the computer.</div>
        </div>
        <div id="stPlayerOpts" class="ms-4 my-2">
          <div class="st-checks" id="stPlayerTypes"></div>
          <div class="form-check form-switch mt-2"><input class="form-check-input" type="checkbox" id="stDelete">
            <label class="form-check-label" for="stDelete">Delete from the player when deleted on the computer</label>
            <div class="form-text">Only files this plugin put there. Off keeps them.</div></div>
          <label for="stShowId" class="form-label mt-2 mb-0">Folder ID</label>
          <input id="stShowId" class="form-control form-control-sm" style="max-width:20rem" maxlength="64">
          <div class="form-text">Use the same ID on every player that gets this show, so your computer shares one folder with all of them.</div>
        </div>
        <hr>
        <div class="form-check form-switch"><input class="form-check-input" type="checkbox" id="stPause">
          <label class="form-check-label" for="stPause">Pause while FPP is playing</label>
          <div class="form-text">Leave on for show players. Turn it off if this player runs a playlist all day, or it will never get a chance to sync.</div></div>
        <div class="form-check form-switch"><input class="form-check-input" type="checkbox" id="stInternet">
          <label class="form-check-label" for="stInternet">Sync over the internet</label>
          <div class="form-text">For a player at another location. Uses the Syncthing project's public discovery servers and relays; files stay encrypted between your devices. Off keeps syncing on your own network.</div></div>
        <div class="mt-3"><button id="stSave" class="buttons btn-success">Save</button></div>
      </div>
    </div>

    <div class="card" id="stDevCard" style="display:none">
      <div class="card-body">
        <h5 class="card-title">Computers</h5>
        <div id="stPending"></div>
        <div class="table-responsive">
          <table class="table table-sm table-striped mb-3" id="stDevTable">
            <thead><tr><th>Name</th><th>Status</th><th id="stProgHead">Progress</th><th></th></tr></thead>
            <tbody id="stDevices"></tbody>
          </table>
        </div>
        <div class="row g-3">
          <div class="col-12 col-lg-6">
            <h6>Add a computer</h6>
            <ol class="small ps-3">
              <li>Install Syncthing on the computer and open it.</li>
              <li>Choose <b>Add Remote Device</b> there and enter this player's ID.</li>
              <li>It appears here within a minute or so. Press <b>Add</b>. If it doesn't, enter the computer's ID below.</li>
              <li id="stAcceptHint"></li>
            </ol>
            <label for="stNewId" class="form-label mb-0">Computer's device ID</label>
            <input id="stNewId" class="form-control form-control-sm mb-2" autocomplete="off" spellcheck="false">
            <div class="row g-2">
              <div class="col-12 col-sm-6"><label for="stNewName" class="form-label mb-0">Name</label>
                <input id="stNewName" class="form-control form-control-sm" maxlength="64"></div>
              <div class="col-12 col-sm-6"><label for="stNewAddr" class="form-label mb-0">Address <span class="text-muted">(optional)</span></label>
                <input id="stNewAddr" class="form-control form-control-sm" placeholder="found automatically"></div>
            </div>
            <button id="stAdd" class="buttons btn-success mt-2">Add</button>
          </div>
          <div class="col-12 col-lg-6">
            <h6>This player's ID</h6>
            <code class="st-id" id="stMyId"></code>
            <div class="my-2"><button id="stCopy" class="buttons">Copy</button></div>
            <img id="stQr" alt="QR code of this player's ID" style="display:none">
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
(function () {
  var API = 'api/plugin/fpp-plugin-syncthing/';
  var BACKUP = [['config', 'Configuration'], ['playlists', 'Playlists'], ['sequences', 'Sequences'], ['music', 'Music'],
                ['videos', 'Videos'], ['images', 'Images'], ['effects', 'Effects'], ['scripts', 'Scripts']];
  var TYPES = [['fseq', 'Sequences (.fseq)'], ['audio', 'Audio'], ['video', 'Video'], ['image', 'Images'], ['eseq', 'Effects (.eseq)']];
  var timer = null, settingsLoaded = false, qrFor = '', last = null;

  function byId(id) { return document.getElementById(id); }
  function show(id, on) { byId(id).style.display = on ? '' : 'none'; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  function toast(msg, ok) {
    if ($.jGrowl) $.jGrowl(esc(msg), { themeState: ok ? 'success' : 'danger' });
    else alert(msg);
  }
  function errMsg(x) { return (x.responseJSON && x.responseJSON.message) || x.statusText || 'request failed'; }
  function post(ep, body) {
    show('stBusy', true);
    return $.ajax({ url: API + ep, type: 'POST', contentType: 'application/json', data: JSON.stringify(body || {}) })
      .fail(function (x) { toast(errMsg(x)); })
      .always(function () { show('stBusy', false); poll(); });
  }
  function size(n) {
    var u = ['B', 'KB', 'MB', 'GB', 'TB'], i = 0;
    n = Number(n) || 0;
    while (n >= 1000 && i < 4) { n /= 1000; i++; }
    return n.toFixed(i && n < 10 ? 1 : 0) + ' ' + u[i];
  }
  function checks(box, list, prefix) {
    byId(box).innerHTML = list.map(function (x) {
      return '<div class="form-check"><input class="form-check-input" type="checkbox" id="' + prefix + x[0] + '">' +
        '<label class="form-check-label" for="' + prefix + x[0] + '">' + x[1] + '</label></div>';
    }).join('');
  }
  function setChecks(list, prefix, csv) {
    var on = String(csv).split(',');
    list.forEach(function (x) { byId(prefix + x[0]).checked = on.indexOf(x[0]) >= 0; });
  }
  function getChecks(list, prefix) {
    return list.map(function (x) { return x[0]; }).filter(function (k) { return byId(prefix + k).checked; });
  }
  function modeOpts() {
    var player = byId('stModePlayer').checked;
    show('stPlayerOpts', player);
    show('stBackupOpts', !player);
  }
  function loadSettings(s) {
    byId('stModePlayer').checked = s.Mode === 'player';
    byId('stModeBackup').checked = s.Mode !== 'player';
    setChecks(BACKUP, 'stB_', s.BackupItems);
    setChecks(TYPES, 'stT_', s.PlayerTypes);
    byId('stShowId').value = s.ShowId;
    byId('stDelete').checked = s.DeleteRemoved === '1';
    byId('stPause').checked = s.PauseWhilePlaying === '1';
    byId('stInternet').checked = s.InternetSync === '1';
    modeOpts();
  }

  function overview(st) {
    var a = st.agent || {}, f = st.folder || {}, player = st.settings.Mode === 'player';
    var on = st.devices.filter(function (d) { return d.connected; }).length;
    var badge = 'Syncing', cls = 'bg-success', text = '';
    if (st.settings.Enabled !== '1' && !st.running) {
      badge = 'Off'; cls = 'bg-secondary';
      text = 'Syncing is off. Pick what to sync below and save, then turn it on.';
    } else if (!st.running) {
      badge = 'Stopped'; cls = 'bg-warning text-dark';
      text = 'Not running. It starts with FPP, and retries by itself after a fault.';
    } else if (!st.ready || !a.folder) {
      badge = 'Starting'; cls = 'bg-info text-dark';
      text = 'Starting…';
    } else if (a.paused) {
      badge = 'Paused'; cls = 'bg-info text-dark';
      text = a.playing === true ? 'Paused while FPP is playing.'
        : a.playing === null ? 'Paused: FPP\'s status can\'t be read, so a show might be running.'
        : 'FPP is idle; syncing starts in a moment.';
    } else if (!st.devices.length) {
      badge = 'No computers'; cls = 'bg-warning text-dark';
      text = 'Add a computer below to start syncing.';
    } else if (!on) {
      badge = 'Not connected'; cls = 'bg-warning text-dark';
      text = 'Waiting for your computer to come online.';
    } else if (String(f.state).indexOf('scan') === 0) {
      text = 'Checking files on the player…';
    } else if (player) {
      text = Number(f.needBytes) > 0 ? 'Receiving: ' + size(f.needBytes) + ' to go.'
        : Number(f.globalFiles) > 0 ? 'Up to date: ' + (a.install ? a.install.installed : 0) + ' files from your show folder.'
        : 'Connected. Waiting for your computer to share the show folder.';
    } else {
      text = f.localFiles + ' files, ' + size(f.localBytes) + ' in the backup.';
    }
    byId('stBadge').className = 'badge align-middle fs-6 ' + cls;
    byId('stBadge').textContent = badge;
    byId('stSummary').textContent = text;

    var probs = [];
    if (a.error) probs.push(a.error);
    if (f.error) probs.push(f.error);
    if (Number(f.pullErrors) > 0) probs.push(f.pullErrors + ' files could not be received. Check the free space on the player.');
    if (player && a.install) probs = probs.concat(a.install.problems || []);
    byId('stProblems').innerHTML = probs.map(function (p) {
      return '<div class="alert alert-warning py-1 px-2 mb-2 small">' + esc(p) + '</div>';
    }).join('');

    show('stStart', !st.running && st.settings.Enabled !== '1');
    show('stStop', st.running || st.settings.Enabled === '1');
    show('stScan', st.ready && !player && !a.paused);
    show('stRecopy', st.ready && player);
  }

  function devices(st) {
    show('stDevCard', st.ready);
    if (!st.ready) return;
    var player = st.settings.Mode === 'player', id = (st.agent && st.agent.myID) || '';
    byId('stAcceptHint').innerHTML = player
      ? 'The computer asks to add the folder <b>FPP show</b>. Accept it, set <b>Folder Path</b> to your xLights show folder, and under Advanced set <b>Folder Type</b> to <b>Send Only</b>.'
      : 'The computer asks to add this player\'s backup folder. Accept it and choose where to keep it.';
    byId('stMyId').textContent = id;
    if (id && qrFor !== id) {
      qrFor = id;
      $.get(API + 'qr').done(function (d) { byId('stQr').src = 'data:image/png;base64,' + d.png; show('stQr', true); })
        .fail(function () { qrFor = ''; });
    }
    byId('stPending').innerHTML = st.pending.map(function (p) {
      return '<div class="alert alert-info py-2 d-flex flex-wrap align-items-center gap-2"><span><b>' + esc(p.name || 'A computer') +
        '</b> wants to connect <span class="small st-id">(' + esc(p.id.split('-')[0]) + '…, ' + esc(p.address) + ')</span></span>' +
        '<button class="buttons btn-success" data-add="' + esc(p.id) + '" data-name="' + esc(p.name) + '">Add</button></div>';
    }).join('');
    show('stProgHead', !player);
    show('stDevTable', st.devices.length > 0);
    byId('stDevices').innerHTML = st.devices.map(function (d) {
      var seen = d.lastSeen && d.lastSeen.indexOf('1970') !== 0 ? new Date(d.lastSeen).toLocaleString() : 'never';
      var status = d.connected ? '<span class="badge bg-success">connected</span> <span class="small text-muted">' +
          (d.type.indexOf('relay') === 0 ? 'relay' : 'direct') + '</span>'
        : '<span class="badge bg-secondary">offline</span> <span class="small text-muted">last seen ' + esc(seen) + '</span>';
      var prog = '';
      if (d.accepted === false) prog = 'accept the folder on this computer';
      else if (d.completion !== null) prog = d.completion >= 100 ? 'up to date' : Math.floor(d.completion) + '%, ' + size(d.needBytes) + ' to go';
      return '<tr><td title="' + esc(d.id) + '">' + esc(d.name || d.id.split('-')[0]) + '</td><td>' + status + '</td>' + (player ? '' : '<td>' + prog + '</td>') +
        '<td class="text-end"><button class="buttons btn-danger" data-remove="' + esc(d.id) + '">Remove</button></td></tr>';
    }).join('');
  }

  function render(st) {
    last = st;
    var installing = st.installState === 'running' && !st.installed;
    show('stInstallCard', !st.installed);
    show('stInstall', !installing);
    show('stInstallBusy', installing);
    if (st.installState === 'failed')
      byId('stInstallMsg').textContent = 'Installing syncthing failed. See plugin-fpp-plugin-syncthing.log, check the player is online, and try again.';
    show('stMain', st.installed);
    if (!st.installed) return;
    if (!settingsLoaded) { loadSettings(st.settings); settingsLoaded = true; }
    overview(st);
    devices(st);
  }
  function poll() {
    clearTimeout(timer);
    $.get(API + 'status').done(render).always(function () { timer = setTimeout(poll, 5000); });
  }

  checks('stBackupItems', BACKUP, 'stB_');
  checks('stPlayerTypes', TYPES, 'stT_');
  byId('stModeBackup').addEventListener('change', modeOpts);
  byId('stModePlayer').addEventListener('change', modeOpts);
  byId('stInstall').addEventListener('click', function () { post('install'); });
  byId('stStart').addEventListener('click', function () { post('start'); });
  byId('stStop').addEventListener('click', function () { post('stop'); });
  byId('stScan').addEventListener('click', function () { post('scan').done(function () { toast('Looking for changes', true); }); });
  byId('stRecopy').addEventListener('click', function () {
    if (window.confirm('Copy every synced file into FPP\'s folders again? Files with the same name on the player are replaced.')) post('recopy');
  });
  byId('stSave').addEventListener('click', function () {
    var mode = byId('stModePlayer').checked ? 'player' : 'backup';
    if (mode === 'player' && last && last.settings.Mode !== 'player' &&
        !window.confirm('In this mode, files from your computer replace files with the same name on this player. Continue?')) return;
    post('settings', {
      Mode: mode,
      BackupItems: getChecks(BACKUP, 'stB_'),
      PlayerTypes: getChecks(TYPES, 'stT_'),
      ShowId: byId('stShowId').value.trim(),
      DeleteRemoved: byId('stDelete').checked,
      PauseWhilePlaying: byId('stPause').checked,
      InternetSync: byId('stInternet').checked
    }).done(function (r) { loadSettings(r.settings); toast('Saved', true); });
  });
  byId('stAdd').addEventListener('click', function () {
    post('adddevice', { id: byId('stNewId').value, name: byId('stNewName').value, address: byId('stNewAddr').value }).done(function () {
      byId('stNewId').value = byId('stNewName').value = byId('stNewAddr').value = '';
      toast('Added', true);
    });
  });
  byId('syncthing').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-add]');
    if (b) post('adddevice', { id: b.dataset.add, name: b.dataset.name });
    b = e.target.closest('button[data-remove]');
    if (b && window.confirm('Stop syncing with this computer? No files are deleted.')) post('removedevice', { id: b.dataset.remove });
  });
  byId('stCopy').addEventListener('click', function () {
    // The clipboard API needs https, which FPP doesn't usually have.
    var r = document.createRange();
    r.selectNodeContents(byId('stMyId'));
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(r);
    toast(document.execCommand('copy') ? 'Copied' : 'Select the ID and copy it', true);
  });

  poll();
})();
</script>
