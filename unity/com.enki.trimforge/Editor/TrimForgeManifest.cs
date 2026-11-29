using System;
using System.IO;
using UnityEngine;

namespace Enki.TrimForge.Editor
{
    /// <summary>Mirror of the <Asset>.trimforge.json written by TrimForge (core/engine_send.py).</summary>
    [Serializable]
    public class TrimForgeManifest
    {
        public string asset;
        public string sent;
        public string tool;
        public string engine;
        public string preset;
        public string normal_format = "OpenGL";
        public float texel_density_px_per_m;
        public float[] dims_cm;
        public string[] files;
        public string[] parts;
        public string reference;
        public string collider = "auto"; // auto | box | convex | mesh | none

        public static TrimForgeManifest FindFor(string assetPath)
        {
            // Meshes/SM_X.fbx -> ../X.trimforge.json ; Textures/T_X_BC.png -> ../X.trimforge.json
            var dir = Path.GetDirectoryName(assetPath);
            for (int i = 0; i < 2 && !string.IsNullOrEmpty(dir); i++)
            {
                foreach (var f in Directory.GetFiles(dir, "*.trimforge.json"))
                {
                    try { return JsonUtility.FromJson<TrimForgeManifest>(File.ReadAllText(f)); }
                    catch (Exception e) { Debug.LogWarning("[TrimForge] Bad manifest " + f + ": " + e.Message); }
                }
                dir = Path.GetDirectoryName(dir);
            }
            return null;
        }
    }
}
