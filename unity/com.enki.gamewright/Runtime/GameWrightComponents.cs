using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

namespace Enki.GameWright
{
    /// <summary>A gameplay volume: room / exit (enter), pickup (enter takes the item), interact / talk (inside +
    /// Interact()), defeat (counts kills from spawners). Reports to the active mission and raises events.</summary>
    [RequireComponent(typeof(BoxCollider))]
    public class GameWrightTrigger : MonoBehaviour
    {
        public string triggerId, type = "room", objectiveId, room, item, actorId;
        public List<GameWrightSpawner> spawners = new List<GameWrightSpawner>();
        public int count = 1;
        public bool playerInside;
        public GameObject visual;            // pickup model / marker, hidden when taken
        int kills;

        void Awake() { GetComponent<BoxCollider>().isTrigger = true; }

        void OnEnable() { foreach (var s in spawners) if (s != null) s.Defeated += OnKill; }
        void OnDisable() { foreach (var s in spawners) if (s != null) s.Defeated -= OnKill; }

        void OnKill(GameWrightSpawner s)
        {
            if (type != "defeat") return;
            kills++;
            GameWrightMission.Active?.Report(objectiveId);
        }

        void OnTriggerEnter(Collider other)
        {
            if (!GameWrightPlayer.Is(other)) return;
            playerInside = true;
            if (type == "room" || type == "exit")
            {
                GameWrightEvents.Raise("room." + room + ".enter");
                GameWrightMission.Active?.Report(objectiveId);
            }
            else if (type == "pickup") Take();
        }

        void OnTriggerExit(Collider other) { if (GameWrightPlayer.Is(other)) playerInside = false; }

        void Update()
        {
#if ENABLE_LEGACY_INPUT_MANAGER
            if (playerInside && (type == "interact" || type == "talk") && Input.GetKeyDown(KeyCode.E)) Interact();
#endif
        }

        /// <summary>Call from your controller's interact input (or the playtest bot) while the player is inside.</summary>
        public bool Interact()
        {
            if (type != "interact" && type != "talk") return false;
            GameWrightEvents.Raise((type == "talk" ? "talk." : "interact.") + triggerId);
            return GameWrightMission.Active != null && GameWrightMission.Active.Report(objectiveId);
        }

        public void Take()
        {
            if (type != "pickup" || (visual != null && !visual.activeSelf)) return;
            if (!string.IsNullOrEmpty(item)) GameWrightInventory.Add(item);
            GameWrightEvents.Raise("item.pickup");
            if (visual != null) visual.SetActive(false);
            if (!string.IsNullOrEmpty(objectiveId)) GameWrightMission.Active?.Report(objectiveId);
            enabled = false;
            GetComponent<Collider>().enabled = false;
        }
    }

    /// <summary>A door locked until the player holds a key item. The solid blocker and a carving NavMeshObstacle come
    /// off when the player walks into the unlock volume with the key.</summary>
    public class GameWrightLock : MonoBehaviour
    {
        public string lockId, key, toRoom;
        public Collider blocker;
        public bool open;

        void Start() { if (GameWrightSave.OpenLocks.Contains(lockId)) Open(false); }

        void OnTriggerEnter(Collider other)
        {
            if (open || !GameWrightPlayer.Is(other)) return;
            if (GameWrightInventory.Has(key)) Open(true);
            else GameWrightEvents.Raise("door.locked");
        }

        public void Open(bool announce)
        {
            open = true;
            GameWrightSave.OpenLocks.Add(lockId);
            if (blocker != null) blocker.enabled = false;
            var obstacle = GetComponentInChildren<NavMeshObstacle>();
            if (obstacle != null) obstacle.enabled = false;
            foreach (var r in GetComponentsInChildren<Renderer>()) r.enabled = false;
            if (announce) GameWrightEvents.Raise("door.unlocked");
        }
    }

    /// <summary>Spawns an actor at each point on start (a prefab, or a capsule placeholder with a NavMeshAgent).
    /// Something is defeated when it is destroyed or calls GameWrightSpawned.Defeat().</summary>
    public class GameWrightSpawner : MonoBehaviour
    {
        public string spawnerId, actorId, role, behaviour = "idle";
        public GameObject prefab;
        public List<Vector3> points = new List<Vector3>();
        public readonly List<GameObject> alive = new List<GameObject>();
        public event System.Action<GameWrightSpawner> Defeated;

