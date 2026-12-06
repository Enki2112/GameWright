using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

namespace Enki.GameWright
{
    /// <summary>
    /// GameWright's engine-neutral gameplay runtime (stage 6, Wire): an event bus, the player's inventory and save files.
    /// Events are plain strings, e.g. "objective.restore_power_o1.complete", "room.lobby.enter", "door.unlocked".
    /// Any controller works: the player is whatever has the "Player" tag or a GameWrightPlayer component.
    /// </summary>
    public static class GameWrightEvents
    {
        public static event Action<string> Raised;
        public static readonly List<string> History = new List<string>();

        public static void Raise(string name)
        {
            if (string.IsNullOrEmpty(name)) return;
            History.Add(name);
            if (History.Count > 200) History.RemoveAt(0);
            Raised?.Invoke(name);
        }

        public static void Reset() { History.Clear(); GameWrightInventory.Clear(); }
    }

    public static class GameWrightInventory
    {
        static readonly Dictionary<string, int> items = new Dictionary<string, int>();
        public static void Add(string item, int n = 1) { items[item] = Count(item) + n; GameWrightEvents.Raise("item." + item + ".pickup"); }
        public static bool Has(string item) => Count(item) > 0;
        public static int Count(string item) => items.TryGetValue(item, out var n) ? n : 0;
        public static void Clear() => items.Clear();
        public static IEnumerable<KeyValuePair<string, int>> All => items;
    }

    /// <summary>Marks the player object when it has no "Player" tag (bots and custom controllers).</summary>
    public class GameWrightPlayer : MonoBehaviour
    {
        public static bool Is(Component c) => c != null && (c.CompareTag("Player") || c.GetComponentInParent<GameWrightPlayer>() != null);

        public static Transform Find()
        {
            var p = FindAnyObjectByType<GameWrightPlayer>();
            if (p != null) return p.transform;
            try { var t = GameObject.FindWithTag("Player"); return t != null ? t.transform : null; }
            catch (UnityException) { return null; }
        }
    }

    /// <summary>Save files in persistentDataPath: player position, inventory, mission state, opened locks, defeated spawns.</summary>
    public static class GameWrightSave
    {
        [Serializable] public class Entry { public string key; public int value; }
        [Serializable]
        public class State
        {
            public string level, mission, objective;
            public int progress;
            public float[] position;
            public List<Entry> inventory = new List<Entry>();
            public List<string> openLocks = new List<string>(), defeated = new List<string>();
        }

        public static int Slot;
        public static string PathFor(int slot) => Path.Combine(Application.persistentDataPath, "gamewright_save_" + slot + ".json");
        public static readonly HashSet<string> OpenLocks = new HashSet<string>();
        public static readonly HashSet<string> Defeated = new HashSet<string>();

        public static void Save(string why = "")
        {
            var s = new State { level = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name };
            var m = GameWrightMission.Active;
            if (m != null) { s.mission = m.missionId; s.objective = m.CurrentId; s.progress = m.CurrentProgress; }
            var p = GameWrightPlayer.Find();
            if (p != null) s.position = new[] { p.position.x, p.position.y, p.position.z };
            foreach (var kv in GameWrightInventory.All) s.inventory.Add(new Entry { key = kv.Key, value = kv.Value });
            s.openLocks.AddRange(OpenLocks);
            s.defeated.AddRange(Defeated);
            File.WriteAllText(PathFor(Slot), JsonUtility.ToJson(s, true));
            GameWrightEvents.Raise("game.saved");
        }

