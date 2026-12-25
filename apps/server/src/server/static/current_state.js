'use strict';

// Keep delivery, permissions and interrupted playback separate. A device can
// report external control while its own frames still come from a direct run.
function currentEffect(label) {
  return (label || '').replace(/^Sendspin · /, '').replace(/^(3D: |Stream: )/, '').replace(/ · [\d.]+ m\/s$/, '');
}

function currentOutput(row) {
  if (!row) return {title: 'Unavailable', problem: 'Missing output'};
  const source = row.source || {};
  const frames = ['ddp', 'artnet'].includes(source.kind);
  const direct = !source.kind || source.kind === 'direct';
  const input = {sendspin: 'Music Assistant', wled_audiosync: 'WLED AudioSync',
    mapper: 'Mapping', designer: 'Designer', speech: 'Speech'}[source.kind];
  const off = direct && (row.mode === 'off' || !row.mode && row.on === false);
  const title = off ? 'Off' : frames ? 'External frames' :
    currentEffect(row.effect || source.effect_id) ||
    ({solid: 'Solid color', color: 'Solid color', white: 'White', music: 'Music', mixed: 'Mixed output'}[row.mode] || 'On');
  const driver = frames ? (source.kind === 'ddp' ? 'DDP' : 'Art-Net') :
    input || (row.control?.execution === 'device_native' ? 'On device' : '');
  // The control record describes the entire run, even on individual device rows.
  const control = row.control;
  const failed = control?.failed_members;
  const deliveryError = !row.state_pending &&
    (failed?.length ? failed.includes(row.local_id) : control?.health === 'degraded');
  const problem = row.state_pending ? 'Updating' : deliveryError ? 'Delivery error' : '';
  const streaming = !problem && control?.phase === 'playing' && (!direct || row.mode === 'stream') &&
    (!source.session_id || source.session_id === (control.control_session_id || control.playback_id));
  return {row, title, driver, problem, source, session: source.session_id, streaming, deliveryError,
    owner: direct ? row.control?.owner_target_id || null : source.target_id};
}

