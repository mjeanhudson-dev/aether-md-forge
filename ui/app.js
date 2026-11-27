(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var mdOut = $('mdOut');
  var files = [];          // {name, content_b64, size}
  var last = null;         // last forge result
  var lastForged = '';
  var pasteN = 0, dragDepth = 0, idc = 0, aseq = 0;
  var undoStack = [], redoStack = [], typingActive = false, typingTimer, analysisTimer;
  var activeIssues = { syntax: [], spell: [], variables: [] }, issueById = {}, ignored = {};
  var dockFilter = 'all', dockCollapsed = false, autoNote = null, previewDirty = true, view = 'markdown';
  var lastCodes = [], lastSecs = [];
  var THEMES = [
    { id: 'dark', name: 'Obsidian', color: '#0C0E12', fg: '#F5F5F7' },
    { id: 'paperwhite', name: 'Paperwhite', color: '#FBFBF9', fg: '#1D1D1F' },
    { id: 'sticky-yellow', name: 'Sticky Yellow', color: '#FFF9C4', fg: '#3B3200' },
    { id: 'sticky-mint', name: 'Mint Note', color: '#E8F6EC', fg: '#0F3320' },
    { id: 'sticky-sky', name: 'Sky Note', color: '#E6F2FE', fg: '#0B2A4A' },
    { id: 'sticky-lavender', name: 'Lavender', color: '#F3EAFC', fg: '#2E1450' },
    { id: 'sticky-peach', name: 'Peach Note', color: '#FFF0E6', fg: '#4A2108' },
    { id: 'sepia', name: 'Sepia Ink', color: '#F4ECD8', fg: '#3B2F1A' }
  ];
  var TYPOS = {"accomodate": "accommodate", "acheive": "achieve", "adn": "and", "adress": "address", "alot": "a lot", "anad": "and", "arguement": "argument", "assecible": "accessible", "availble": "available", "becuase": "because", "begining": "beginning", "beleive": "believe", "calender": "calendar", "clumbsy": "clumsy", "collegue": "colleague", "comming": "coming", "commited": "committed", "compatable": "compatible", "coppy": "copy", "definately": "definitely", "dependancy": "dependency", "diffrent": "different", "docuemnt": "document", "ect": "etc", "enviroment": "environment", "excersize": "exercise", "existance": "existence", "foward": "forward", "freind": "friend", "fucntion": "function", "goverment": "government", "happend": "happened", "immediatly": "immediately", "improt": "import", "independant": "independent", "induviduals": "individuals", "intigrations": "integrations", "knowlege": "knowledge", "langauge": "language", "liason": "liaison", "maintainance": "maintenance", "mispell": "misspell", "neccessary": "necessary", "noticable": "noticeable", "occassion": "occasion", "occured": "occurred", "occurence": "occurrence", "paramter": "parameter", "paramters": "parameters", "persistant": "persistent", "priviledge": "privilege", "realy": "really", "reccomend": "recommend", "recieve": "receive", "recieved": "received", "refered": "referred", "relevent": "relevant", "retunr": "return", "sentense": "sentence", "seperate": "separate", "stucture": "structure", "succesful": "successful", "sucessful": "successful", "supposidly": "supposedly", "taht": "that", "teh": "the", "thier": "their", "tihs": "this", "tommorow": "tomorrow", "truely": "truly", "untill": "until", "varible": "variable", "wheather": "whether", "wich": "which", "wierd": "weird", "wiht": "with", "writeing": "writing", "writting": "writing", "yeild": "yield"};
  var DEF = { theme: 'dark', spell_mode: 'review', font: 'system', preset: 'ai-intake', lod: 'full', copy_mode: 'clean', default_view: 'markdown',
    dont_ask_spell: false, scrub: true, auto_forge: true, auto_copy_on_forge: false, auto_fix_typing: true, show_medium_spell: true, word_wrap: true,
    show_sidebar: true, show_inspector: true, show_issues_dock: true, strip_frontmatter_copy: true, strip_diagnostics_copy: true, show_toasts: true,
    normalize_punctuation: true, editor_font_size: 13, max_files: 10 };
  var P = Object.assign({}, DEF);
  var COPY_LABEL = { clean: 'Copy Clean', full: 'Copy Full', sources: 'Copy Sources', prompt: 'Copy Prompt' };

  function api() { return window.pywebview && window.pywebview.api ? window.pywebview.api : null; }

  // ---------- helpers ----------
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function regexEsc(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function toB64(buf) {
    var bytes = new Uint8Array(buf), bin = '';
    for (var i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }
  function bytesOf(b64) { var bin = atob(b64), u = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
  function fnv(str) {
    var h1 = 0x811c9dc5, h2 = 0x01000193 ^ 0xdeadbeef;
    for (var i = 0; i < str.length; i++) { var c = str.charCodeAt(i); h1 = Math.imul(h1 ^ c, 16777619) >>> 0; h2 = Math.imul(h2 ^ c, 2246822519) >>> 0; }
    return ('00000000' + h1.toString(16)).slice(-8) + ('00000000' + h2.toString(16)).slice(-8);
  }
  function hashPrefix(str) {
    try {
      if (window.crypto && crypto.subtle && crypto.subtle.digest) {
        return crypto.subtle.digest('SHA-256', new TextEncoder().encode(str)).then(function (d) {
          return { k: 'sha256_prefix', v: Array.prototype.map.call(new Uint8Array(d), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('').slice(0, 12) };
        });
      }
    } catch (e) { /* fall through to FNV */ }
    return Promise.resolve({ k: 'fnv_prefix', v: fnv(str).slice(0, 12) });
  }
  var toastTimer;
  function toast(msg, bad) {
    if (!bad && !P.show_toasts) return;
    var t = $('toast'); t.textContent = msg; t.className = 'toast' + (bad ? ' bad' : ''); t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.hidden = true; }, bad ? 4600 : 2400);
  }
  function store(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* storage may be blocked */ } }
  function load(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function matchCase(o, r) {
    if (!o || !r) return r;
    if (o.length > 1 && o === o.toUpperCase()) return r.toUpperCase();
    if (o[0] !== o[0].toLowerCase()) return r[0].toUpperCase() + r.slice(1);
    return r;
  }
  function lexLocal() { try { return JSON.parse(load('aether_forge_lexicon') || '[]'); } catch (e) { return []; } }

  // ---------- preferences ----------
  function mergePrefs(src) {
    if (!src || typeof src !== 'object') return;
    Object.keys(DEF).forEach(function (k) { if (k in src && typeof src[k] === typeof DEF[k]) P[k] = src[k]; });
  }
  function persistAll() { store('aether_forge_prefs_v2', JSON.stringify(P)); }
  function setPref(k, v) {
    P[k] = v;
    if (k === 'spell_mode') P.dont_ask_spell = v === 'auto';
    applyPref(k); persistAll();
    var u = {}; u[k] = v; if (k === 'spell_mode') u.dont_ask_spell = P.dont_ask_spell;
    if (api() && api().save_prefs) api().save_prefs(u);
  }
  function themeById(id) { return THEMES.filter(function (t) { return t.id === id; })[0] || THEMES[0]; }
  function applyPref(k) {
    if (k === 'theme') {
      var t = themeById(P.theme);
      document.documentElement.setAttribute('data-theme', t.id);
      $('surfaceDot').style.background = t.color; $('surfaceName').textContent = t.name;
      Array.prototype.forEach.call(document.querySelectorAll('.sw'), function (b) { b.classList.toggle('on', b.getAttribute('data-id') === t.id); });
    } else if (k === 'font') {
      ['system', 'editorial', 'mono'].forEach(function (f) { document.body.classList.remove('font-' + f); });
      document.body.classList.add('font-' + P.font);
    } else if (k === 'word_wrap') { document.body.classList.toggle('nowrap', !P.word_wrap); mdOut.wrap = P.word_wrap ? 'soft' : 'off'; }
    else if (k === 'editor_font_size') mdOut.style.setProperty('--ed-fs', P.editor_font_size + 'px');
    else if (k === 'show_sidebar') $('shell').classList.toggle('no-left', !P.show_sidebar);
    else if (k === 'show_inspector') $('shell').classList.toggle('no-right', !P.show_inspector);
    else if (k === 'show_issues_dock' || k === 'show_medium_spell') renderIssues();
    else if (k === 'copy_mode') $('copyMainBtn').textContent = COPY_LABEL[P.copy_mode] || 'Copy';
    else if (k === 'preset') $('preset').value = P.preset;
    else if (k === 'lod') $('lod').value = P.lod;
    else if (k === 'spell_mode') { if (P.spell_mode === 'off') renderIssues(); scheduleAnalysis(0); }
  }
  function applyAll() { Object.keys(DEF).forEach(applyPref); syncSettingsUI(); }
  function syncSettingsUI() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-pref]'), function (el) {
      var k = el.getAttribute('data-pref');
      if (el.type === 'checkbox') el.checked = !!P[k]; else el.value = String(P[k]);
    });
  }
  function resetSettings() {
    P = Object.assign({}, DEF); persistAll();
    if (api() && api().reset_prefs) api().reset_prefs();
    applyAll(); toast('Settings reset to defaults');
  }
  $('settingsPanel').addEventListener('change', function (e) {
    var el = e.target, k = el.getAttribute && el.getAttribute('data-pref'); if (!k) return;
    var v = el.type === 'checkbox' ? el.checked : (el.hasAttribute('data-num') ? Number(el.value) : el.value);
    setPref(k, v);
    if (k === 'scrub' || k === 'normalize_punctuation' || k === 'max_files') maybeReforge();
    if (k === 'spell_mode' && v === 'auto' && mdOut.value) fixAllHigh(true);
  });
  $('preset').onchange = function () { setPref('preset', $('preset').value); maybeReforge(); };
  $('lod').onchange = function () { setPref('lod', $('lod').value); maybeReforge(); };

  // ---------- spell fixing (prose only; frontmatter, code, URLs, paths and filenames are never touched) ----------
  function maskProse(text) {
    var blank = function (m) { return m.replace(/[^\n]/g, ' '); };
    var t = text.replace(/^---\n[\s\S]*?\n---[ \t]*(?:\n|$)/, blank);
    [/^```[\s\S]*?^```[ \t]*$/gm, /`[^`\n]+`/g, /https?:\/\/\S+/g, /(?:[A-Za-z]:)?[\\\/][\w.\\\/-]+/g, /\]\([^)\s]*\)/g, /\b[\w-]+\.[A-Za-z0-9]{1,5}\b/g]
      .forEach(function (re) { t = t.replace(re, blank); });
    return t;
  }
  function spellRanges(text) {
    var masked = maskProse(text), lex = lexLocal(), out = [], re = /\b[A-Za-z]{2,}\b/g, m, line = 1, pos = 0, lines = text.split('\n');
    while ((m = re.exec(masked))) {
      var k = m[0].toLowerCase(), r = TYPOS[k];
      if (!r || lex.indexOf(k) >= 0) continue;
      for (; pos < m.index; pos++) if (masked.charCodeAt(pos) === 10) line++;
      out.push({ word: m[0], start: m.index, end: m.index + m[0].length, line: line, best: r, suggestions: [r], confidence: 'high', context: (lines[line - 1] || '').trim().slice(0, 100) });
    }
    return out;
  }
  function applyRanges(text, ranges) {
    var applied = {}, out = text;
    ranges.slice().sort(function (a, b) { return b.start - a.start; }).forEach(function (r) {
      var rep = matchCase(r.word, r.best);
      out = out.slice(0, r.start) + rep + out.slice(r.end);
      var k = r.word.toLowerCase();
      if (!applied[k]) applied[k] = { original: r.word, replacement: rep, count: 0 };
      applied[k].count++;
    });
    return { text: out, applied: Object.keys(applied).map(function (k) { return applied[k]; }) };
  }
  function mapOffset(off, ranges) {
    var d = 0;
    ranges.forEach(function (r) { if (r.end <= off) d += matchCase(r.word, r.best).length - (r.end - r.start); });
    return off + d;
  }
  function fixProse(text) { return applyRanges(text, spellRanges(text)); }

  // ---------- portable engine (structure, variables, airlock, JSON syntax) ----------
  var SECRETS = [
    /\bsk-[A-Za-z0-9_-]{16,}/g, /\bgh[opusr]_[0-9A-Za-z_]{16,}|github_pat_[0-9A-Za-z_]{16,}/g,
    /\bAIza[0-9A-Za-z_-]{20,}/g, /\bGOCSPX-[0-9A-Za-z_-]{12,}/g, /\bya29\.[0-9A-Za-z._-]{16,}/g,
    /\bxox[baprs]-[0-9A-Za-z-]{12,}/g, /\bAKIA[0-9A-Z]{16}\b/g, /\bbearer[ \t]+[A-Za-z0-9._~+\/=-]{16,}/gi,
    /-----BEGIN [A-Z ]*PRIVATE KEY-----/g,
    /\b(?:client_secret|api_key|access_token|refresh_token|password)\b["']?\s*[:=]\s*["']?[A-Za-z0-9._\/+=-]{12,}["']?/gi,
    /\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}/g,
    /\b[a-zA-Z][a-zA-Z0-9+.-]*:\/\/[^\/\s:@]+:[^\/\s@]+@[^\s]+/g, /\bsecret_[A-Za-z0-9_-]{16,}/g
  ];
  var WIN_HOME = /[A-Za-z]:[\/\\]Users[\/\\][A-Za-z0-9._-]+/gi;
  var POSIX_HOME = /(^|[^\w\/])\/(?:Users|home)\/[A-Za-z0-9._-]+/g;
  function redact(t) {
    var n = 0;
    SECRETS.forEach(function (re) { t = t.replace(re, function () { n++; return '<REDACTED_SECRET>'; }); });
    t = t.replace(WIN_HOME, function () { n++; return '~'; });
    t = t.replace(POSIX_HOME, function (m, p) { n++; return p + '~'; });
    return [t, n];
  }
  var VARS = [['mustache', /\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}/g], ['angle', /<([A-Z][A-Z0-9_]{2,})>/g],
    ['replace_with', /\b(REPLACE_WITH_[A-Z0-9_]+)\b/g], ['env', /\$\{([A-Za-z_][A-Za-z0-9_]*)\}/g], ['todo', /\b(TODO|FIXME)\b:?/g]];
  function extractVars(recs) {
    var map = {}, out = [];
    recs.forEach(function (r) {
      if (r.binary) return;
      VARS.forEach(function (v) {
        var m, re = new RegExp(v[1].source, v[1].flags);
        while ((m = re.exec(r.text))) {
          var k = v[0] + ':' + m[1];
          if (!map[k]) { map[k] = { name: m[1], pattern_kind: v[0], sources: [], count: 0, status: 'unbound' }; out.push(map[k]); }
          map[k].count++;
          if (map[k].sources.indexOf(r.name) < 0) map[k].sources.push(r.name);
        }
      });
    });
    return out;
  }
  function inferLang(c) {
    var s = c.trim();
    if (/^[\[{]/.test(s)) { try { JSON.parse(s); return 'json'; } catch (e) { /* fall through */ } }
    if (/^\s*(def |class |import |from \w+ import )/m.test(s)) return 'python';
    if (/^\s*(\$env:|Get-|Set-|New-)/m.test(s)) return 'powershell';
    if (/^\s*(SELECT|INSERT|CREATE TABLE|WITH)\b/im.test(s)) return 'sql';
    if (/\b(const|let|function|=>)\b/.test(s)) return 'javascript';
    return 'text';
  }
  function repairMd(t, norm) {
    t = t.replace(/\r\n/g, '\n');
    if (norm !== false) t = t.replace(/[\u201c\u201d]/g, '"').replace(/[\u2018\u2019]/g, "'").replace(/\u2014/g, ', ').replace(/\u2013/g, '-');
    var lines = t.split('\n'), out = [], inF = false;
    lines.forEach(function (ln) {
      if (/^\s*```/.test(ln)) { inF = !inF; out.push(inF ? ln.replace(/\s+$/, '') : '```'); return; }
      out.push(inF ? ln : ln.replace(/\s+$/, ''));
    });
    if (inF) out.push('```');
    for (var i = 0; i < out.length; i++) {
      if (out[i].trim() === '```') {
        var j = i + 1; while (j < out.length && out[j].trim() !== '```') j++;
        if (j < out.length) { out[i] = '```' + inferLang(out.slice(i + 1, j).join('\n')); i = j; }
      }
    }
    return out.join('\n').replace(/^[*+] /gm, '- ').replace(/\n{3,}/g, '\n\n').trim() + '\n';
  }
  function demote(t) {
    var inF = false;
    return t.split('\n').map(function (ln) {
      if (/^\s*```/.test(ln)) inF = !inF;
      var m = !inF && /^(#{1,6})\s+(.*)$/.exec(ln);
      return m ? '#'.repeat(Math.min(6, m[1].length + 2)) + ' ' + m[2].trim() : ln;
    }).join('\n');
  }
  var LANG = { py: 'python', js: 'javascript', mjs: 'javascript', ts: 'typescript', tsx: 'tsx', jsx: 'jsx', json: 'json', csv: 'csv', html: 'html', sql: 'sql', ps1: 'powershell', sh: 'bash', css: 'css', yml: 'yaml', yaml: 'yaml', toml: 'toml', xml: 'xml', go: 'go', rs: 'rust', java: 'java', c: 'c', cpp: 'cpp', cs: 'csharp', rb: 'ruby', php: 'php', swift: 'swift', kt: 'kotlin' };
  function decodeItem(f) {
    var u = bytesOf(f.content_b64), head = u.subarray(0, 8192);
    for (var i = 0; i < head.length; i++) if (head[i] === 0) return null;
    try { return new TextDecoder('utf-8', { fatal: true }).decode(u); } catch (e) { return null; }
  }
  function forgeJS(items, o) {
    var recs = items.map(function (f) {
      var ext = f.name.indexOf('.') > 0 ? f.name.split('.').pop().toLowerCase() : '';
      var text = decodeItem(f);
      return text === null
        ? { name: f.name, ext: ext, text: '| Field | Value |\n| --- | --- |\n| File | `' + f.name + '` |\n| Bytes | ' + f.size + ' |\n\n_Binary file: metadata only. Use the desktop app for Word, PowerPoint, Excel, zip and PDF extraction._', bytes: f.size, binary: true }
        : { name: f.name, ext: ext, text: text.replace(/\r\n/g, '\n'), bytes: f.size };
    });
    var rawTok = Math.max(1, Math.ceil(recs.reduce(function (n, r) { return n + r.text.length; }, 0) / 4));
    var diags = [], red = 0, secs = [], applied = [];
    recs.forEach(function (r) {
      var prose = !r.binary && (r.ext === 'md' || r.ext === 'txt');
      if (prose && o.spell === 'auto') {
        var fx = fixProse(r.text); r.text = fx.text;
        fx.applied.forEach(function (a) { applied.push({ original: a.original, replacement: a.replacement, count: a.count, file: r.name }); });
      }
      var body = r.text;
      if (o.scrub) { var x = redact(body); body = x[0]; red += x[1]; }
      if (r.ext === 'json') { try { JSON.parse(r.text); } catch (e) { diags.push({ file: r.name, line: 1, severity: 'error', kind: 'json-syntax', message: e.message }); } }
      if (prose && (r.text.match(/```/g) || []).length % 2) diags.push({ file: r.name, line: 1, severity: 'error', kind: 'unclosed-fence', message: 'odd number of ``` fences' });
      var content = r.binary ? body : prose ? demote(repairMd(body, o.normalize)) : '```' + (LANG[r.ext] || inferLang(body)) + '\n' + body.replace(/\s+$/, '') + '\n```';
      secs.push('### ' + r.name + '\n\n`' + (r.ext || 'file') + '` · ' + r.bytes + ' bytes\n\n' + content.trim());
    });
    var vars = extractVars(recs);
    var vt = vars.length ? '| Variable | Kind | Sources | Count | Status |\n| --- | --- | --- | ---: | --- |\n' + vars.map(function (v) { return '| `' + v.name + '` | ' + v.pattern_kind + ' | ' + v.sources.join(', ') + ' | ' + v.count + ' | ' + v.status + ' |'; }).join('\n') : '_None found._';
    var body = '# Aether Intake: ' + recs.slice(0, 3).map(function (r) { return r.name; }).join(', ') + '\n\n## Contents\n\n' +
      recs.map(function (r) { return '- ' + r.name; }).join('\n') + '\n\n## AI Intake Variables\n\n' + vt +
      '\n\n## Diagnostics Summary\n\n- Syntax diagnostics: **' + diags.length + '**\n- Airlock redactions: **' + red + '**\n\n## Sources\n\n' + secs.join('\n\n') + '\n';
    return hashPrefix(body).then(function (h) {
      var md = '---\nschema: aether.intake.v1\npreset: ' + o.preset + '\nlod: ' + o.lod + '\nauthor: Eloquent\nsource_count: ' + recs.length +
        '\ntoken_estimate: ' + Math.ceil(body.length / 4) + '\nairlock_redactions: ' + red + '\n' + h.k + ': ' + h.v +
        '\ngenerated_at: ' + new Date().toISOString().replace(/\.\d+Z$/, 'Z') + '\n---\n\n' + body;
      return { markdown: md, token_estimate: Math.ceil(md.length / 4), raw_token_estimate: rawTok, diagnostics: diags, spell: [], spell_applied: applied, variables: vars, redactions: red, files: recs.map(function (r) { return { name: r.name, bytes: r.bytes }; }) };
    });
  }
  function jsAnalyze(text, mode) {
    var lines = text.split('\n'), starts = [0], i;
    for (i = 0; i < lines.length - 1; i++) starts.push(starts[i] + lines[i].length + 1);
    function mk(line, kind, sev, msg, fixable) {
      var ix = Math.min(Math.max(line, 1), lines.length) - 1;
      return { line: ix + 1, start: starts[ix], end: starts[ix] + lines[ix].length, severity: sev, kind: kind, message: msg, fixable: !!fixable };
    }
    var syntax = [], fences = [];
    lines.forEach(function (ln, n) { if (/^\s*```/.test(ln)) fences.push(n); });
    if (fences.length % 2) syntax.push(mk(fences[fences.length - 1] + 1, 'unclosed-fence', 'error', 'odd number of ``` fences', true));
    var re = /^```json[ \t]*\n([\s\S]*?)^```[ \t]*$/gm, m;
    while ((m = re.exec(text))) {
      try { JSON.parse(m[1]); } catch (e) {
        var codeStart = m.index + m[0].indexOf('\n') + 1;
        syntax.push(mk(text.slice(0, codeStart).split('\n').length, 'json-syntax', 'error', e.message, false));
      }
    }
    return { syntax: syntax, spell: mode === 'off' ? [] : spellRanges(text), variables: extractVars([{ name: 'editor', text: text }]).filter(function (v) { return v.name !== 'REDACTED_SECRET'; }), token_estimate: Math.ceil(text.length / 4) };
  }

  // ---------- preview ----------
  function mdToHtml(md, plain) {
    var out = [], inC = false, buf = [], rows = [], items = [], off = 0, secs = [], codes = [];
    function flush() {
      if (rows.length) {
        var sep = rows.length > 1 && rows[1].every(function (c) { return /^:?-{3,}:?$/.test(c); });
        var head = sep ? rows[0] : null, body = sep ? rows.slice(2) : rows;
        out.push('<table>' + (head ? '<thead><tr>' + head.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead>' : '') +
          '<tbody>' + body.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + esc(c) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>');
        rows = [];
      }
      if (items.length) { out.push('<ul>' + items.map(function (i) { return '<li>' + esc(i) + '</li>'; }).join('') + '</ul>'); items = []; }
    }
    md.split('\n').forEach(function (ln) {
      var lineStart = off; off += ln.length + 1;
      if (/^```/.test(ln)) {
        flush();
        if (inC) {
          var code = buf.join('\n'); buf = []; inC = false; codes.push(code);
          out.push('<div class="pre-wrap">' + (plain ? '' : '<button class="mini-copy" data-code="' + (codes.length - 1) + '">Copy</button>') + '<pre><code>' + esc(code) + '</code></pre></div>');
        } else inC = true;
        return;
      }
      if (inC) { buf.push(ln); return; }
      var m = /^(#{1,6})\s+(.*)$/.exec(ln);
      if (m) {
        flush();
        var n = m[1].length;
        if (n <= 3 && secs.length && secs[secs.length - 1].end === null) secs[secs.length - 1].end = lineStart;
        if (n === 3) { secs.push({ start: lineStart, end: null }); }
        out.push('<h' + n + '>' + esc(m[2]) + (n === 3 && !plain ? '<button class="mini-copy" data-sec="' + (secs.length - 1) + '">Copy</button>' : '') + '</h' + n + '>');
      } else if (/^\|/.test(ln)) { if (items.length) flush(); rows.push(ln.trim().replace(/^\||\|$/g, '').split('|').map(function (c) { return c.trim(); })); }
      else if (/^- /.test(ln)) { if (rows.length) flush(); items.push(ln.slice(2)); }
      else if (ln.trim()) { flush(); out.push('<p>' + esc(ln) + '</p>'); }
      else flush();
    });
    flush();
    secs.forEach(function (s) { if (s.end === null) s.end = md.length; });
    if (!plain) { lastCodes = codes; lastSecs = secs; }
    return out.join('\n');
  }
  function renderPreview() { $('mdPreview').innerHTML = mdToHtml(mdOut.value); previewDirty = false; }
  $('mdPreview').addEventListener('click', function (e) {
    var b = e.target instanceof Element ? e.target.closest('.mini-copy') : null; if (!b) return;
    var text = b.hasAttribute('data-code') ? lastCodes[+b.getAttribute('data-code')] : (function () { var s = lastSecs[+b.getAttribute('data-sec')]; return s ? mdOut.value.slice(s.start, s.end).trim() + '\n' : ''; })();
    writeClip(text || '').then(function (r) { r.ok ? toast('Copied') : toast('Copy failed', true); });
  });

  // ---------- paper colours ----------
  function nextTheme() {
    for (var i = 0; i < THEMES.length; i++) if (THEMES[i].id === P.theme) break;
    setPref('theme', THEMES[(i + 1) % THEMES.length].id);
  }
  $('surfaceMenu').innerHTML = THEMES.map(function (t) {
    return '<button class="sw" data-id="' + t.id + '"><i style="background:' + t.color + '"></i>' + esc(t.name) + '</button>';
  }).join('');
  $('surfaceBtn').onclick = function () { var h = $('surfaceMenu').hidden; closeMenus(); $('surfaceMenu').hidden = !h; };
  $('surfaceMenu').onclick = function (e) { var b = e.target instanceof Element ? e.target.closest('.sw') : null; if (b) { setPref('theme', b.getAttribute('data-id')); $('surfaceMenu').hidden = true; } };

  // ---------- editor: undo / redo ----------
  function pushUndo() {
    if (undoStack[undoStack.length - 1] !== mdOut.value) undoStack.push(mdOut.value);
    if (undoStack.length > 100) undoStack.shift();
    redoStack = [];
  }
  function actUndo() { if (!undoStack.length) { toast('Nothing to undo'); return; } redoStack.push(mdOut.value); mdOut.value = undoStack.pop(); onEdit(); }
  function actRedo() { if (!redoStack.length) { toast('Nothing to redo'); return; } undoStack.push(mdOut.value); mdOut.value = redoStack.pop(); onEdit(); }
  function onEdit() {
    var v = mdOut.value, has = !!v;
    $('tokCount').textContent = Math.ceil(v.length / 4).toLocaleString();
    ['saveBtn', 'copyMainBtn', 'copyModeBtn', 'htmlBtn'].forEach(function (id) { $(id).disabled = !has; });
    $('plateBtn').disabled = !has || !api();
    previewDirty = true;
    if (view === 'preview' || view === 'split') renderPreview();
    scheduleAnalysis(400);
  }
  mdOut.addEventListener('beforeinput', function () {
    if (!typingActive) { pushUndo(); typingActive = true; }
    clearTimeout(typingTimer); typingTimer = setTimeout(function () { typingActive = false; }, 900);
  });
  mdOut.addEventListener('input', function (e) {
    autoNote = null; onEdit();
    if (P.spell_mode === 'auto' && P.auto_fix_typing && e.data && /[\s.,;:!?)]/.test(e.data)) {
      var v = mdOut.value, caret = mdOut.selectionStart, rs = spellRanges(v).filter(function (r) { return r.end <= caret; });
      if (rs.length) {
        var res = applyRanges(v, rs), pos = mapOffset(caret, rs);
        undoStack.push(v); mdOut.value = res.text; mdOut.setSelectionRange(pos, pos);
        autoNote = { text: 'Auto-fixed ' + rs.length + ' typo' + (rs.length === 1 ? '' : 's') + ': ' + res.applied.slice(0, 3).map(function (a) { return a.original + ' → ' + a.replacement; }).join(', ') };
        onEdit();
      }
    }
  });

  // ---------- live analysis, dock, diagnostics ----------
  function scheduleAnalysis(ms) { clearTimeout(analysisTimer); analysisTimer = setTimeout(runAnalysis, ms === undefined ? 400 : ms); }
  function runAnalysis() {
    var text = mdOut.value, mode = P.spell_mode === 'off' ? 'off' : 'review', seq = ++aseq;
    if (!text) { activeIssues = { syntax: [], spell: [], variables: [] }; issueById = {}; renderIssues(); return; }
    var p = api() && api().analyze_markdown ? Promise.resolve(api().analyze_markdown(text, mode)).then(function (r) { return r && !r.error ? r : jsAnalyze(text, mode); }, function () { return jsAnalyze(text, mode); }) : Promise.resolve(jsAnalyze(text, mode));
    p.then(function (res) {
      if (seq !== aseq) return;
      issueById = {};
      ['syntax', 'spell', 'variables'].forEach(function (k) { (res[k] || []).forEach(function (it) { it._id = 'i' + (++idc); issueById[it._id] = it; }); });
      activeIssues = { syntax: res.syntax || [], spell: res.spell || [], variables: res.variables || [] };
      renderIssues();
    });
  }
  function visibleSpell() {
    return activeIssues.spell.filter(function (s) { return !ignored[s.word.toLowerCase()] && (P.show_medium_spell || s.confidence === 'high'); });
  }
  function issueAt(pos) { var l = visibleSpell(); for (var i = 0; i < l.length; i++) if (l[i].start <= pos && pos <= l[i].end) return l[i]; return null; }
  function spellButtons(it, cls) {
    var sugg = [], seen = {};
    [it.best].concat(it.suggestions || []).forEach(function (s) { if (s && !seen[s]) { seen[s] = 1; sugg.push(s); } });
    return sugg.slice(0, 3).map(function (s) { return '<button class="' + cls + ' fix" data-d="apply" data-id="' + it._id + '" data-sug="' + esc(s) + '">' + esc(matchCase(it.word, s)) + '</button>'; }).join('') +
      '<button class="' + cls + '" data-d="jump" data-id="' + it._id + '">Jump</button>' +
      '<button class="' + cls + '" data-d="ignore" data-id="' + it._id + '">Ignore</button>' +
      '<button class="' + cls + '" data-d="lex" data-id="' + it._id + '">Add to dictionary</button>';
  }
  function dockItems(kind, cls) {
    var h = '';
    if (kind === 'all' || kind === 'syntax') activeIssues.syntax.forEach(function (it) {
      h += '<div class="di"><span class="tag ' + it.severity + '">' + esc(it.kind) + '</span><span class="loc">line ' + it.line + '</span><span>' + esc(it.message) + '</span>' +
        '<button class="' + cls + '" data-d="jump" data-id="' + it._id + '">Jump</button>' + (it.fixable ? '<button class="' + cls + ' fix" data-d="fix" data-id="' + it._id + '">Fix</button>' : '') + '</div>';
    });
    if (kind === 'all' || kind === 'spell') visibleSpell().slice(0, 100).forEach(function (it) {
      h += '<div class="di"><span class="w">' + esc(it.word) + '</span><span class="loc">line ' + it.line + (it.confidence === 'high' ? '' : ' · maybe') + '</span>' + spellButtons(it, cls) + '</div>';
    });
    if (kind === 'all' || kind === 'variables') activeIssues.variables.forEach(function (it) {
      h += '<div class="di"><span class="w">' + esc(it.name) + '</span><span class="loc">' + esc(it.pattern_kind) + ' · ' + it.count + '×</span>' +
        (it.pattern_kind === 'todo' ? '' : '<input placeholder="value…" aria-label="Value for ' + esc(it.name) + '"><button class="' + cls + ' fix" data-d="var" data-id="' + it._id + '">Apply</button>') + '</div>';
    });
    return h;
  }
  function renderDock() {
    var d = $('makerDock');
    if (!P.show_issues_dock || !mdOut.value) { d.hidden = true; return; }
    d.hidden = false;
    var sp = visibleSpell(), sy = activeIssues.syntax, va = activeIssues.variables, total = sp.length + sy.length, all = total + va.length;
    var fixable = sp.filter(function (s) { return s.confidence === 'high' && s.best; }).length;
    var status = autoNote ? '✓ ' + esc(autoNote.text) + ' <button class="mini" data-d="undo-auto">Undo</button>' : total ? '<b>' + total + '</b> issue' + (total === 1 ? '' : 's') + ' in this Markdown' : '✓ No spelling or syntax issues';
    var chips = all ? [['all', 'All', all], ['spell', 'Spelling', sp.length], ['syntax', 'Syntax', sy.length], ['variables', 'Variables', va.length]].map(function (c) {
      return '<button class="chip' + (dockFilter === c[0] ? ' on' : '') + '" data-d="filter" data-f="' + c[0] + '">' + c[1] + ' ' + c[2] + '</button>'; }).join('') : '';
    d.innerHTML = '<div class="dock-head"><span>' + status + '</span>' + chips + '<span class="spacer"></span>' +
      (fixable ? '<button class="mini fix" data-d="fixall">Fix ' + fixable + ' typo' + (fixable === 1 ? '' : 's') + '</button>' : '') +
      '<label><input type="checkbox" data-d="always"' + (P.spell_mode === 'auto' ? ' checked' : '') + '> Auto-fix &amp; don\'t ask again</label>' +
      (all ? '<button class="mini" data-d="collapse">' + (dockCollapsed ? 'Show' : 'Hide') + '</button>' : '') + '</div>' +
      (all && !dockCollapsed ? '<div class="dock-list">' + dockItems(dockFilter, 'mini') + '</div>' : '');
  }
  function renderDiag() {
    var h = '<div class="diag-h">In the editor now</div>', body = dockItems('all', 'pill'), src = last && last.diagnostics ? last.diagnostics : [];
    h += body ? '<div class="card">' + body + '</div>' : '<div class="muted">No spelling, syntax or variable findings.</div>';
    if (src.length) h += '<div class="diag-h">Found in the source files at forge time</div>' + src.map(function (d) {
      return '<div class="card"><div class="hd">' + esc(d.kind) + ' <span class="tag ' + d.severity + '">' + d.severity + '</span></div><div class="sub">' + esc(d.file) + ':' + d.line + ' · ' + esc(d.message) + '</div></div>'; }).join('');
    $('diagList').innerHTML = h;
  }
  function renderBadges() {
    var errs = activeIssues.syntax.filter(function (d) { return d.severity === 'error'; }).length, sp = visibleSpell().length, red = last ? last.redactions : 0;
    var fixedN = last && last.spell_applied ? last.spell_applied.reduce(function (s, a) { return s + a.count; }, 0) : 0;
    $('badges').innerHTML =
      '<span class="badge ' + (errs ? 'bad' : 'ok') + '">Syntax ' + (errs ? errs + ' errors' : 'clean') + '</span>' +
      '<span class="badge ' + (red ? 'warn' : 'ok') + '">Airlock ' + red + ' redacted</span>' +
      '<span class="badge ' + (sp ? 'warn' : 'ok') + '">Spelling ' + (sp || (fixedN ? fixedN + ' fixed' : 0)) + '</span>';
  }
  function renderIssues() { renderDock(); renderDiag(); renderBadges(); }

  function selectRange(s, e) {
    switchViewIfHidden();
    mdOut.focus(); mdOut.setSelectionRange(s, e);
    var cs = getComputedStyle(mdOut), m = document.createElement('div');
    ['fontFamily', 'fontSize', 'lineHeight', 'paddingTop', 'paddingRight', 'paddingBottom', 'paddingLeft', 'letterSpacing', 'tabSize', 'wordBreak', 'overflowWrap'].forEach(function (k) { m.style[k] = cs[k]; });
    m.style.cssText += ';position:absolute;visibility:hidden;left:-9999px;top:0;box-sizing:border-box;width:' + mdOut.clientWidth + 'px;white-space:' + (P.word_wrap ? 'pre-wrap' : 'pre');
    m.textContent = mdOut.value.slice(0, s);
    var mark = document.createElement('span'); mark.textContent = '\u200b'; m.appendChild(mark); document.body.appendChild(m);
    var y = mark.offsetTop; m.remove();
    mdOut.scrollTop = Math.max(0, y - mdOut.clientHeight / 3);
  }
  function switchViewIfHidden() { if (view === 'preview' || view === 'diagnostics') switchView('markdown'); }
  function replaceRange(s, e, rep) { pushUndo(); mdOut.setRangeText(rep, s, e, 'preserve'); onEdit(); }
  function applySpell(it, sug) {
    if (mdOut.value.slice(it.start, it.end) !== it.word) { toast('The text changed. Rescanning…'); runAnalysis(); return; }
    replaceRange(it.start, it.end, matchCase(it.word, sug)); autoNote = null; mdOut.focus();
  }
  function fixAllHigh(quiet) {
    var v = mdOut.value, list = visibleSpell().filter(function (s) { return s.confidence === 'high' && s.best && v.slice(s.start, s.end) === s.word; });
    if (!list.length) { if (!quiet) toast('No typos to fix'); return; }
    var res = applyRanges(v, list.map(function (s) { return { word: s.word, start: s.start, end: s.end, best: s.best }; }));
    pushUndo(); mdOut.value = res.text;
    autoNote = { text: 'Fixed ' + list.length + ' typo' + (list.length === 1 ? '' : 's') + ': ' + res.applied.slice(0, 3).map(function (a) { return a.original + ' → ' + a.replacement; }).join(', ') };
    onEdit(); scheduleAnalysis(0);
  }
  function addLex(word) {
    var lw = word.toLowerCase();
    var p = api() ? Promise.resolve(api().add_lexicon_word(word)) : Promise.resolve((function () { var l = lexLocal(); if (l.indexOf(lw) < 0) l.push(lw); store('aether_forge_lexicon', JSON.stringify(l)); return true; })());
    p.then(function (ok) { if (!ok) { toast('That word cannot be added', true); return; } ignored[lw] = 1; toast('Added “' + word + '” to your dictionary'); scheduleAnalysis(0); renderIssues(); });
  }
  function clearLex() {
    store('aether_forge_lexicon', '[]');
    Promise.resolve(api() && api().clear_lexicon ? api().clear_lexicon() : true).then(function () { toast('Custom dictionary cleared'); scheduleAnalysis(0); });
  }
  function issueClick(e) {
    var b = e.target instanceof Element ? e.target.closest('[data-d]') : null; if (!b) return;
    var a = b.getAttribute('data-d'), it = issueById[b.getAttribute('data-id')];
    if (a === 'always') { setPref('spell_mode', b.checked ? 'auto' : 'review'); syncSettingsUI(); if (b.checked) fixAllHigh(true); return; }
    if (a === 'filter') { dockFilter = b.getAttribute('data-f'); renderDock(); }
    else if (a === 'collapse') { dockCollapsed = !dockCollapsed; renderDock(); }
    else if (a === 'fixall') fixAllHigh(false);
    else if (a === 'undo-auto') { autoNote = null; actUndo(); }
    else if (!it) return;
    else if (a === 'apply') applySpell(it, b.getAttribute('data-sug'));
    else if (a === 'jump') selectRange(it.start, it.end);
    else if (a === 'ignore') { ignored[it.word.toLowerCase()] = 1; renderIssues(); }
    else if (a === 'lex') addLex(it.word);
    else if (a === 'fix') { pushUndo(); mdOut.value += (/\n$/.test(mdOut.value) ? '' : '\n') + '```\n'; onEdit(); scheduleAnalysis(0); }
    else if (a === 'var') {
      var inp = b.parentNode.querySelector('input'), val = inp ? inp.value : ''; if (!val) { toast('Type a value first'); return; }
      var n = regexEsc(it.name), re = { mustache: '\\{\\{\\s*' + n + '\\s*\\}\\}', angle: '<' + n + '>', replace_with: '\\b' + n + '\\b', env: '\\$\\{' + n + '\\}' }[it.pattern_kind];
      if (!re) return;
      pushUndo(); mdOut.value = mdOut.value.replace(new RegExp(re, 'g'), function () { return val; }); onEdit(); scheduleAnalysis(0); toast('Applied ' + it.name);
    }
  }
  $('makerDock').addEventListener('click', issueClick);
  $('diagList').addEventListener('click', issueClick);

  // ---------- files + forge ----------
  function renderFiles() {
    $('fileList').innerHTML = files.map(function (f, i) {
      return '<li><span class="nm">' + esc(f.name) + '</span><span class="ty">' + esc(f.name.indexOf('.') > 0 ? f.name.split('.').pop() : 'file') + '</span><button data-i="' + i + '" aria-label="Remove">×</button></li>';
    }).join('');
    $('forgeBtn').disabled = !files.length; $('clearBtn').disabled = !files.length;
  }
  function addItems(items) {
    items.forEach(function (it) { if (!files.some(function (f) { return f.name === it.name && f.size === it.size; })) files.push(it); });
    if (files.length > P.max_files) { toast('Max ' + P.max_files + ' files per batch. Kept the first ' + P.max_files + '.', true); files = files.slice(0, P.max_files); }
    renderFiles();
    if (!files.length) return;
    if (P.auto_forge) forge('explicit'); else toast('Files added. Press Forge Markdown when ready.');
  }
  function addFiles(list) {
    var arr = Array.prototype.slice.call(list);
    if (!arr.length) return Promise.resolve();
    return Promise.all(arr.map(function (f) { return f.arrayBuffer().then(function (b) { return { name: f.name, content_b64: toB64(b), size: f.size }; }); })).then(addItems);
  }
  function addPasted(text) {
    var lang = inferLang(text), ext = { json: 'json', python: 'py', powershell: 'ps1', sql: 'sql', javascript: 'js' }[lang] || 'md';
    pasteN++;
    var buf = new TextEncoder().encode(text).buffer;
    addItems([{ name: 'pasted-note-' + pasteN + '.' + ext, content_b64: toB64(buf), size: buf.byteLength }]);
  }
  function clearFiles() { files = []; renderFiles(); }
  function show(res, origin) {
    var edited = mdOut.value && mdOut.value !== lastForged;
    last = res; lastForged = res.markdown;
    if (mdOut.value && mdOut.value !== res.markdown) pushUndo();
    mdOut.value = res.markdown; mdOut.scrollTop = 0;
    var fixedN = (res.spell_applied || []).reduce(function (s, a) { return s + a.count; }, 0);
    autoNote = fixedN ? { text: 'Auto-fixed ' + fixedN + ' typo' + (fixedN === 1 ? '' : 's') + ': ' + res.spell_applied.slice(0, 3).map(function (a) { return a.original + ' → ' + a.replacement; }).join(', ') } : null;
    onEdit();
    var raw = res.raw_token_estimate || 0;
    $('saveBadge').textContent = raw && res.token_estimate < raw ? 'Saved ' + Math.round((1 - res.token_estimate / raw) * 100) + '% vs raw input (' + raw.toLocaleString() + ' tokens)' : '';
    $('varTable').innerHTML = res.variables.length ? '<table>' + res.variables.map(function (v) {
      return '<tr><td><code>' + esc(v.name) + '</code></td><td>' + esc(v.pattern_kind) + '</td><td>' + v.count + '</td></tr>'; }).join('') + '</table>' : '<span class="muted">No variables found.</span>';
    scheduleAnalysis(0);
    if (origin === 'settings' && edited) toast('Re-forged. Press Ctrl+Z to restore your edits.');
    if (origin === 'explicit' && P.auto_copy_on_forge) copyMd();
  }
  function opts() { return { preset: P.preset, lod: P.lod, scrub: P.scrub, spell: P.spell_mode, normalize: P.normalize_punctuation, maxFiles: P.max_files }; }
  function forge(origin) {
    if (!files.length) { toast('Add some files first'); return Promise.resolve(); }
    var o = opts();
    var p = api() ? api().process_batch(files.map(function (f) { return { name: f.name, content_b64: f.content_b64 }; }), o.preset, o.lod, o.scrub, o.spell, o.maxFiles, o.normalize) : forgeJS(files, o);
    return Promise.resolve(p).then(function (res) {
      if (res && res.error) { toast(res.error, true); return; }
      show(res, origin === 'settings' ? 'settings' : 'explicit');
    });
  }
  function maybeReforge() { if (files.length && last) forge('settings'); }

  // ---------- clipboard + copy ----------
  function legacyCopy(text) {
    var prev = document.activeElement, ta = document.createElement('textarea'), ok = false;
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove(); if (prev && prev.focus) prev.focus();
    return { ok: ok, reason: ok ? '' : 'blocked' };
  }
  function writeClip(text) {
    if (api()) return Promise.resolve(api().copy_text(text)).then(function (ok) { return { ok: !!ok, reason: ok ? '' : 'clipboard-busy' }; }, function () { return { ok: false, reason: 'bridge-error' }; });
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text).then(function () { return { ok: true, reason: '' }; }, function () { return legacyCopy(text); });
    return Promise.resolve(legacyCopy(text));
  }
  function readClip() {
    if (api() && api().read_clipboard_info) return Promise.resolve(api().read_clipboard_info()).catch(function () { return { ok: false, text: '', reason: 'bridge-error' }; });
    if (navigator.clipboard && navigator.clipboard.readText) return navigator.clipboard.readText().then(function (t) { return { ok: true, text: t, reason: t ? '' : 'empty' }; }, function () { return { ok: false, text: '', reason: 'use-ctrl-v' }; });
    return Promise.resolve({ ok: false, text: '', reason: 'use-ctrl-v' });
  }
  function clipProblem(r) {
    if (r.reason === 'use-ctrl-v') { mdOut.focus(); toast('Press Ctrl+V to paste. This browser blocks scripted paste.', true); }
    else if (r.reason === 'non-text') toast('The clipboard has no text (image or files).', true);
    else if (r.reason === 'locked') toast('Another app is holding the clipboard. Try again.', true);
    else toast('The clipboard is empty.');
  }
  function formatForCopy(md, mode) {
    if (mode === 'full') return md;
    if (mode === 'sources') { var i = md.indexOf('\n## Sources'); return i >= 0 ? md.slice(i + 1).trim() + '\n' : md; }
    var forcePrompt = mode === 'prompt', body = md;
    if (forcePrompt || P.strip_frontmatter_copy) body = body.replace(/^---\n[\s\S]*?\n---\n+/, '');
    if (forcePrompt || P.strip_diagnostics_copy) body = body.replace(/^## Diagnostics Summary\n[\s\S]*?(?=^## |$(?![\s\S]))/m, '');
    body = body.replace(/\n{3,}/g, '\n\n').trim() + '\n';
    return forcePrompt ? '<aether_intake>\n' + body + '</aether_intake>\n' : body;
  }
  function copyMd(mode) {
    mode = mode || P.copy_mode;
    var text = formatForCopy(mdOut.value, mode);
    if (!mdOut.value.trim()) { toast('Nothing to copy yet'); return Promise.resolve(); }
    return writeClip(text).then(function (r) {
      if (!r.ok) { toast('Copy failed (' + r.reason + '). Select the text and press Ctrl+C.', true); return; }
      var b = $('copyMainBtn'); b.textContent = '✓ Copied'; setTimeout(function () { b.textContent = COPY_LABEL[P.copy_mode] || 'Copy'; }, 1500);
      toast('Copied ' + (COPY_LABEL[mode] || 'Copy').replace('Copy ', '').toLowerCase() + ' (~' + Math.ceil(text.length / 4).toLocaleString() + ' tokens)');
    });
  }
  function saveMd() { var t = mdOut.value; if (!t) return; if (api()) api().save_markdown(t); else download('aether-intake.md', t, 'text/markdown'); }
  function download(name, text, type) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: type || 'text/plain' }));
    a.download = name; document.body.appendChild(a); a.click(); a.remove();
  }
  function exportHtml() {
    var th = themeById(P.theme);
    if (api()) { api().export_offline_html(mdOut.value, P.font, th.id); return; }
    download('aether-intake.html', '<!doctype html><meta charset="utf-8"><title>Aether Intake</title><body style="margin:0;background:' + th.color + ';color:' + th.fg + ';font:16px/1.6 system-ui"><main style="max-width:820px;margin:auto;padding:48px 24px">' + mdToHtml(mdOut.value, true) + '</main>', 'text/html');
  }
  function exportPlate() { if (api()) api().export_agp_plate(mdOut.value).then(function (r) { if (r && r.error) toast(r.error, true); else toast('Plate saved'); }); }
  function pasteAt(sel) {
    return readClip().then(function (r) {
      if (!r.ok || !r.text) { clipProblem(r); return; }
      if (sel) {
        pushUndo(); mdOut.focus(); mdOut.setRangeText(r.text, sel.s, sel.e, 'end'); onEdit();
      } else addPasted(r.text);
    });
  }
  function edSel() { return { s: mdOut.selectionStart, e: mdOut.selectionEnd }; }
  function edCopy(sel) {
    sel = sel || edSel(); var v = mdOut.value, text = v.slice(sel.s, sel.e);
    if (!text) { var a = v.lastIndexOf('\n', sel.s - 1) + 1, b = v.indexOf('\n', sel.s); text = v.slice(a, b < 0 ? v.length : b); }
    if (!text) { toast('Nothing to copy'); return Promise.resolve(); }
    return writeClip(text).then(function (r) { r.ok ? toast('Copied') : toast('Copy failed (' + r.reason + ')', true); });
  }
  function edCut(sel) {
    sel = sel || edSel(); if (sel.s === sel.e) { toast('Select some text to cut'); return Promise.resolve(); }
    var text = mdOut.value.slice(sel.s, sel.e);
    return writeClip(text).then(function (r) {
      if (!r.ok) { toast('Cut cancelled: the clipboard write failed.', true); return; }
      pushUndo(); mdOut.setRangeText('', sel.s, sel.e, 'end'); mdOut.focus(); onEdit();
    });
  }
  function repairDoc() { pushUndo(); mdOut.value = repairMd(mdOut.value, P.normalize_punctuation); mdOut.focus(); onEdit(); toast('Fences and whitespace repaired'); }

  // ---------- right-click ----------
  var ctx = $('ctxMenu');
  function closeMenus() {
    ctx.hidden = true; $('surfaceMenu').hidden = true; $('copyMenu').hidden = true;
    Array.prototype.forEach.call(document.querySelectorAll('.menu'), function (m) { m.classList.remove('open'); m.querySelector('.menu-panel').hidden = true; });
  }
  function openCtx(e) {
    if (e.shiftKey) return;
    var t = e.target instanceof Element ? e.target : (e.target && e.target.parentElement); if (!t || t.closest('.menubar,.toolbar,.menu-panel,select,input')) return;
    e.preventDefault();
    if (t.closest('#ctxMenu')) return;
    closeMenus();
    var inEd = t === mdOut, inPrev = !!t.closest('#mdPreview'), hasMd = !!mdOut.value, hasFiles = files.length > 0;
    var sel = inEd ? edSel() : { s: 0, e: 0 }, selText = inEd ? mdOut.value.slice(sel.s, sel.e) : String(window.getSelection());
    var word = inEd ? (issueAt(sel.s) || (sel.e > sel.s ? issueAt(sel.e) : null)) : null, items = [];
    if (word) {
      var seen = {};
      [word.best].concat(word.suggestions || []).forEach(function (s) {
        if (!s || seen[s]) return; seen[s] = 1;
        if (items.length < 3) items.push({ label: 'Fix “' + word.word + '” → “' + matchCase(word.word, s) + '”', cls: 'sug', run: function () { applySpell(word, s); } });
      });
      items.push({ label: 'Add “' + word.word + '” to dictionary', run: function () { addLex(word.word); } });
      items.push({ label: 'Ignore “' + word.word + '”', run: function () { ignored[word.word.toLowerCase()] = 1; renderIssues(); } });
      items.push('-');
    }
    items.push({ label: 'Copy', kbd: 'Ctrl+C', on: inEd || !!selText, run: function () { if (inEd) edCopy(sel); else writeClip(selText).then(function (r) { r.ok ? toast('Copied') : toast('Copy failed', true); }); } });
    items.push({ label: 'Cut', kbd: 'Ctrl+X', on: inEd && sel.s !== sel.e, run: function () { edCut(sel); } });
    items.push({ label: 'Paste', kbd: 'Ctrl+V', on: true, run: function () { pasteAt(inEd ? sel : null); } });
    items.push({ label: 'Select all', kbd: 'Ctrl+A', on: inEd || inPrev, run: function () { if (inEd) { mdOut.focus(); mdOut.select(); } else { var r = document.createRange(); r.selectNodeContents($('mdPreview')); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); } } });
    items.push('-');
    items.push({ label: 'Copy clean Markdown', kbd: 'Alt+C', on: hasMd, run: function () { copyMd('clean'); } });
    items.push({ label: 'Copy full document', on: hasMd, run: function () { copyMd('full'); } });
    items.push({ label: 'Fix all typos', on: hasMd, run: function () { fixAllHigh(false); } });
    items.push({ label: 'Repair fences & whitespace', on: hasMd, run: repairDoc });
    items.push({ label: 'Undo', kbd: 'Ctrl+Z', on: undoStack.length > 0, run: actUndo });
    items.push({ label: 'Redo', kbd: 'Ctrl+Y', on: redoStack.length > 0, run: actRedo });
    items.push('-');
    items.push({ label: 'Re-forge files', kbd: 'Ctrl+Enter', on: hasFiles, run: function () { forge('explicit'); } });
    items.push({ label: 'Next paper colour', run: nextTheme });
    items.push({ label: 'Save .md', kbd: 'Ctrl+S', on: hasMd, run: saveMd });
    items.push({ label: 'Settings…', kbd: 'Ctrl+,', run: function () { showMenu('settings'); } });
    ctx.innerHTML = items.map(function (it, i) {
      return it === '-' ? '<hr>' : '<button role="menuitem" data-i="' + i + '"' + (it.on === false ? ' disabled' : '') + '><span class="' + (it.cls || '') + '">' + esc(it.label) + '</span><kbd>' + (it.kbd || '') + '</kbd></button>';
    }).join('');
    ctx.hidden = false; ctx.setAttribute('tabindex', '-1');
    ctx.style.left = Math.max(4, Math.min(e.clientX, window.innerWidth - ctx.offsetWidth - 4)) + 'px';
    ctx.style.top = Math.max(4, Math.min(e.clientY, window.innerHeight - ctx.offsetHeight - 4)) + 'px';
    ctx.focus({ preventScroll: true });
    ctx.onclick = function (ev) {
      var bt = ev.target instanceof Element ? ev.target : (ev.target && ev.target.parentElement);
      var b = bt ? bt.closest('button') : null; if (!b || b.disabled) return;
      ev.stopPropagation();
      var it = items[+b.getAttribute('data-i')]; ctx.hidden = true; it.run();
    };
    ctx.onkeydown = function (ev) {
      var bs = Array.prototype.filter.call(ctx.querySelectorAll('button'), function (b) { return !b.disabled; }), i = bs.indexOf(document.activeElement);
      if (ev.key === 'ArrowDown') { ev.preventDefault(); bs[(i + 1) % bs.length].focus(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
      else if (ev.key === 'Escape') { ctx.hidden = true; mdOut.focus(); }
    };
  }
  document.addEventListener('contextmenu', openCtx, true);
  document.addEventListener('mousedown', function (e) {
    var t = e.target instanceof Element ? e.target : (e.target && e.target.parentElement); if (!t) return;
    if (t.closest('#ctxMenu')) {
      if (e.button === 0) e.preventDefault();
      return;
    }
    ctx.hidden = true;
    if (!t.closest('.menu')) {
      Array.prototype.forEach.call(document.querySelectorAll('.menu'), function (m) { m.classList.remove('open'); m.querySelector('.menu-panel').hidden = true; });
    }
    if (!t.closest('.split-btn')) $('copyMenu').hidden = true;
    if (!t.closest('.menu-wrap')) $('surfaceMenu').hidden = true;
  }, true);
  window.addEventListener('blur', closeMenus);

  // ---------- menu bar + actions ----------
  function showMenu(name) {
    var m = document.querySelector('.menu[data-menu="' + name + '"]'); if (!m) return;
    var wasOpen = m.classList.contains('open'); closeMenus();
    if (wasOpen) return;
    m.classList.add('open'); m.querySelector('.menu-panel').hidden = false;
    if (name === 'settings') syncSettingsUI();
  }
  Array.prototype.forEach.call(document.querySelectorAll('.menu-title'), function (b) {
    var name = b.parentNode.getAttribute('data-menu');
    b.addEventListener('click', function () { showMenu(name); });
    b.addEventListener('mouseenter', function () { if (document.querySelector('.menu.open') && !b.parentNode.classList.contains('open')) { var open = document.querySelector('.menu.open'); open.classList.remove('open'); open.querySelector('.menu-panel').hidden = true; showMenu(name); } });
  });
  $('gearBtn').onclick = function () { showMenu('settings'); };
  $('copyMainBtn').onclick = function () { copyMd(); };
  $('copyModeBtn').onclick = function () { var h = $('copyMenu').hidden; closeMenus(); $('copyMenu').hidden = !h; };
  var ACT = {
    'pick': function () { $('picker').click(); },
    'paste-note': function () { readClip().then(function (r) { if (r.ok && r.text) addPasted(r.text); else clipProblem(r); }); },
    'save': saveMd, 'export-html': exportHtml, 'export-plate': exportPlate, 'clear-files': clearFiles,
    'undo': actUndo, 'redo': actRedo, 'cut': function () { edCut(); }, 'copy-sel': function () { edCopy(); },
    'paste-ed': function () { pasteAt(edSel()); }, 'select-all': function () { mdOut.focus(); mdOut.select(); },
    'fix-typos': function () { fixAllHigh(false); }, 'repair': repairDoc,
    'view-markdown': function () { switchView('markdown'); }, 'view-split': function () { switchView('split'); },
    'view-preview': function () { switchView('preview'); }, 'view-diagnostics': function () { switchView('diagnostics'); },
    'toggle-sidebar': function () { setPref('show_sidebar', !P.show_sidebar); syncSettingsUI(); },
    'toggle-inspector': function () { setPref('show_inspector', !P.show_inspector); syncSettingsUI(); },
    'toggle-dock': function () { setPref('show_issues_dock', !P.show_issues_dock); syncSettingsUI(); },
    'toggle-wrap': function () { setPref('word_wrap', !P.word_wrap); syncSettingsUI(); },
    'next-theme': nextTheme, 'forge': function () { forge('explicit'); },
    'copy-clean': function () { copyMd('clean'); }, 'copy-full': function () { copyMd('full'); },
    'copy-sources': function () { copyMd('sources'); }, 'copy-prompt': function () { copyMd('prompt'); },
    'clear-lexicon': clearLex, 'reset-settings': resetSettings
  };
  document.addEventListener('click', function (e) {
    var b = e.target instanceof Element ? e.target.closest('[data-act]') : null; if (!b) return;
    var inSettings = !!b.closest('#settingsPanel');
    if (!inSettings) closeMenus();
    if (ACT[b.getAttribute('data-act')]) ACT[b.getAttribute('data-act')]();
  });
  function switchView(v) {
    view = v;
    Array.prototype.forEach.call(document.querySelectorAll('.seg'), function (b) { b.classList.toggle('on', b.getAttribute('data-view') === v); });
    $('canvas').classList.toggle('split', v === 'split');
    $('paneMarkdown').classList.toggle('on', v === 'markdown' || v === 'split');
    $('panePreview').classList.toggle('on', v === 'preview' || v === 'split');
    $('paneDiagnostics').classList.toggle('on', v === 'diagnostics');
    if ((v === 'preview' || v === 'split') && previewDirty) renderPreview();
  }
  $('viewSeg').onclick = function (e) { var v = e.target instanceof Element ? e.target.getAttribute('data-view') : null; if (v) switchView(v); };

  // ---------- drop anywhere + paste ----------
  function hasFilesIn(e) { return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') >= 0; }
  window.addEventListener('dragenter', function (e) { e.preventDefault(); if (hasFilesIn(e)) { dragDepth++; $('dropOverlay').hidden = false; } });
  window.addEventListener('dragover', function (e) { e.preventDefault(); });
  window.addEventListener('dragleave', function (e) { e.preventDefault(); if (hasFilesIn(e) && --dragDepth <= 0) { dragDepth = 0; $('dropOverlay').hidden = true; } });
  window.addEventListener('drop', function (e) {
    e.preventDefault(); dragDepth = 0; $('dropOverlay').hidden = true;
    if (e.dataTransfer && e.dataTransfer.files.length) addFiles(e.dataTransfer.files);
  });
  document.addEventListener('paste', function (e) {
    var t = e.target instanceof Element ? e.target : null;
    if (!t || t === mdOut || t.closest('input,select,textarea,.menu-panel')) return;
    var cd = e.clipboardData; if (!cd) return;
    e.preventDefault();
    if (cd.files && cd.files.length) addFiles(cd.files);
    else { var tx = cd.getData('text'); if (tx) addPasted(tx); }
  });
  $('pickBtn').onclick = function () { $('picker').click(); };
  $('picker').onchange = function (e) { addFiles(e.target.files); e.target.value = ''; };
  $('pasteBtn').onclick = function () { readClip().then(function (r) { if (r.ok && r.text) addPasted(r.text); else clipProblem(r); }); };
  $('clearBtn').onclick = clearFiles;
  $('fileList').onclick = function (e) { var i = e.target instanceof Element ? e.target.getAttribute('data-i') : null; if (i !== null) { files.splice(+i, 1); renderFiles(); } };
  $('forgeBtn').onclick = function () { forge('explicit'); };
  $('saveBtn').onclick = saveMd;
  $('htmlBtn').onclick = exportHtml;
  $('plateBtn').onclick = exportPlate;

  document.addEventListener('keydown', function (e) {
    var k = e.key.toLowerCase(), c = e.ctrlKey || e.metaKey, ae = document.activeElement, free = ae === mdOut || ae === document.body || ae === ctx;
    if (k === 'escape') { closeMenus(); return; }
    if (c && k === 'enter') { e.preventDefault(); forge('explicit'); }
    else if ((c && e.shiftKey && k === 'c') || (e.altKey && k === 'c')) { e.preventDefault(); copyMd(); }
    else if (c && k === 's') { e.preventDefault(); saveMd(); }
    else if (c && k === ',') { e.preventDefault(); showMenu('settings'); }
    else if (c && !e.shiftKey && k === 'z' && free) { e.preventDefault(); actUndo(); }
    else if (c && (k === 'y' || (e.shiftKey && k === 'z')) && free) { e.preventDefault(); actRedo(); }
  });

  // ---------- startup ----------
  try { mergePrefs(JSON.parse(load('aether_forge_prefs_v2') || '{}')); } catch (e) { /* ignore corrupt local prefs */ }
  applyAll();
  switchView(P.default_view);
  renderIssues();
  window.addEventListener('pywebviewready', function () {
    $('modeNote').textContent = 'Desktop mode: full engine (spell check, AST, SQLite, Office files, plates).';
    Promise.resolve(api().get_prefs()).then(function (p) { mergePrefs(p); persistAll(); applyAll(); onEdit(); });
  });
  $('modeNote').textContent = api() ? 'Desktop mode: full engine.' : 'Portable mode: structure, variables, secret scrub, JSON checks, common typo fixes. Use the desktop app for full spell check, Word/PowerPoint/Excel/zip/PDF, SQLite and .agp.png.';
})();