        void Start()
        {
            for (int i = 0; i < points.Count; i++)
            {
                var id = spawnerId + "/" + i;
                if (GameWrightSave.Defeated.Contains(id)) continue;
                var go = prefab != null ? Instantiate(prefab, points[i], Quaternion.identity) : Placeholder(points[i]);
                go.name = actorId + "_" + (i + 1);
                var tag = go.AddComponent<GameWrightSpawned>();
                tag.spawner = this; tag.spawnId = id;
                if (behaviour == "patrol" && go.GetComponent<NavMeshAgent>() != null && points.Count > 1)
                    go.AddComponent<GameWrightPatrol>().points = new List<Vector3>(points);
                alive.Add(go);
            }
        }

        GameObject Placeholder(Vector3 p)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            go.transform.position = p + Vector3.up;
            var r = go.GetComponent<Renderer>();
            if (r != null) r.material.color = role == "boss" ? new Color(.8f, .1f, .1f) : role == "enemy" ? new Color(.85f, .35f, .2f) : new Color(.4f, .7f, .4f);
            var agent = go.AddComponent<NavMeshAgent>();
            agent.radius = .4f; agent.height = 1.9f; agent.baseOffset = 1f; agent.speed = 2f;
            return go;
        }

        internal void Report(GameWrightSpawned s)
        {
            alive.Remove(s.gameObject);
            GameWrightSave.Defeated.Add(s.spawnId);
            GameWrightEvents.Raise("actor." + actorId + ".defeated");
            Defeated?.Invoke(this);
        }
    }

    public class GameWrightSpawned : MonoBehaviour
    {
        public GameWrightSpawner spawner;
        public string spawnId;
        bool reported;

        public void Defeat() { if (!reported) { reported = true; spawner?.Report(this); } Destroy(gameObject); }
        void OnDestroy() { if (!reported && gameObject.scene.isLoaded && Application.isPlaying) { reported = true; spawner?.Report(this); } }
    }

    public class GameWrightPatrol : MonoBehaviour
    {
        public List<Vector3> points = new List<Vector3>();
        int next;
        NavMeshAgent agent;
        void Start() { agent = GetComponent<NavMeshAgent>(); }
        void Update()
        {
            if (agent == null || !agent.isOnNavMesh || points.Count == 0) return;
            if (!agent.pathPending && agent.remainingDistance < 0.5f) { agent.SetDestination(points[next]); next = (next + 1) % points.Count; }
        }
    }

    /// <summary>Follows the player on the NavMesh (companions).</summary>
    public class GameWrightFollow : MonoBehaviour
    {
        public float distance = 2.5f;
        NavMeshAgent agent;
        Transform player;
        void Start() { agent = GetComponent<NavMeshAgent>(); }
        void Update()
        {
            if (player == null) player = GameWrightPlayer.Find();
            if (player == null || agent == null || !agent.isOnNavMesh) return;
            if (Vector3.Distance(transform.position, player.position) > distance) agent.SetDestination(player.position);
            else agent.ResetPath();
        }
    }

    /// <summary>Saves when the player enters (and once per objective autosave the mission asks for).</summary>
    public class GameWrightCheckpoint : MonoBehaviour
    {
        public string checkpointId, room;
        void OnTriggerEnter(Collider other)
        {
            if (!GameWrightPlayer.Is(other)) return;
            GameWrightEvents.Raise("checkpoint.reached");
            GameWrightSave.Save(checkpointId);
        }
    }

    /// <summary>Entering the zone crossfades the level's music to this zone's clip.</summary>
    public class GameWrightMusicZone : MonoBehaviour
    {
        public string zone, room;
        public float crossfade = 2f;
        void OnTriggerEnter(Collider other)
        {
            if (GameWrightPlayer.Is(other)) GameWrightMusic.Play(zone, crossfade);
        }
    }

    /// <summary>Two AudioSources that crossfade between music zones. Clips are listed per zone name.</summary>
    public class GameWrightMusic : MonoBehaviour
    {
        [System.Serializable] public class Zone { public string name; public AudioClip clip; }
        public List<Zone> zones = new List<Zone>();
        public float volume = 0.6f;
        static GameWrightMusic instance;
        AudioSource a, b;
        float fade, fadeTime = 1f;
        public string Current { get; private set; }

        void Awake()
        {
            instance = this;
            a = gameObject.AddComponent<AudioSource>(); b = gameObject.AddComponent<AudioSource>();
            foreach (var s in new[] { a, b }) { s.loop = true; s.playOnAwake = false; s.spatialBlend = 0f; s.volume = 0f; }
        }

        public static void Play(string zone, float crossfade)
        {
            if (instance == null || zone == instance.Current) return;
            instance.Current = zone;
            GameWrightEvents.Raise("music." + zone);
            var clip = instance.zones.Find(z => z.name == zone)?.clip;
            var t = instance.a; instance.a = instance.b; instance.b = t;      // a = incoming
            instance.a.clip = clip;
            if (clip != null) instance.a.Play();
            instance.fade = 0f; instance.fadeTime = Mathf.Max(0.01f, crossfade);
        }

        void Update()
        {
            if (fade >= 1f) return;
            fade = Mathf.Min(1f, fade + Time.deltaTime / fadeTime);
            a.volume = volume * fade; b.volume = volume * (1f - fade);
            if (fade >= 1f) b.Stop();
        }
    }

    /// <summary>Plays a clip when an event is raised (the GDD's SFX list bound to runtime events).</summary>
    public class GameWrightSfxMap : MonoBehaviour
    {
        [System.Serializable] public class Binding { public string sfxId, eventName; public AudioClip clip; }
        public List<Binding> bindings = new List<Binding>();
        void OnEnable() { GameWrightEvents.Raised += OnEvent; }
        void OnDisable() { GameWrightEvents.Raised -= OnEvent; }
        void OnEvent(string e)
        {
            foreach (var b in bindings)
                if (b.clip != null && b.eventName == e)
                {
                    var at = GameWrightPlayer.Find();
                    AudioSource.PlayClipAtPoint(b.clip, at != null ? at.position : transform.position);
                }
        }
    }

    /// <summary>Plays a PlayableDirector (Timeline) when its trigger event is raised.</summary>
    public class GameWrightCutsceneHook : MonoBehaviour
    {
        public string cutsceneId, eventName;
        public UnityEngine.Playables.PlayableDirector director;
        void OnEnable() { GameWrightEvents.Raised += OnEvent; }
        void OnDisable() { GameWrightEvents.Raised -= OnEvent; }
        void OnEvent(string e)
        {
            if (e != eventName) return;
            GameWrightEvents.Raise("cutscene." + cutsceneId + ".play");
            if (director != null) director.Play();
        }
    }

    /// <summary>Minimal HUD (IMGUI, no packages): current objective, pickups, pause with save / load. Replace with the
    /// UI templates listed on this component when they exist.</summary>
    public class GameWrightHUD : MonoBehaviour
    {
        [System.Serializable] public class Screen { public string id, name, kind, template; public GameObject instance; }
        public List<Screen> screens = new List<Screen>();
        public bool paused;
        string flash; float flashUntil;

        void OnEnable() { GameWrightEvents.Raised += OnEvent; }
        void OnDisable() { GameWrightEvents.Raised -= OnEvent; }
        void OnEvent(string e)
        {
            if (e.EndsWith(".complete") || e == "door.unlocked" || e == "checkpoint.reached" || e == "door.locked")
            { flash = e == "door.locked" ? "Locked" : e.Replace('.', ' '); flashUntil = Time.unscaledTime + 2.5f; }
        }

        void Update()
        {
#if ENABLE_LEGACY_INPUT_MANAGER
            if (Input.GetKeyDown(KeyCode.Escape)) SetPaused(!paused);
#endif
        }

        public void SetPaused(bool p) { paused = p; Time.timeScale = p ? 0f : 1f; GameWrightEvents.Raise(p ? "game.paused" : "game.resumed"); }

        void OnGUI()
        {
            var m = GameWrightMission.Active;
            var text = m == null ? "" : m.complete ? "Mission complete" : m.Current != null ? m.Current.text +
                (m.Current.count > 1 ? " (" + m.Current.progress + "/" + m.Current.count + ")" : "") : "";
            if (text.Length > 0) GUI.Label(new Rect(20, 20, 600, 30), text);
            if (Time.unscaledTime < flashUntil) GUI.Label(new Rect(20, 50, 600, 30), flash);
            if (!paused) return;
            GUILayout.BeginArea(new Rect(UnityEngine.Screen.width / 2 - 100, UnityEngine.Screen.height / 2 - 70, 200, 140), GUI.skin.box);
            GUILayout.Label("Paused");
            if (GUILayout.Button("Resume")) SetPaused(false);
            if (GUILayout.Button("Save")) GameWrightSave.Save("menu");
            if (GUILayout.Button("Load")) { GameWrightSave.Load(); SetPaused(false); }
            GUILayout.EndArea();
        }
    }
}