        public static State Load()
        {
            var path = PathFor(Slot);
            if (!File.Exists(path)) return null;
            var s = JsonUtility.FromJson<State>(File.ReadAllText(path));
            GameWrightInventory.Clear();
            foreach (var e in s.inventory) GameWrightInventory.Add(e.key, e.value);
            OpenLocks.Clear(); foreach (var l in s.openLocks) OpenLocks.Add(l);
            Defeated.Clear(); foreach (var d in s.defeated) Defeated.Add(d);
            var m = GameWrightMission.Active;
            if (m != null && s.mission == m.missionId) m.Restore(s.objective, s.progress);
            var p = GameWrightPlayer.Find();
            if (p != null && s.position != null && s.position.Length == 3)
            {
                var cc = p.GetComponent<CharacterController>();
                if (cc != null) cc.enabled = false;
                p.position = new Vector3(s.position[0], s.position[1], s.position[2]);
                if (cc != null) cc.enabled = true;
            }
            GameWrightEvents.Raise("game.loaded");
            return s;
        }
    }

    /// <summary>A mission as a data-driven state machine: objectives complete in order, each raising
    /// objective.&lt;id&gt;.complete; the last raises mission.&lt;id&gt;.complete. Autosaves on the events in autosaveOn.</summary>
    public class GameWrightMission : MonoBehaviour
    {
        [Serializable]
        public class Objective
        {
            public string id, text, kind, room, item, next;
            public int count = 1, progress;
        }

        public static GameWrightMission Active;
        public string missionId, missionName;
        public List<Objective> objectives = new List<Objective>();
        public List<string> rewards = new List<string>();
        public List<string> autosaveOn = new List<string>();
        public int current;
        public bool complete;

        public Objective Current => current >= 0 && current < objectives.Count ? objectives[current] : null;
        public string CurrentId => Current?.id ?? "";
        public int CurrentProgress => Current?.progress ?? 0;

        void OnEnable() { Active = this; GameWrightEvents.Raised += OnEvent; }
        void OnDisable() { GameWrightEvents.Raised -= OnEvent; if (Active == this) Active = null; }
        void Start() { StartCurrent(); }

        void StartCurrent()
        {
            if (Current == null) return;
            GameWrightEvents.Raise("objective." + Current.id + ".start");
            CatchUp();
        }

        /// <summary>Completes a new objective at once when the player has already done it: holds the items it asks for
        /// (picked up early), or stands in its room. Without this, both would soft-lock the mission.</summary>
        void CatchUp()
        {
            var o = Current;
            if (o == null || complete) return;
            int need = Mathf.Max(1, o.count);
            if (o.kind == "collect" && !string.IsNullOrEmpty(o.item))
            {
                int have = Mathf.Min(GameWrightInventory.Count(o.item), need);
                if (have > o.progress && Report(o.id, have - o.progress) && have >= need) return;
            }
            foreach (var t in FindObjectsByType<GameWrightTrigger>(FindObjectsSortMode.None))
                if (t.objectiveId == o.id && t.playerInside && (t.type == "room" || t.type == "exit")) { Report(o.id); return; }
        }

        void OnEvent(string e) { if (autosaveOn.Contains(e)) GameWrightSave.Save(e); }

        /// <summary>Progress on an objective. Only the current objective counts, so order is enforced.</summary>
        public bool Report(string objectiveId, int amount = 1)
        {
            var o = Current;
            if (complete || o == null || o.id != objectiveId) return false;
            o.progress += amount;
            if (o.progress < Mathf.Max(1, o.count)) { GameWrightEvents.Raise("objective." + o.id + ".progress"); return true; }
            current++;
            GameWrightEvents.Raise("objective." + o.id + ".complete");
            if (Current == null)
            {
                complete = true;
                foreach (var r in rewards) GameWrightInventory.Add(r);
                GameWrightEvents.Raise("mission." + missionId + ".complete");
                GameWrightEvents.Raise("mission.complete");
            }
            else StartCurrent();
            return true;
        }

        public void Restore(string objectiveId, int progress)
        {
            int i = objectives.FindIndex(o => o.id == objectiveId);
            if (i < 0) { current = objectives.Count; complete = true; return; }
            current = i; complete = false;
            objectives[i].progress = progress;
        }
    }
}