function createCurrentState() {
  const rows = new Map(), spaces = new Map(), saved = new Map();
  let primary = [], revision, runs = [], external = [], sessions = [], recent = [];
  let connected = false, syncing = false, ready = false;

  function setTargets(targets) {
    primary = targets.primary;
    if (revision !== targets.revision) saved.clear();
    revision = targets.revision;
    spaces.clear();
    for (const space of targets.spaces) spaces.set(space.id, space);
  }

  function receive(event) {
    const snapshot = event.type === 'snapshot';
    if (!snapshot && !connected) return;
    if (snapshot) {
      connected = true;
      syncing = false;
      ready = false;
      rows.clear();
      sessions = [];
      recent = [];
      runs = event.active_runs || [];
      external = event.external_controls || [];
      setTargets(event.light_targets || {primary: [], spaces: []});
    } else if (event.light_targets) {
      setTargets(event.light_targets);
    }
    if (event.type === 'live_displays_update') {
      for (const [id, row] of rows) if (row.kind === event.scope) rows.delete(id);
    }
    if (snapshot || event.type === 'live_displays_update') {
      for (const row of event.live_displays) rows.set(row.id, row);
    } else if (event.type === 'live_display_update') {
      rows.set(event.display.id, event.display);
    } else if (event.type === 'space_playback_update') {
      sessions = event.sessions || [];
    }
    // Incremental events do not include the full run and external registries.
    // Withhold permissions until we reconcile the matching generation.
    if (!snapshot) syncing = true;
  }

  function describe(id) {
    const space = spaces.get(id);
    const target = space || rows.get(id) || saved.get(id);
    if (!target) return null;
    const ids = target.member_ids || [target.local_id];
    const members = ids.map(key => ({id: 'device:' + key, ...currentOutput(rows.get('device:' + key))}));
    const first = members[0];
    const mixed = members.some(m => m.title !== first.title || m.session !== first.session ||
      m.owner !== first.owner || m.source?.kind !== first.source?.kind ||
      m.row?.mode === 'color' && String(m.row.rgb) !== String(first.row?.rgb) ||
      m.row?.mode === 'white' && m.row.kelvin !== first.row?.kelvin);
    // A saved layout can be edited while a session keeps its original outputs.
    // Never advertise its permissions on the replacement membership.
    const pinned = !syncing && (external.find(c => c.owner_target_id === id) ||
      runs.find(r => r.owner_target_id === id));
    const scopeChanged = pinned?.device_ids && (pinned.device_ids.length !== ids.length ||
      pinned.device_ids.some(key => !ids.includes(key)));
    const actual = scopeChanged ? pinned.device_ids.map(key => rows.get('device:' + key)?.name || key) : null;
    const owner = mixed ? null : first?.owner;
    const session = mixed ? null : first?.session;
    const record = space ? external.find(c => c.owner_target_id === id &&
      c.control_session_id === session) : target.control;
    const playback = sessions.find(s => s.session_id === session && s.target_id === owner);

    // A running stream and a confirmed device state are independent, including
    // on single-output displays. Never infer playback from the configured FPS.
    const failed = members.filter(m => m.deliveryError);
    const silent = members.filter(m => m.row?.reachable === false);
    const playing = connected && !mixed && !actual && !!first && members.every(m => m.streaming) &&
      (!playback || playback.state === 'playing');
    const offline = silent.length === members.length && !members.some(m => m.streaming);
    for (const m of silent) m.problem ||= offline ? 'Offline' : 'Status unavailable';
    let problem = '', warning = [];
    if (actual) problem = 'Earlier layout';
    else if (!first || members.some(m => !m.row)) problem = 'Missing output';
    else if (failed.length) {
      problem = 'Delivery error';
      warning = failed;
    } else if (members.some(m => m.row.state_pending)) problem = 'Updating';
    else if (offline) problem = 'Offline';
    else if (!playing && silent.length) {
      problem = silent.length + (silent.length === 1 ? ' output' : ' outputs') + ' unconfirmed';
      warning = silent;
    }
    const warningNames = warning.map(m => m.row.name || m.id);
    const actions = [];
    // A healthy playback label does not grant permission to change a silent output.
    if (connected && !syncing && !mixed && !problem && !silent.length &&
        owner === id && record?.owner_target_id === id) {
      if (takeControlRequest(record, id) && (!session || record.control_session_id === session)) {
        actions.push('take_control');
      } else if (record.mode === 'direct' && record.guard && (!session || session === record.playback_id)) {
        actions.push(...record.actions.filter(a => a === 'stop' || a === 'edit'));
      }
    }
    const interrupted = syncing ? [] : runs.filter(run =>
      run.suspended_device_ids?.some(key => ids.includes(key)));
    const title = mixed ? 'Mixed output' : first?.title || 'Unavailable';
    return {id, name: target.name, space: !!space, target, members, mixed, title, owner, session,
      driver: mixed ? '' : first?.driver, actions, interrupted, playback, problem, warningNames, playing, actual};
  }

  return {
    receive, describe,
    setCatalog(catalog) {
      saved.clear();
      if (catalog.revision !== revision) return;
      // Fixed pixel layouts have no live registration. Observe the devices
      // underneath them and always address the catalog revision on writes.
      for (const d of catalog.displays || []) {
        if (d.source === 'saved' && !rows.has(d.id)) {
          saved.set(d.id, {...d, fixed: true, member_ids: d.device_ids});
        }
      }
    },
    get connected() { return connected; },
    get syncing() { return syncing; },
    get ready() { return ready && connected && !syncing; },
    get registry() { return {runs, external, sessions, recent}; },
    invalidate() { syncing = true; },
    get revision() { return revision; },
    get primary() {
      const ids = primary.filter(id => rows.has(id));
      for (const d of saved.values()) if (d.primary) ids.push(d.id);
      return ids;
    },
    get secondary() {
      const ids = [...rows.keys()].filter(id => !primary.includes(id));
      for (const d of saved.values()) if (!d.primary) ids.push(d.id);
      return ids;
    },
    get spaces() { return [...spaces.keys()]; },
    get defaultId() { return this.primary[0] || this.spaces[0] || this.secondary[0]; },
    disconnect() { connected = false; },
    reconcile(info, playback) {
      if (info?.live_displays) receive({...info, type: 'snapshot'});
      sessions = playback.sessions || [];
      recent = playback.recent || [];
      ready = true;
      syncing = false;
    },
  };
}
