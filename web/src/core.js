/* GameWright core, browser port of gamewright/gdd_reader.py, gdd_lint.py, layout2d.py and
   trimforge_core/systems.py (needs + suggest). Keep behaviour in step with the Python; web/check_core.py
   compares the two on docs/GDD_TEMPLATE.md. Units are metres. */
const GW = (() => {
  "use strict";
  const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const wordRe = w => new RegExp("\\b" + esc(w) + "\\b");

  // ------------------------------------------------------------------ reader
  const SECTION_KEYS = [
    ["overview", ["overview", "summary", "concept", "pitch", "about"]],
    ["levels", ["level", "levels", "map", "maps", "world", "locations", "environments"]],
    ["missions", ["mission", "missions", "quest", "quests", "objectives", "story beats"]],
    ["characters", ["character", "characters", "player", "cast", "npc"]],
    ["enemies", ["enemy", "enemies", "ai", "bosses", "creatures"]],
    ["props", ["prop", "props", "set dressing", "furniture", "objects"]],
    ["items", ["item", "items", "weapons", "pickups", "loot", "inventory"]],
    ["music", ["music", "audio", "soundtrack"]],
    ["ui", ["ui", "menus", "menu", "screens", "hud", "interface"]],
    ["sfx", ["sfx", "sound effects", "sounds"]],
    ["cutscenes", ["cutscene", "cutscenes", "cinematic", "cinematics", "cinematics list"]],
    ["appendix", ["appendix", "lore", "notes", "business", "marketing", "references"]],
  ];
  const SIZE = /(\d+(?:\.\d+)?)\s*(?:m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*m\b/i;
  const HEIGHT = /(?:height|ceiling|tall)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*m/i;
  const FLOOR = /(?:floor|level|storey)\s*[:=]?\s*(-?\d+)\b/i;
  const CONNECT = /(?:connects?\s+(?:to|with)|leads?\s+to|->|→|door\s+to)\s+(.+?)(?:[.;]|$)/i;
  const SIZE3 = /(\d+(?:\.\d+)?)\s*(?:cm|m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:cm|m)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(cm|m)\b/i;
  const ROOM_REF = /\[\[([^\]]+)\]\]\s*(?:[x×]\s*(\d+))?/gi;
  const CONCEPT_REF = /concept\s*[:=]\s*([^\s,;]+)/i;
  const PROP_ROLES = [["low_cover", ["low cover", "half cover"]], ["full_cover", ["full cover", "high cover", "tall cover"]], ["cover", ["cover"]],
    ["walkable", ["walkable", "climbable", "step on", "jump on"]], ["interactable", ["interactable", "interact", "usable"]],
    ["blocker", ["blocker", "obstacle"]], ["decor", ["decor", "decoration", "dressing"]]];
  const PROP_PLACES = [["corner", ["corner"]], ["wall", ["against wall", "against the wall", "wall"]], ["floor", ["centre", "center", "middle", "open floor", "floor"]]];
  const OBJ_KINDS = [["defeat", ["defeat", "kill", "destroy", "eliminate", "beat"]], ["collect", ["collect", "find", "gather", "pick up", "retrieve", "grab"]],
    ["interact", ["activate", "hack", "open", "use", "press", "unlock", "repair", "switch"]],
    ["escort", ["escort", "protect", "guide"]], ["survive", ["survive", "hold out", "wait"]],
    ["escape", ["escape", "flee", "get out", "exfil"]], ["talk", ["talk", "speak", "meet", "ask"]],
    ["defend", ["defend", "guard"]], ["reach", ["reach", "go to", "enter", "get to", "find your way", "head to"]]];
  const UI_KINDS = [["splash", ["splash", "logo"]], ["main_menu", ["main menu", "title"]], ["settings", ["settings", "options"]],
    ["pause", ["pause"]], ["hud", ["hud"]], ["game_over", ["game over", "death"]], ["credits", ["credits"]], ["loading", ["loading"]]];

  const sectionOf = title => {
    const t = title.toLowerCase();
    for (const [key, words] of SECTION_KEYS) if (words.some(w => wordRe(w).test(t))) return key;
    return null;
  };
  const blocks = md => {
    const out = []; let cur = [0, "", []];
    for (const line of md.split(/\r?\n/)) {
      const m = line.match(/^(#{1,6})\s+(.*)$/);
      if (m) { out.push(cur); cur = [m[1].length, m[2].trim(), []]; } else cur[2].push(line);
    }
    out.push(cur);
    return out.filter(b => b[1] || b[2].some(l => l.trim()));
  };
  const bullets = lines => lines.map(l => l.match(/^\s*(?:[-*+]|\d+[.)])\s+(.*)$/)).filter(Boolean).map(m => m[1].trim());
  const stripLabel = (text, label) => text.replace(new RegExp("^\\s*(?:" + label + ")\\s*[:\\-–]\\s*", "i"), "").trim();
  const nameAndRest = b => {
    const m = b.match(/^\*{0,2}([^:—–(]+?)\*{0,2}\s*(?:[:—–(]\s*(.*))?$/);
    if (!m) return [b, ""];
    return [m[1].replace(/^[ *]+|[ *]+$/g, ""), (m[2] || "").replace(/\)+$/, "")];
  };

  const newRoom = (id, name) => ({ id, name, kind: "room", size_m: [8, 8], height_m: 3, floor: 0, connects: [], tags: [], music: "", locked: false });

  function parseRoom(text, idx) {
    const t = stripLabel(text, "room");
    const [name] = nameAndRest(t);
    const r = newRoom(slug(name) || "room_" + idx, name);
    const sm = t.match(SIZE);
    if (sm) r.size_m = [parseFloat(sm[1]), parseFloat(sm[2])]; else r.tags.push("size_missing");
    const hm = t.match(HEIGHT); if (hm) r.height_m = parseFloat(hm[1]);
    const fm = t.match(FLOOR); if (fm) r.floor = parseInt(fm[1], 10);
    const cm = t.match(CONNECT);
    const low = (cm ? t.slice(0, cm.index) : t).toLowerCase();   // this room's own words, not the rooms it connects to
    for (const tag of ["start", "goal", "boss", "secret", "safe", "checkpoint", "spawn", "exit"])
      if (wordRe(tag).test(low)) r.tags.push(tag === "exit" ? "goal" : tag === "spawn" ? "start" : tag);
    for (const kind of ["corridor", "hallway", "outdoor", "courtyard", "arena", "hub", "stairwell", "stairs"])
      if (low.includes(kind)) { r.kind = { hallway: "corridor", courtyard: "outdoor", stairs: "stairwell" }[kind] || kind; break; }
    if (cm) r.connects = cm[1].split(/,|\band\b|\//).map(slug).filter(Boolean);
    const mm = t.match(/music\s*[:=]\s*([^,;.)]+)/i);
    if (mm) r.music = mm[1].trim();
    return r;
  }

  function parseObjective(text, idx, mid) {
    const low = text.toLowerCase();
    let kind = "reach";
    for (const [k, words] of OBJ_KINDS) if (words.some(w => wordRe(w).test(low))) { kind = k; break; }
    const cm = text.match(/\b(\d+)\b/);
    const tm = text.match(/\b(?:in|at|to|from|the)\s+(?:the\s+)?([A-Z][\w ]+|[a-z][\w ]*room|[a-z][\w ]*hall\w*)/);
    return { id: mid + "_o" + (idx + 1), text, kind, target: tm ? slug(tm[1]) : "", count: cm && kind === "collect" ? parseInt(cm[1], 10) : 1 };
  }

  // 'Server rack: 0.6 x 1.0 x 2.0 m, full cover, against wall, [[Server Hall]] x6, concept: refs/rack.png' (gdd_reader.parse_prop)
  function roomRefs(text) {
    return [...text.matchAll(ROOM_REF)].map(m => ({ room: slug(m[1]), count: m[2] ? parseInt(m[2], 10) : 1 }));
  }

  const ACTOR_FIRST_WORDS = { player: "player", protagonist: "player", companion: "companion", ally: "companion",
    boss: "boss", animal: "animal", npc: "npc", enemy: "enemy" };

  // Same rules as gdd_reader.actor_role: the first word decides when it names a role; otherwise boss / companion /
  // animal words anywhere, never "player" mid-sentence. Everything under ## Enemies is an enemy (or a boss).
  function actorRole(rest, section) {
    const low = rest.replace(new RegExp(ROOM_REF.source, "gi"), " ").toLowerCase();
    const has = w => new RegExp("\\b" + w + "\\b").test(low);
    if (section === "enemies") return has("boss") ? "boss" : "enemy";
    const first = low.match(/^\W*([a-z]+)/);
    if (first && ACTOR_FIRST_WORDS[first[1]]) return ACTOR_FIRST_WORDS[first[1]];
    if (has("protagonist")) return "player";
    for (const [w, role] of [["boss", "boss"], ["companion", "companion"], ["ally", "companion"], ["animal", "animal"]])
      if (has(w)) return role;
    return "npc";
  }

  function parseProp(text, idx) {
    const [name, rest] = nameAndRest(stripLabel(text, "prop"));
    const p = { id: slug(name) || "prop_" + (idx + 1), name, size_m: [], role: "prop", place: "", rooms: [], concept: "", notes: rest, locked: false };
    const sm = text.match(SIZE3);
    if (sm) { const k = sm[4].toLowerCase() === "cm" ? 0.01 : 1; p.size_m = [1, 2, 3].map(i => Math.round(parseFloat(sm[i]) * k * 1e4) / 1e4); }
    for (const m of text.matchAll(ROOM_REF)) p.rooms.push({ room: slug(m[1]), count: m[2] ? parseInt(m[2], 10) : 1 });
    const cm = text.match(CONCEPT_REF); if (cm) p.concept = cm[1];
    const low = rest.replace(ROOM_REF, " ").replace(new RegExp(CONCEPT_REF.source, "gi"), " ").toLowerCase();
    const has = w => wordRe(w).test(low);
    const role = PROP_ROLES.find(([, ws]) => ws.some(has)); p.role = role ? role[0] : "prop";
    if (p.role === "cover" && p.size_m.length) p.role = p.size_m[2] <= 1.3 ? "low_cover" : "full_cover";
    const place = PROP_PLACES.find(([, ws]) => ws.some(has)); p.place = place ? place[0] : "";
    return p;
  }

  function read(md, titleHint) {
    const g = { title: titleHint || "Untitled", genre: "", camera: "", summary: "", needs: {}, levels: [], missions: [], actors: [], items: [], props: [],
      music: [], ui: [], sfx: [], cutscenes: [], preferences: {}, systems: { engine: "unity", controller: "", ai: [], frameworks: [], suggestions: {} },
      flags: [], version: 1 };
    let section = null, level = null, mission = null, cut = null;
    for (const [depth, head, lines] of blocks(md)) {
      if (depth === 1 && head) {
        const t = head.replace(/\s*[:\-–]?\s*(game design document|gdd)\s*[:\-–]?\s*/gi, "").replace(/^[ :\-–]+|[ :\-–]+$/g, "");
        g.title = t || g.title;
      }
      const sec = head ? sectionOf(head) : null;
      if (depth === 2 && head) { section = sec; level = mission = cut = null; }   // unknown H2 sections are skipped
      else if (sec && depth <= 2) { section = sec; level = mission = cut = null; }
      else if (head && depth >= 3 && section === "levels") {
        const name = stripLabel(head, "level");
        level = { id: slug(name), name, setting: "", rooms: [], concept_images: [], notes: [], locked: false };
        g.levels.push(level);
      } else if (head && depth >= 3 && section === "missions") {
        const [name] = nameAndRest(stripLabel(head, "mission|quest"));
        mission = { id: slug(name), name, level: "", objectives: [], rewards: [], locked: false };
        const lm = head.match(/level\s*[:=]\s*([^)]+)/i); if (lm) mission.level = slug(lm[1]);
        g.missions.push(mission);
      }
      if (head && depth >= 3 && section === "cutscenes") {
        const [name] = nameAndRest(stripLabel(head, "cutscene"));
        cut = { id: slug(name), name, level: "", trigger: "", participants: [], boards: [], lines: "", exit: "" };
        const lm = head.match(/level\s*[:=]\s*([^)]+)/i); if (lm) cut.level = slug(lm[1]);
        g.cutscenes.push(cut);
      }
      const body = lines.join("\n");
      const bl = bullets(lines);
      if (section === "overview") {
        for (const b of bl.concat(lines.filter(l => l.includes(":")))) {
          const i = b.indexOf(":"); if (i < 0) continue;
          const kl = b.slice(0, i).replace(/^[ *\-]+|[ *\-]+$/g, "").toLowerCase(), v = b.slice(i + 1).trim();
          if (kl === "genre") g.genre = v;
          else if (["engine", "controller", "ai", "platform", "platforms", "render pipeline"].includes(kl)) g.preferences[kl.replace(/ /g, "_")] = v;
          else if (["camera", "perspective", "view"].includes(kl)) g.camera = v;
        }
        const text = lines.map(l => l.trim()).filter(l => l && !l.startsWith("-") && !l.startsWith("*")).join(" ");
        if (text && !g.summary) g.summary = text.slice(0, 600);
      } else if (section === "levels" && level) {
        for (const b of bl) {
          if (/^\s*setting\s*:/i.test(b)) level.setting = stripLabel(b, "setting");
          else if (/^\s*concept\s*:/i.test(b)) level.concept_images.push(stripLabel(b, "concept"));
          else level.rooms.push(parseRoom(b, level.rooms.length));
        }
        for (const m of body.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)) if (!level.concept_images.includes(m[1])) level.concept_images.push(m[1]);
      } else if (section === "missions" && mission) {
        for (const b of bl) {
          if (/^\s*rewards?\s*:/i.test(b)) mission.rewards.push(...stripLabel(b, "rewards?").split(",").map(x => x.trim()).filter(Boolean));
          else if (/^\s*level\s*:/i.test(b)) mission.level = slug(stripLabel(b, "level"));
          else mission.objectives.push(parseObjective(b, mission.objectives.length, mission.id));
        }
      } else if (section === "characters" || section === "enemies") {
        for (const b of bl) {
          const [name, rest] = nameAndRest(b);
          const ab = b.match(/abilit(?:y|ies)\s*[:=]\s*(.+)$/i);
          g.actors.push({ id: slug(name), name, role: actorRole(rest, section), abilities: ab ? ab[1].split(",").map(x => x.trim()) : [],
            notes: rest, rooms: roomRefs(b) });
        }
      } else if (section === "items") {
        for (const b of bl) {
          const [name, rest] = nameAndRest(b), low = b.replace(new RegExp(ROOM_REF.source, "gi"), " ").toLowerCase();
          const kind = ["gun", "rifle", "sword", "weapon", "pistol", "bow"].some(w => low.includes(w)) ? "weapon" :
            (low.includes("key") || low.includes("keycard")) ? "key" : ["health", "potion", "medkit", "ammo"].some(w => low.includes(w)) ? "consumable" : "pickup";
          g.items.push({ id: slug(name), name, kind, notes: rest, rooms: roomRefs(b) });
        }
      } else if (section === "props") {
        for (const b of bl) g.props.push(parseProp(b, g.props.length));
      } else if (section === "music") {
        for (const b of bl) {
          const [name, rest] = nameAndRest(b);
          const rooms = [...b.matchAll(/\[\[([^\]]+)\]\]/g)].map(m => slug(m[1]));
          g.music.push({ id: slug(name), name, mood: rest, rooms });
        }
      } else if (section === "ui") {
        for (const b of bl) {
          const [name] = nameAndRest(b), low = b.toLowerCase();
          const k = UI_KINDS.find(([, ws]) => ws.some(w => low.includes(w)));
          g.ui.push({ id: slug(name), name, kind: k ? k[0] : "menu" });
        }
      } else if (section === "cutscenes" && cut) {
        for (const b of bl) {
          const i = b.indexOf(":"); const k = (i < 0 ? b : b.slice(0, i)).trim().toLowerCase(), v = i < 0 ? "" : b.slice(i + 1).trim();
          if (k === "trigger") cut.trigger = v;
          else if (k === "participants") cut.participants = v.split(",").map(x => x.trim()).filter(Boolean);
          else if (k === "boards") cut.boards = v.split(/,|\s+(?=https?:\/\/)/).map(x => x.trim()).filter(Boolean);
          else if (k === "lines") cut.lines = v;
          else if (k === "exit") cut.exit = v;
        }
      } else if (section === "sfx") {
        for (const b of bl) { const [name, rest] = nameAndRest(b); g.sfx.push({ id: slug(name), name, trigger: rest }); }
      }
    }
    for (const z of g.music) for (const L of g.levels) for (const r of L.rooms) if (z.rooms.includes(r.id) && !r.music) r.music = z.name;
    if (g.levels.length === 1) for (const m of g.missions) if (!m.level) m.level = g.levels[0].id;
    for (const L of g.levels) {
      const ids = Object.fromEntries(L.rooms.map(r => [r.id, r]));
      for (const r of L.rooms) for (const c of [...r.connects]) if (ids[c] && !ids[c].connects.includes(r.id)) ids[c].connects.push(r.id);
    }
    g.needs = needsFromText(md);
    return g;
  }

  const findLevel = (g, key) => { const k = key.toLowerCase(); return g.levels.find(l => l.id === k || l.name.toLowerCase() === k) || null; };
  const findRoom = (L, key) => { const k = slug(key); return L.rooms.find(r => r.id === k || slug(r.name) === k) || null; };

  // ------------------------------------------------------------------ lint
  const fm = v => v.toFixed(2).replace(/\.?0+$/, "");
  function lintPlacement(g, add) {   // gdd_lint._lint_placement
    const ids = new Set(g.levels.flatMap(L => L.rooms.map(r => r.id)));
    const groups = [["Actor", g.actors.filter(a => a.role !== "player" && a.role !== "companion")], ["Item", g.items]];
    for (const [kind, things] of groups) {
      for (const t of things) {
        const where = kind + " " + t.name;
        if (!t.rooms.length) add("info", where, "Not placed in any room; add '[[Room]] x N' so Wire can spawn it.");
        for (const ref of t.rooms) if (!ids.has(ref.room)) add("error", where, "Placed in unknown room '" + ref.room + "'.");
      }
    }
  }

  function lintProps(g, add) {   // gdd_lint._lint_props
    const WALL = 0.2, CAPSULE_H = 1.92, MAX_STEP = 0.45;
    for (const p of g.props) {
      const where = "Prop " + p.name;
      if (!p.size_m.length) add("warn", where, "No size: add 'W x D x H m' (e.g. '0.6 x 1.0 x 2.0 m'). It is not placed until it has one.");
      if (!p.rooms.length) add("info", where, "Not placed in any room; add '[[Room]] x N' to place it.");
      for (const ref of p.rooms) {
        const rooms = g.levels.flatMap(L => L.rooms.filter(r => r.id === ref.room));
        if (!rooms.length) add("error", where, "Placed in unknown room '" + ref.room + "'.");
        if (!p.size_m.length) continue;
        const [w, d, h] = p.size_m;
        for (const r of rooms) {
          const iw = r.size_m[0] - WALL, id = r.size_m[1] - WALL;
          if (h > r.height_m) add("error", where, fm(h) + " m tall: does not fit under the " + r.name + " ceiling (" + fm(r.height_m) + " m).");
          if (!((w <= iw && d <= id) || (d <= iw && w <= id))) add("error", where, fm(w) + " x " + fm(d) + " m footprint does not fit inside " + r.name + " (" + fm(r.size_m[0]) + " x " + fm(r.size_m[1]) + " m).");
        }
      }
      if (!p.size_m.length) continue;
      const h = p.size_m[2];
      if (p.role === "low_cover" && !(h >= 0.8 && h <= 1.3)) add("warn", where, "Low cover is usually 0.8 to 1.3 m tall (hidden when crouched, shoot over it standing); this is " + fm(h) + " m.");
      if (p.role === "full_cover" && h < CAPSULE_H) add("warn", where, "Full cover should hide a standing character (" + fm(CAPSULE_H) + " m capsule); this is " + fm(h) + " m.");
      if (p.role === "walkable" && h > MAX_STEP) add("info", where, fm(h) + " m is higher than the " + fm(MAX_STEP) + " m step: the player needs a jump, ramp or steps to get on it.");
    }
  }

  function lint(g) {
    const out = [], add = (severity, where, message) => out.push({ severity, where, message });
    if (!g.genre) add("warn", "Overview", "No genre stated (e.g. 'Genre: third-person stealth shooter').");
    if (!g.camera) add("warn", "Overview", "No camera stated (first-person, third-person, top-down).");
    if (!g.levels.length) add("error", "Levels", "No levels found. Add '### Level: Name' with one bullet per room.");
    for (const L of g.levels) {
      if (!L.rooms.length) add("error", "Level " + L.name, "No rooms listed.");
      const ids = new Set(L.rooms.map(r => r.id));
      if (L.rooms.length && !L.rooms.some(r => r.tags.includes("start"))) add("warn", "Level " + L.name, "No start room tagged; the first room will be used.");
      if (L.rooms.length && !L.rooms.some(r => r.tags.includes("goal"))) add("warn", "Level " + L.name, "No goal/exit room tagged; the last mission objective's room will be used.");
      for (const r of L.rooms) {
        if (r.tags.includes("size_missing")) add("warn", "Room " + r.name, "No size: add e.g. '12 x 8 m'. A default 8 x 8 m will be used.");
        for (const c of r.connects) if (!ids.has(c)) add("error", "Room " + r.name, "Connects to unknown room '" + c + "'.");
        if (!r.connects.length && L.rooms.length > 1) add("warn", "Room " + r.name, "Not connected to anything; it will be placed but unreachable.");
      }
      if (!L.concept_images.length) add("info", "Level " + L.name, "No concept image; the 2D plan will be built from text only.");
    }
    if (!g.missions.length) add("warn", "Missions", "No missions found. Add '### Mission: Name (level: X)' with one bullet per objective.");
    for (const m of g.missions) {
      if (!m.objectives.length) add("error", "Mission " + m.name, "No objectives.");
      const L = m.level ? findLevel(g, m.level) : null;
      if (m.level && !L) add("error", "Mission " + m.name, "Refers to unknown level '" + m.level + "'.");
      for (const o of m.objectives)
        if (L && o.kind === "reach" && o.target && !findRoom(L, o.target)) add("warn", "Objective " + o.id, "Target '" + o.target + "' is not a room in " + L.name + ".");
    }
    if (!g.actors.some(a => a.role === "player")) add("warn", "Characters", "No player character described.");
    if (!g.ui.length) add("info", "UI", "No screens listed; default splash, main menu, settings, pause, HUD and game over will be generated.");
    for (const c of g.cutscenes) {
      if (!c.trigger) add("warn", "Cutscene " + c.name, "No trigger (objective, room or event).");
      if (!c.exit) add("warn", "Cutscene " + c.name, "No exit state (what gameplay resumes into).");
      if (c.level && !findLevel(g, c.level)) add("error", "Cutscene " + c.name, "Refers to unknown level '" + c.level + "'.");
    }
    lintProps(g, add);
    lintPlacement(g, add);
    if (!g.music.length) add("info", "Music", "No music zones; one ambient zone per level will be created.");
    return out;
  }

  // ------------------------------------------------------------------ systems
  const CATALOG = [
    { id: "atpc", name: "ATPC (your controller)", engine: "unity", kind: "controller", caps: ["third_person", "shooter", "melee", "climbing", "swimming", "health"] },
    { id: "invector", name: "Invector Third Person Controller", engine: "unity", kind: "controller", caps: ["third_person", "shooter", "melee", "inventory", "health", "ai_basic", "climbing", "swimming"] },
    { id: "opsive_ucc", name: "Opsive Ultimate Character Controller", engine: "unity", kind: "controller", caps: ["third_person", "first_person", "shooter", "melee", "inventory", "health", "multiplayer", "vehicles"] },
    { id: "malbers_ac", name: "Malbers Animal Controller / Human Controllers", engine: "unity", kind: "controller", caps: ["third_person", "animals", "riding", "melee", "creatures", "flying", "swimming", "health"] },
    { id: "gc2", name: "Game Creator 2", engine: "unity", kind: "framework", caps: ["third_person", "visual_scripting", "quests", "dialogue", "inventory", "stats", "melee", "shooter", "save"] },
    { id: "fs", name: "FS (Fantacode) Shooter / Melee", engine: "unity", kind: "controller", caps: ["third_person", "shooter", "melee", "parkour", "cover"] },
    { id: "fps_engine", name: "FPS Engine (Cowsins)", engine: "unity", kind: "controller", caps: ["first_person", "shooter", "movement_advanced"] },
    { id: "ufe2", name: "Universal Fighting Engine 2", engine: "unity", kind: "framework", caps: ["fighting", "versus", "combos", "menus"] },
    { id: "starter_assets", name: "Unity Starter Assets", engine: "unity", kind: "controller", caps: ["third_person", "first_person", "prototype"] },
    { id: "emerald_ai", name: "Emerald AI", engine: "unity", kind: "ai", caps: ["ai_melee", "ai_ranged", "ai_factions", "ai_wildlife", "ai_companion"] },
    { id: "blaze_ai", name: "Blaze AI", engine: "unity", kind: "ai", caps: ["ai_melee", "ai_ranged", "ai_stealth", "ai_cover", "ai_squad"] },
    { id: "behavior_designer", name: "Behavior Designer", engine: "unity", kind: "ai", caps: ["ai_custom", "ai_behavior_trees"] },
    { id: "gasp", name: "Game Animation Sample (motion matching)", engine: "unreal", kind: "controller", caps: ["third_person", "motion_matching", "traversal", "climbing"] },
    { id: "als", name: "ALS-Refactored", engine: "unreal", kind: "controller", caps: ["third_person", "locomotion_advanced", "climbing"] },
    { id: "lyra", name: "Lyra framework", engine: "unreal", kind: "framework", caps: ["third_person", "first_person", "shooter", "multiplayer", "abilities", "menus"] },
    { id: "gas", name: "Gameplay Ability System", engine: "unreal", kind: "framework", caps: ["abilities", "stats", "health"] },
    { id: "statetree", name: "StateTree + Smart Objects", engine: "unreal", kind: "ai", caps: ["ai_custom", "ai_melee", "ai_ranged", "ai_behavior_trees"] },
    { id: "mass_ai", name: "Mass AI (crowds)", engine: "unreal", kind: "ai", caps: ["ai_crowds"] },
  ];
  const NEED_WORDS = {
    third_person: ["third-person", "third person", "over-the-shoulder", "tps"], first_person: ["first-person", "first person", "fps"],
    shooter: ["shooter", "gun", "rifle", "ammo", "shoot", "firearm"], melee: ["melee", "sword", "combo", "parry", "blade", "axe"],
    fighting: ["fighting game", "fighter", "versus", "1v1", "round-based"], stealth: ["stealth", "sneak", "detection", "takedown"],
    climbing: ["climb", "mantle", "ledge", "vault", "parkour", "traversal"], swimming: ["swim", "underwater", "dive"],
    animals: ["animal", "creature", "wolf", "horse", "dragon"], riding: ["ride", "mount", "horse"],
    vehicles: ["vehicle", "car", "drive", "truck", "airplane", "aircraft"], multiplayer: ["multiplayer", "co-op", "coop", "online", "pvp"],
    quests: ["quest", "mission", "objective"], dialogue: ["dialogue", "dialog", "conversation", "npc talk"],
    inventory: ["inventory", "loot", "crafting", "items"], survival: ["survival", "hunger", "stamina", "thirst"],
    ai_squad: ["squad", "flank", "suppress"], ai_crowds: ["crowd", "civilians", "city population"],
    ai_wildlife: ["wildlife", "predator", "prey"], ai_companion: ["companion", "ally", "follower"],
  };
  const NEED_TO_CAPS = { stealth: ["ai_stealth"], survival: ["stats", "health"], fighting: ["fighting"] };

  function needsFromText(text) {
    const t = text.toLowerCase(), out = {};
    for (const [need, words] of Object.entries(NEED_WORDS)) {
      let hits = 0;
      for (const w of words) hits += (t.match(new RegExp("(?<![a-z])" + esc(w) + "(?:s|es|ing|ed)?(?![a-z])", "g")) || []).length;
      if (hits) out[need] = hits;
    }
    return out;
  }

  function suggest(needs, installedIds, engine, prefer) {
    const have = new Set(installedIds || []), pref = prefer || ["atpc"];
    const want = new Set();
    for (const n of Object.keys(needs)) { want.add(n); (NEED_TO_CAPS[n] || []).forEach(c => want.add(c)); }
    const aiWant = new Set([...want].filter(w => w.startsWith("ai_")));
    if (want.has("melee")) aiWant.add("ai_melee");
    if (want.has("shooter")) aiWant.add("ai_ranged");
    const out = { controller: [], ai: [], framework: [] };
    for (const c of CATALOG) {
      if (c.engine !== engine) continue;
      const caps = new Set(c.caps);
      const target = c.kind === "ai" ? aiWant : new Set([...want].filter(w => !w.startsWith("ai_")));
      const covered = [...caps].filter(x => target.has(x)).sort(), missing = [...target].filter(x => !caps.has(x)).sort();
      const score = covered.length * 2 + (have.has(c.id) ? 5 : 0) + (pref.includes(c.id) ? 2 : 0);
      if (!covered.length && !have.has(c.id)) continue;
      const why = [];
      if (have.has(c.id)) why.push("installed");
      if (pref.includes(c.id)) why.push("your own system");
      if (covered.length) why.push("covers " + covered.map(x => x.replace(/_/g, " ")).join(", "));
      out[c.kind].push({ id: c.id, name: c.name, score, installed: have.has(c.id), covers: covered, gaps: missing, why: why.join("; ") });
    }
    for (const k in out) out[k].sort((a, b) => b.score - a.score || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    return out;
  }

  // ------------------------------------------------------------------ layout
  const DEFAULT_METRICS = { capsule_d: 0.84, capsule_h: 1.92, corridor_w: 2.4, corridor_len: 4.0, door_w: 1.2,
    min_room: 2.5, min_height: 2.4, walk_speed: 4.5, max_step: 0.45, mantle: [0.45, 1.4] };
  const ZONE_COLOURS = ["#1f6f6a", "#6a4c93", "#8a5a2b", "#2f5d8a", "#7a2e4a", "#4f6b2a", "#5a5f6a"];

  const placedRoom = (r, x, y) => ({ id: r.id, name: r.name, x, y, w: r.size_m[0], d: r.size_m[1], floor: r.floor,
    height: r.height_m, kind: r.kind, tags: [...r.tags], music: r.music, locked: false });
  const cx = r => r.x + r.w / 2, cy = r => r.y + r.d / 2;
  const overlaps = (a, o, gap = 0) => !(a.x + a.w + gap <= o.x || o.x + o.w + gap <= a.x || a.y + a.d + gap <= o.y || o.y + o.d + gap <= a.y);
  const startRoom = L => L.rooms.find(r => r.tags.includes("start")) || L.rooms[0];

  function place(L, m) {
    const byId = Object.fromEntries(L.rooms.map(r => [r.id, r]));
    const gap = m.corridor_len, placed = {};
    const floors = [...new Set(L.rooms.map(r => r.floor))].sort((a, b) => a - b);
    for (const fl of floors) {
      const rooms = L.rooms.filter(r => r.floor === fl);
      let start = rooms.find(r => r.tags.includes("start"));
      if (!start) start = rooms.find(r => r.connects.some(c => byId[c] && byId[c].floor !== fl)) || rooms[0];
      const order = [start.id], seen = new Set([start.id]), floorPlaced = [];
      const put = (r, x, y) => { const p = placedRoom(r, x, y); placed[r.id] = p; floorPlaced.push(p); return p; };
      // a floor reached by stairs sits over (or under) the room its stairs come from, so 3D floors line up
      const anchorId = start.connects.find(c => placed[c] && placed[c].floor !== fl);
      if (anchorId) { const a = placed[anchorId]; put(start, cx(a) - start.size_m[0] / 2, cy(a) - start.size_m[1] / 2); }
      else put(start, 0, 0);
      let pending = rooms.filter(r => r.id !== start.id);
      while (order.length || pending.length) {
        if (!order.length) {
          const r = pending[0];
          const maxy = Math.max(...floorPlaced.map(p => p.y + p.d));
          put(r, 0, maxy + gap * 2); seen.add(r.id); order.push(r.id);
          pending = pending.filter(x => x.id !== r.id);
          continue;
        }
        const cur = placed[order.shift()];
        for (const nid of byId[cur.id].connects) {
          const n = byId[nid];
          if (!n || n.floor !== fl || seen.has(nid)) continue;
          const [w, d] = n.size_m;
          const cands = [[cur.x + cur.w + gap, cy(cur) - d / 2], [cx(cur) - w / 2, cur.y + cur.d + gap],
            [cur.x - gap - w, cy(cur) - d / 2], [cx(cur) - w / 2, cur.y - gap - d]];
          let spot = null;
          for (const mult of [1, 1.6, 2.4, 3.5, 5]) {
            for (const [x, y] of cands) {
              const x2 = cx(cur) + (x + w / 2 - cx(cur)) * mult - w / 2, y2 = cy(cur) + (y + d / 2 - cy(cur)) * mult - d / 2;
              const trial = { x: x2, y: y2, w, d };
              if (!floorPlaced.some(p => overlaps(trial, p, 1.0))) { spot = [x2, y2]; break; }
            }
            if (spot) break;
          }
          if (!spot) spot = [Math.max(...floorPlaced.map(p => p.x + p.w)) + gap, cur.y];
          put(n, spot[0], spot[1]); seen.add(nid); order.push(nid);
          pending = pending.filter(x => x.id !== nid);
        }
      }
    }
    return placed;
  }

  function edgePoint(r, tx, ty) {
    const dx = tx - cx(r), dy = ty - cy(r);
    if (Math.abs(dx) * r.d >= Math.abs(dy) * r.w) return [dx > 0 ? r.x + r.w : r.x, Math.min(Math.max(ty, r.y + 1), r.y + r.d - 1)];
    return [Math.min(Math.max(tx, r.x + 1), r.x + r.w - 1), dy > 0 ? r.y + r.d : r.y];
  }
  function route(a, b) {
    const p1 = edgePoint(a, cx(b), cy(b)), p2 = edgePoint(b, cx(a), cy(a));
    if (Math.abs(p1[0] - p2[0]) < 1e-6 || Math.abs(p1[1] - p2[1]) < 1e-6) return [p1, p2];
    const horizontalFirst = p1[0] === a.x || p1[0] === a.x + a.w;
    return [p1, horizontalFirst ? [p2[0], p1[1]] : [p1[0], p2[1]], p2];
  }

  const graph = L => Object.fromEntries(L.rooms.map(r => [r.id, [...r.connects]]));
  function shortest(g, a, b) {
    if (a === b) return [a];
    const prev = { [a]: null }, q = [a];
    while (q.length) {
      const c = q.shift();
      for (const n of g[c] || []) {
        if (n in prev) continue;
        prev[n] = c;
        if (n === b) { const out = [b]; while (prev[out[out.length - 1]] !== null) out.push(prev[out[out.length - 1]]); return out.reverse(); }
        q.push(n);
      }
    }
    return [];
  }

  /** Full plan for a level. `overrides` maps room id -> {x, y} for hand-moved rooms. */
  function planLevel(g, L, metrics, overrides) {
    const m = Object.assign({}, DEFAULT_METRICS, metrics || {});
    const plan = { level: L.id, rooms: [], corridors: [], stairs: [], path: [], objectives: [], checks: [], metrics: m, approved: false };
    if (!L.rooms.length) return plan;
    const placed = place(L, m);
    for (const [id, o] of Object.entries(overrides || {})) if (placed[id]) { placed[id].x = o.x; placed[id].y = o.y; placed[id].moved = placed[id].locked = true; }
    plan.rooms = L.rooms.filter(r => placed[r.id]).map(r => placed[r.id]);
    const done = new Set();
    for (const r of L.rooms) for (const c of r.connects) {
      const key = [r.id, c].sort(); const ks = key.join("\u0000");
      if (done.has(ks) || !placed[c]) continue;
      done.add(ks);
      const a = placed[r.id], b = placed[c];
      if (a.floor !== b.floor) { plan.stairs.push(key); continue; }
      plan.corridors.push({ a: a.id, b: b.id, points: route(a, b), width: m.corridor_w, floor: a.floor });
    }
    criticalPath(g, L, plan);
    runChecks(L, plan);
    return plan;
  }

  function criticalPath(g, L, plan) {
    const gr = graph(L), start = startRoom(L).id, targets = [];
    let n = 0;
    for (const mi of g.missions) {
      if (mi.level && mi.level !== L.id) continue;
      for (const o of mi.objectives) {
        n += 1;
        let rid = o.target in gr ? o.target : "";
        if (!rid) { const r = L.rooms.find(r => o.text.toLowerCase().includes(r.name.toLowerCase())); rid = r ? r.id : ""; }
        if (rid) targets.push(rid);
        plan.objectives.push([n, rid, o.text]);
      }
    }
    const goal = (L.rooms.find(r => r.tags.includes("goal")) || {}).id;
    if (goal && (!targets.length || targets[targets.length - 1] !== goal)) targets.push(goal);
    if (!targets.length) targets.push(L.rooms[L.rooms.length - 1].id);
    const path = [start];
    for (const t of targets) {
      const seg = shortest(gr, path[path.length - 1], t);
      if (!seg.length) { plan.checks.push({ severity: "error", check: "reachability", message: "No route from " + path[path.length - 1] + " to " + t }); continue; }
      path.push(...seg.slice(1));
    }
    plan.path = path;
  }

  const f1 = v => v.toFixed(1);
  const f0 = v => { const r = Math.round(v); return String(Math.abs(v % 1) === 0.5 && r % 2 ? r - 1 : r); };  // Python rounds half to even
  function runChecks(L, plan) {
    const m = plan.metrics, out = plan.checks, add = (severity, check, message) => out.push({ severity, check, message });
    const gr = graph(L), reach = new Set(), q = [startRoom(L).id];
    while (q.length) { const c = q.shift(); if (reach.has(c)) continue; reach.add(c); q.push(...(gr[c] || [])); }
    for (const r of L.rooms) if (!reach.has(r.id)) add("error", "reachability", r.name + " cannot be reached from the start");
    for (const [n, rid, text] of plan.objectives) {
      if (rid && !reach.has(rid)) add("error", "objectives", "Objective " + n + " (" + text + ") is in an unreachable room");
      if (!rid) add("warn", "objectives", "Objective " + n + " (" + text + ") is not tied to a room; place its trigger by hand");
    }
    for (const r of plan.rooms) {
      if (Math.min(r.w, r.d) < m.min_room) add("warn", "metrics", r.name + " is " + f1(Math.min(r.w, r.d)) + " m wide: tight for the " + m.capsule_d.toFixed(2) + " m capsule to turn");
      if (r.height < m.min_height) add("error", "metrics", r.name + " ceiling " + f1(r.height) + " m is below the " + f1(m.min_height) + " m minimum");
      const deg = (gr[r.id] || []).length;
      if (deg === 1 && !r.tags.some(t => ["start", "goal", "secret", "boss"].includes(t))) add("info", "flow", r.name + " is a dead end (fine for loot/secrets, consider a loop)");
    }
    if (m.corridor_w < m.capsule_d * 2) add("warn", "metrics", "Corridors (" + f1(m.corridor_w) + " m) fit one character at a time");
    if (m.door_w < m.capsule_d + 0.1) add("error", "metrics", "Doors (" + m.door_w.toFixed(2) + " m) are narrower than the capsule");
    for (let i = 0; i < plan.rooms.length; i++) for (const b of plan.rooms.slice(i + 1)) {
      const a = plan.rooms[i];
      if (a.floor === b.floor && overlaps(a, b)) add("error", "layout", a.name + " overlaps " + b.name);
    }
    let length = 0;
    const byId = Object.fromEntries(plan.rooms.map(r => [r.id, r]));
    for (let i = 0; i + 1 < plan.path.length; i++) {
      const ra = byId[plan.path[i]], rb = byId[plan.path[i + 1]];
      if (ra && rb) length += Math.abs(cx(ra) - cx(rb)) + Math.abs(cy(ra) - cy(rb)) + 3.5 * Math.abs(ra.floor - rb.floor);
    }
    plan.length_m = length; plan.time_s = length / m.walk_speed;
    add("info", "pacing", "Critical path ≈ " + f0(length) + " m, " + f0(length / m.walk_speed) + " s at walking pace, through " + plan.path.length + " rooms");
  }

  /** Plan as the engine plugins read it (same keys as layout2d.Plan.to_json). */
  function planJson(plan) {
    const d = {
      level: plan.level,
      rooms: plan.rooms.map(r => ({ id: r.id, name: r.name, x: r.x, y: r.y, w: r.w, d: r.d, floor: r.floor, height: r.height, kind: r.kind, tags: r.tags, music: r.music, locked: !!r.locked })),
      corridors: plan.corridors, stairs: plan.stairs, path: plan.path, objectives: plan.objectives, checks: plan.checks,
      metrics: plan.metrics, approved: !!plan.approved,
    };
    return JSON.stringify(d, null, 2);
  }

  // ------------------------------------------------------------------ level templates (port of gamewright/templates.py)
  const T_KINDS = ["hub", "linear", "arena", "loop", "tower"];
  const T_NAMES = ["Atrium", "Archive", "Workshop", "Barracks", "Vault", "Laboratory", "Storeroom", "Control Room", "Gallery",
    "Chapel", "Armory", "Garden", "Library", "Mess Hall", "Generator Room", "Observatory", "Infirmary",
    "Cellar", "Foundry", "Courtroom", "Cistern", "Kitchen", "Dormitory", "Server Room", "Pump Room", "Shrine"];
  const rh = x => Math.floor(x + 0.5);   // round half up, as templates._r
  const mulberry32 = seed => {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };
  function tLevel(seed) {
    const rnd = mulberry32(seed);
    const int = (lo, hi) => lo + Math.floor(rnd() * (hi - lo + 1));
    const names = [...T_NAMES];
    for (let i = names.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [names[i], names[j]] = [names[j], names[i]]; }
    const L = { rooms: [], int };
    L.name = () => names.length ? names.shift() : "Room " + (L.rooms.length + 1);
    L.room = (name, w, d, h = 3, floor = 0, tags = [], kind = "") => { const r = { name, w, d, h, floor, tags: [...tags], kind, links: [] }; L.rooms.push(r); return r; };
    L.size = (scale = 1) => { const w = int(6, 14), d = int(5, 12); return [Math.max(4, rh(w * scale)), Math.max(4, rh(d * scale))]; };
    L.link = (a, b) => { if (!a.links.includes(b.name) && !b.links.includes(a.name)) a.links.push(b.name); };
    return L;
  }
  const T_GEN = {
    hub(L, rooms, floors, scale) {
      const entry = L.room("Entry", 6, 4, 3, 0, ["start"]);
      const hub = L.room("Central Hub", Math.max(12, rh(16 * scale)), Math.max(12, rh(16 * scale)), 5);
      L.link(entry, hub);
      const wings = Math.max(1, Math.min(rooms - 2, 6));
      for (let i = 0; i < wings; i++) {
        const [w, d] = L.size(scale);
        const name = L.name();
        L.link(hub, L.room(name, w, d, L.int(3, 4), 0, i === wings - 1 ? ["goal"] : []));
      }
    },
    linear(L, rooms, floors, scale) {
      const main = Math.max(2, rooms - Math.max(0, Math.floor((rooms - 2) / 3)));
      const chain = [];
      for (let i = 0; i < main; i++) {
        const [w, d] = L.size(scale);
        const tags = i === 0 ? ["start"] : i === main - 1 ? ["goal"] : i === Math.floor(main / 2) ? ["checkpoint"] : [];
        const name = i === 0 ? "Entrance" : L.name();
        const r = L.room(name, i ? w : 6, i ? d : 5, L.int(3, 4), 0, tags);
        if (chain.length) L.link(chain[chain.length - 1], r);
        chain.push(r);
      }
      for (let k = 0; k < rooms - main; k++) {
        const host = chain[1 + (k * 3) % Math.max(1, main - 2)];
        const [w, d] = L.size(scale * 0.7);
        const name = L.name();
        L.link(host, L.room(name, w, d, 3, 0, k % 2 === 0 ? ["secret"] : []));
      }
    },
    arena(L, rooms, floors, scale) {
      const entry = L.room("Entry", 6, 4, 3, 0, ["start"]);
      const arena = L.room("Arena", Math.max(18, rh(24 * scale)), Math.max(18, rh(24 * scale)), 8, 0, ["boss"]);
      const ring = [];
      for (let i = 0; i < Math.max(2, Math.min(rooms - 3, 6)); i++) {
        const [w, d] = L.size(scale * 0.8);
        const name = L.name();
        const r = L.room(name, w, d, L.int(3, 4));
        L.link(r, arena);
        if (ring.length) L.link(ring[ring.length - 1], r);
        ring.push(r);
      }
      L.link(entry, ring[0]);
      L.link(arena, L.room("Way Out", 6, 6, 3, 0, ["goal"]));
    },
    loop(L, rooms, floors, scale) {
      const n = Math.max(3, rooms), ring = [];
      for (let i = 0; i < n; i++) {
        const [w, d] = L.size(scale);
        const tags = i === 0 ? ["start"] : i === Math.floor(n / 2) ? ["goal"] : [];
        const name = i === 0 ? "Gatehouse" : L.name();
        ring.push(L.room(name, w, d, L.int(3, 4), 0, tags));
      }
      for (let i = 0; i < n; i++) L.link(ring[i], ring[(i + 1) % n]);
    },
    tower(L, rooms, floors, scale) {
      floors = Math.max(2, Math.min(floors, 6));
      let extra = Math.max(0, rooms - 3 * floors), below = null;
      for (let f = 0; f < floors; f++) {
        const top = f === floors - 1;
        let hall;
        if (f === 0) hall = L.room("Lobby", Math.max(10, rh(12 * scale)), Math.max(8, rh(10 * scale)), 3.4, f, ["start"]);
        else if (top) hall = L.room("Roof", Math.max(12, rh(14 * scale)), Math.max(12, rh(14 * scale)), 3, f, ["goal"], "outdoor");
        else hall = L.room("Hall " + (f + 1), Math.max(10, rh(12 * scale)), Math.max(8, rh(10 * scale)), 3.4, f);
        if (below) L.link(below, hall);
        if (!top) {
          const n = extra > 0 || f === 0 ? 1 : 0;
          for (let k = 0; k < n; k++) {
            const [w, d] = L.size(scale * 0.8);
            const name = L.name();
            L.link(hall, L.room(name, w, d, 3, f));
            extra -= 1;
          }
          below = L.room("Stairwell " + (f + 1), 4, 7, 3.6, f, [], "stairwell");
          L.link(hall, below);
        }
      }
    },
  };

  /** Markdown for one generated level, same text as templates.generate(). */
  function generateLevel(kind, rooms = 6, seed = 1, name = "", floors = 3, scale = 1) {
    if (!T_GEN[kind]) throw new Error("unknown template '" + kind + "'; choose one of: " + T_KINDS.join(", "));
    const L = tLevel(seed);
    T_GEN[kind](L, Math.max(2, Math.trunc(rooms)), Math.trunc(floors), Number(scale));
    const title = name.trim() || kind[0].toUpperCase() + kind.slice(1) + " " + seed;
    const out = ["### Level: " + title, "- Setting: generated by the " + kind + " template (seed " + seed + "); describe it here"];
    for (const r of L.rooms) {
      const attrs = [r.w + " x " + r.d + " m"];
      if (r.h !== 3) attrs.push("height " + r.h + " m");
      if (r.floor) attrs.push("floor " + r.floor);
      if (r.kind) attrs.push(r.kind);
      attrs.push(...r.tags.map(t => t === "goal" ? "exit" : t));
      let line = "- " + r.name + " (" + attrs.join(", ") + ")";
      if (r.links.length) line += " connects to " + r.links.join(", ");
      out.push(line);
    }
    return out.join("\n") + "\n";
  }

  /** Same as templates.insert_level(): add a level at the end of '## Levels' (created if missing). */
  function insertLevel(md, levelMd) {
    const lines = md.split("\n");
    const start = lines.findIndex(l => /^##\s+levels?\b/i.test(l));
    const block = levelMd.replace(/\n+$/, "").split("\n");
    if (start < 0) {
      const body = md.replace(/\n+$/, "");
      return (body ? body + "\n\n" : "") + "## Levels\n" + block.join("\n") + "\n";
    }
    let end = lines.findIndex((l, i) => i > start && /^##\s/.test(l));
    if (end < 0) end = lines.length;
    while (end > start + 1 && !lines[end - 1].trim()) end--;
    return [...lines.slice(0, end), "", ...block, "", ...lines.slice(end)].join("\n").replace(/\n+$/, "") + "\n";
  }

  return { slug, read, lint, needsFromText, suggest, planLevel, planJson, findLevel, findRoom, DEFAULT_METRICS, ZONE_COLOURS, CATALOG, cx, cy, overlaps,
    TEMPLATE_KINDS: T_KINDS, generateLevel, insertLevel };
})();
if (typeof module !== "undefined") module.exports = GW;
