using System;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace Enki.GameWright.Editor
{
    /// <summary>
    /// Blockout lighting and VFX from blockout.json "atmosphere" (gamewright/atmosphere.py decides where and in what mood):
    /// point lights per room and along corridors, a sun and flat ambient when the plan calls for them, and ParticleSystem
    /// effects (dust, embers, ground fog, wind dust, beacons, markers). No extra packages; Dress replaces them with final art.
    /// </summary>
    public static class AtmosphereBuilder
    {
        [Serializable] public class LightSpec { public string name, room, type; public float[] position, color; public float range, intensity; public bool shadows; }
        [Serializable] public class Sun { public float pitch, yaw, intensity; public float[] color; }
        [Serializable] public class Ambient { public float[] color; public string mood; }
        [Serializable] public class Vfx { public string name, kind, room, why; public float[] position, size; }
        [Serializable] public class Grade { public float exposure, saturation = 1, contrast = 1, vignette, bloom, grain, fog = 1; public float[] tint; public string mood; }
        [Serializable] public class PostVolume { public string name, room, mood; public float[] center, size; public float blend; public Grade settings; }
        [Serializable] public class Post { public Grade @global; public PostVolume[] volumes; }
        [Serializable] public class AudioZone { public string name, room, reverb, why, ambience, music; public float[] center, size; }
        [Serializable] public class Atmosphere { public LightSpec[] lights; public Sun sun; public Ambient ambient; public Vfx[] vfx; public Post post; public AudioZone[] audio; }

        static Vector3 ToUnity(float[] v) => new Vector3(v[0], v[2], -v[1]);
        static Vector3 ToUnitySize(float[] v) => new Vector3(v[0], v[2], v[1]);
        static Color Col(float[] c, float a = 1) => c != null && c.Length >= 3 ? new Color(c[0], c[1], c[2], a) : Color.white;

        /// <summary>Builds lights and effects under root; names maps room ids to room names. Returns a one-line summary.</summary>
        public static string Build(GameObject root, Atmosphere atm, IDictionary<string, string> names)
        {
            if (atm == null) return "no lighting data (re-run the GameWright CLI)";
            var pipe = GameWrightUtil.Pipeline();
            string Name(string id) => names != null && id != null && names.TryGetValue(id, out var n) ? n : id;

            var lighting = new GameObject("Lighting").transform;
            lighting.SetParent(root.transform, false);
            int lights = 0;
            foreach (var l in atm.lights ?? new LightSpec[0])
            {
                var go = new GameObject(Name(l.room) + " " + l.name);
                go.transform.SetParent(lighting, false);
                go.transform.position = ToUnity(l.position);
                var light = go.AddComponent<Light>();
                light.type = LightType.Point;
                light.range = l.range;
                light.color = Col(l.color);
                light.intensity = PointIntensity(l.intensity, pipe);
                light.shadows = l.shadows ? LightShadows.Soft : LightShadows.None;
                lights++;
            }
            bool sun = atm.sun != null && atm.sun.intensity > 0;
            if (sun)
            {
                var go = new GameObject("Sun");
                go.transform.SetParent(lighting, false);
                go.transform.rotation = Quaternion.Euler(-atm.sun.pitch, atm.sun.yaw, 0);
                var light = go.AddComponent<Light>();
                light.type = LightType.Directional;
                light.color = Col(atm.sun.color);
                light.intensity = pipe == "hdrp" ? 100000f * atm.sun.intensity : 1.1f * atm.sun.intensity;
                light.shadows = LightShadows.Soft;
            }
            string ambientNote = "";
            if (atm.ambient != null && atm.ambient.color != null && pipe != "hdrp")
            {
                RenderSettings.ambientMode = AmbientMode.Flat;
                RenderSettings.ambientLight = Col(atm.ambient.color);
                ambientNote = ", " + atm.ambient.mood + " ambient";
            }
            else if (pipe == "hdrp") ambientNote = "; HDRP: set sky and exposure in a Volume";

            var vfxRoot = new GameObject("VFX").transform;
            vfxRoot.SetParent(root.transform, false);
            var mat = ParticleMaterial(pipe);
            int effects = 0;
            foreach (var v in atm.vfx ?? new Vfx[0])
            {
                var go = new GameObject(Name(v.room) + " " + v.name);
                go.transform.SetParent(vfxRoot, false);
                go.transform.position = ToUnity(v.position);
                Particles(go, v.kind, ToUnitySize(v.size), mat);
                effects++;
            }
            Undo.RegisterCreatedObjectUndo(lighting.gameObject, "GameWright lighting");
            Undo.RegisterCreatedObjectUndo(vfxRoot.gameObject, "GameWright VFX");
            string post = BuildPost(root, atm.post, pipe, Name);
            string audio = BuildAudio(root, atm.audio, Name);
            return string.Format("{0} lights{1}{2}, {3} effects{4}; {5}; {6}", lights, sun ? " + sun" : "", ambientNote, effects,
                mat == null ? " (no particle material for this pipeline; assign one in Dress)" : "", post, audio);
        }

        // ------------------------------------------------------------------ post-process

        /// <summary>One local Volume per room (box trigger, blend distance) plus a global one, through reflection so the
        /// package compiles without URP/HDRP. Profiles are saved under Assets/GameWright/Volumes/&lt;level&gt;.</summary>
        static string BuildPost(GameObject root, Post post, string pipe, Func<string, string> name)
        {
            if (post == null || post.volumes == null) return "no post-process data";
            if (pipe != "urp" && pipe != "hdrp") return "post-process skipped (" + pipe + " pipeline has no Volume system)";
            var volumeType = FindType("UnityEngine.Rendering.Volume");
            var profileType = FindType("UnityEngine.Rendering.VolumeProfile");
            if (volumeType == null || profileType == null) return "post-process skipped (Volume types not found)";
            string ns = pipe == "urp" ? "UnityEngine.Rendering.Universal." : "UnityEngine.Rendering.HighDefinition.";
            string folder = "Assets/GameWright/Volumes/" + root.name;
            GameWrightUtil.EnsureFolder(folder);

            var parent = new GameObject("PostProcess").transform;
            parent.SetParent(root.transform, false);
            int made = 0;
            if (post.@global != null)
            {
                var go = new GameObject("Global (" + post.@global.mood + ")");
                go.transform.SetParent(parent, false);
                AddVolume(go, volumeType, Profile(profileType, ns, post.@global, folder + "/Global.asset"), true, 0, 0);
                ApplyFog(post.@global);
                made++;
            }
            foreach (var v in post.volumes)
            {
                var go = new GameObject(name(v.room) + " (" + v.mood + ")");
                go.transform.SetParent(parent, false);
                go.transform.position = ToUnity(v.center);
                var box = go.AddComponent<BoxCollider>();
                box.isTrigger = true;
                box.size = ToUnitySize(v.size);
                AddVolume(go, volumeType, Profile(profileType, ns, v.settings, folder + "/" + v.room + ".asset"), false, v.blend, 10);
                made++;
            }
            AssetDatabase.SaveAssets();
            Undo.RegisterCreatedObjectUndo(parent.gameObject, "GameWright post-process");
            return made + " post-process volumes";
        }

        static Type FindType(string fullName)
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                var t = asm.GetType(fullName, false);
                if (t != null) return t;
            }
            return null;
        }

        static void AddVolume(GameObject go, Type volumeType, ScriptableObject profile, bool global, float blend, float priority)
        {
            var vol = go.AddComponent(volumeType);
            Set(vol, "isGlobal", global);
            Set(vol, "blendDistance", blend);
            Set(vol, "priority", priority);
            Set(vol, "sharedProfile", profile);
        }

        static void Set(object o, string member, object value)
        {
            var t = o.GetType();
            var f = t.GetField(member);
            if (f != null) { f.SetValue(o, value); return; }
            var p = t.GetProperty(member);
            if (p != null && p.CanWrite) p.SetValue(o, value);
        }

        static ScriptableObject Profile(Type profileType, string ns, Grade g, string path)
        {
            AssetDatabase.DeleteAsset(path);
            var profile = ScriptableObject.CreateInstance(profileType);
            AssetDatabase.CreateAsset(profile, path);
            var add = profileType.GetMethod("Add", new[] { typeof(Type), typeof(bool) });
            void Component(string type, params (string field, object value)[] values)
            {
                var t = FindType(ns + type);
                if (t == null || add == null) return;
                var comp = add.Invoke(profile, new object[] { t, false }) as ScriptableObject;
                if (comp == null) return;
                comp.hideFlags = HideFlags.HideInInspector | HideFlags.HideInHierarchy;
                foreach (var (field, value) in values) Param(comp, field, value);
                AssetDatabase.AddObjectToAsset(comp, profile);
            }
            Component("ColorAdjustments", ("postExposure", g.exposure), ("saturation", (g.saturation - 1f) * 100f),
                      ("contrast", (g.contrast - 1f) * 100f), ("colorFilter", Col(g.tint)));
            Component("Vignette", ("intensity", g.vignette));
            Component("Bloom", ("intensity", g.bloom));
            Component("FilmGrain", ("intensity", g.grain));
            EditorUtility.SetDirty(profile);
            return profile;
        }

        /// <summary>Sets a VolumeParameter field's value and turns its override on.</summary>
        static void Param(object comp, string field, object value)
        {
            var f = comp.GetType().GetField(field);
            var param = f?.GetValue(comp);
            if (param == null) return;
            var pt = param.GetType();
            pt.GetProperty("value")?.SetValue(param, value);
            pt.GetProperty("overrideState")?.SetValue(param, true);
        }

        static void ApplyFog(Grade g)
        {
            if (g.fog <= 1f) return;                     // default fog is left to the scene
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogDensity = 0.01f * g.fog;
        }

        // ------------------------------------------------------------------ audio

        /// <summary>An AudioReverbZone per room and corridor segment, a box trigger the size of the room (Wire uses it for
        /// music crossfades), and a looping ambience bed when an AudioClip with the bed's name exists in the project.</summary>
        static string BuildAudio(GameObject root, AudioZone[] zones, Func<string, string> name)
        {
            if (zones == null || zones.Length == 0) return "no audio zones";
            var parent = new GameObject("Audio").transform;
            parent.SetParent(root.transform, false);
            var missing = new HashSet<string>();
            int beds = 0;
            foreach (var z in zones)
            {
                var go = new GameObject(name(z.room) + " (" + z.reverb + ")");
                go.transform.SetParent(parent, false);
                go.transform.position = ToUnity(z.center);
                var size = ToUnitySize(z.size);
                var box = go.AddComponent<BoxCollider>();
                box.isTrigger = true;
                box.size = size;
                var zone = go.AddComponent<AudioReverbZone>();
                zone.reverbPreset = Enum.TryParse<AudioReverbPreset>(z.reverb, out var preset) ? preset : AudioReverbPreset.Room;
                zone.minDistance = Mathf.Min(size.x, size.z) * 0.5f;
                zone.maxDistance = new Vector2(size.x, size.z).magnitude * 0.5f + 1f;
                var clip = string.IsNullOrEmpty(z.ambience) ? null : FindClip(z.ambience);
                if (clip == null) { if (!string.IsNullOrEmpty(z.ambience)) missing.Add(z.ambience); continue; }
                var src = go.AddComponent<AudioSource>();
                src.clip = clip;
                src.loop = true;
                src.playOnAwake = true;
                src.spatialBlend = 1f;
                src.rolloffMode = AudioRolloffMode.Linear;
                src.minDistance = zone.minDistance;
                src.maxDistance = zone.maxDistance;
                src.volume = 0.5f;
                beds++;
            }
            Undo.RegisterCreatedObjectUndo(parent.gameObject, "GameWright audio");
            return string.Format("{0} audio zones, {1} ambience beds{2}", zones.Length, beds,
                missing.Count > 0 ? " (no clip for " + string.Join(", ", missing) + ")" : "");
        }

        static AudioClip FindClip(string clipName)
        {
            foreach (var guid in AssetDatabase.FindAssets(clipName + " t:AudioClip"))
            {
                var path = AssetDatabase.GUIDToAssetPath(guid);
                if (System.IO.Path.GetFileNameWithoutExtension(path) == clipName) return AssetDatabase.LoadAssetAtPath<AudioClip>(path);
            }
            return null;
        }

        /// <summary>Relative intensity (1 = normal interior) to the pipeline's units.</summary>
        static float PointIntensity(float relative, string pipe) => pipe == "hdrp" ? 800f * relative : 1.6f * relative;

        static Material ParticleMaterial(string pipe)
        {
            Material m = null;
            if (pipe == "urp")
                m = AssetDatabase.LoadAssetAtPath<Material>("Packages/com.unity.render-pipelines.universal/Runtime/Materials/ParticlesUnlit.mat");
            else if (pipe == "builtin")
                m = AssetDatabase.GetBuiltinExtraResource<Material>("Default-Particle.mat");
            if (m == null)
            {
                var shader = Shader.Find(pipe == "urp" ? "Universal Render Pipeline/Particles/Unlit" : pipe == "hdrp" ? "HDRP/Unlit" : "Particles/Standard Unlit");
                if (shader != null) m = new Material(shader) { name = "M_Blockout_Particles" };
            }
            return m;
        }

        struct Preset { public float life, sizeMin, sizeMax, rate, vx, vy, noise; public Color color; }

        static Preset For(string kind, Vector3 size)
        {
            float volume = Mathf.Max(1f, size.x * size.y * size.z);
            if (kind.StartsWith("objective_marker")) kind = "objective_marker";
            switch (kind)
            {
                case "dust_motes": return new Preset { life = 10, sizeMin = .02f, sizeMax = .05f, rate = Mathf.Clamp(volume * .15f, 10, 80), vy = .02f, noise = .1f, color = new Color(1, 1, 1, .35f) };
                case "embers": return new Preset { life = 3, sizeMin = .03f, sizeMax = .07f, rate = Mathf.Clamp(volume * .05f, 10, 40), vy = .6f, noise = .3f, color = new Color(1, .55f, .15f, .9f) };
                case "ground_fog": return new Preset { life = 12, sizeMin = 2.5f, sizeMax = 4.5f, rate = Mathf.Clamp(volume * .02f, 4, 20), noise = .05f, color = new Color(.6f, .6f, .65f, .12f) };
                case "wind_dust": return new Preset { life = 4, sizeMin = .03f, sizeMax = .08f, rate = Mathf.Clamp(volume * .05f, 10, 60), vx = 2.5f, noise = .2f, color = new Color(.85f, .8f, .7f, .4f) };
                case "objective_beacon": return new Preset { life = 2.5f, sizeMin = .15f, sizeMax = .3f, rate = 30, vy = 2.2f, color = new Color(.3f, .9f, 1, .7f) };
                case "objective_marker": return new Preset { life = 2, sizeMin = .1f, sizeMax = .2f, rate = 15, vy = 1.2f, color = new Color(1, .6f, .2f, .8f) };
                case "checkpoint_glow": return new Preset { life = 2, sizeMin = .1f, sizeMax = .2f, rate = 15, vy = 1f, color = new Color(.4f, .7f, 1, .7f) };
                case "spawn_glow": return new Preset { life = 2, sizeMin = .08f, sizeMax = .16f, rate = 20, vy = .6f, color = new Color(.3f, 1, .5f, .7f) };
                case "sparkle": return new Preset { life = 1, sizeMin = .05f, sizeMax = .1f, rate = 8, vy = .2f, noise = .5f, color = new Color(1, .95f, .6f, 1) };
                default: return new Preset { life = 3, sizeMin = .05f, sizeMax = .1f, rate = 10, vy = .3f, color = new Color(1, 1, 1, .5f) };
            }
        }

        static void Particles(GameObject go, string kind, Vector3 size, Material mat)
        {
            var p = For(kind, size);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = true;
            main.prewarm = true;
            main.startLifetime = p.life;
            main.startSpeed = 0f;
            main.startSize = new ParticleSystem.MinMaxCurve(p.sizeMin, p.sizeMax);
            main.startColor = p.color;
            main.maxParticles = Mathf.CeilToInt(p.rate * p.life * 1.2f) + 10;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            var emission = ps.emission;
            emission.rateOverTime = p.rate;
            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = size;
            var vel = ps.velocityOverLifetime;                 // all three axes in the same curve mode, as Unity requires
            vel.enabled = p.vx != 0 || p.vy != 0;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(p.vx);
            vel.y = new ParticleSystem.MinMaxCurve(p.vy);
            vel.z = new ParticleSystem.MinMaxCurve(0f);
            var noise = ps.noise;
            noise.enabled = p.noise > 0;
            noise.strength = p.noise;
            var fade = ps.colorOverLifetime;
            fade.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0), new GradientColorKey(Color.white, 1) },
                      new[] { new GradientAlphaKey(0, 0), new GradientAlphaKey(1, .2f), new GradientAlphaKey(1, .8f), new GradientAlphaKey(0, 1) });
            fade.color = g;
            var renderer = go.GetComponent<ParticleSystemRenderer>();
            if (mat != null) renderer.sharedMaterial = mat;
            ps.Play();
        }
    }
}
