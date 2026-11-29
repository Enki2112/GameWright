using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace Enki.TrimForge.Editor
{
    /// <summary>
    /// Applies TrimForge import rules to anything that arrives next to a *.trimforge.json manifest:
    /// models import at scale 1 with units converted, textures get the right type and colour space,
    /// and after import a material (for the active render pipeline), a collider and a prefab are created.
    /// </summary>
    public class TrimForgePostprocessor : AssetPostprocessor
    {
        static bool IsTrimForge(string path) => TrimForgeManifest.FindFor(path) != null;

        void OnPreprocessModel()
        {
            if (!IsTrimForge(assetPath)) return;
            var mi = (ModelImporter)assetImporter;
            mi.globalScale = 1f;
            mi.useFileScale = true;
            mi.bakeAxisConversion = true;
            mi.materialImportMode = ModelImporterMaterialImportMode.None; // materials are built from the textures below
            mi.importCameras = false;
            mi.importLights = false;
            mi.isReadable = false;
        }

        void OnPreprocessTexture()
        {
            if (!IsTrimForge(assetPath)) return;
            var ti = (TextureImporter)assetImporter;
            var n = Path.GetFileNameWithoutExtension(assetPath).ToUpperInvariant();
            if (n.EndsWith("_N") || n.Contains("NORMAL")) { ti.textureType = TextureImporterType.NormalMap; }
            else if (n.EndsWith("_ORM") || n.EndsWith("_ID") || n.EndsWith("_R") || n.EndsWith("_M") || n.EndsWith("_AO") || n.EndsWith("_H"))
            { ti.sRGBTexture = false; }
            ti.mipmapEnabled = true;
        }

        static void OnPostprocessAllAssets(string[] imported, string[] deleted, string[] moved, string[] movedFrom)
        {
            foreach (var path in imported.Where(p => p.EndsWith(".trimforge.json")))
                EditorApplication.delayCall += () => TrimForgeAssetBuilder.Build(path);
        }
    }

    public static class TrimForgeAssetBuilder
    {
        public static string Pipeline()
        {
            var rp = GraphicsSettings.currentRenderPipeline;
            if (rp == null) return "builtin";
            var t = rp.GetType().Name;
            return t.Contains("HD") ? "hdrp" : t.Contains("Universal") ? "urp" : "custom";
        }

        public static void Build(string manifestPath)
        {
            var m = JsonUtility.FromJson<TrimForgeManifest>(File.ReadAllText(manifestPath));
            var root = Path.GetDirectoryName(manifestPath).Replace("\\", "/");
            var mesh = AssetDatabase.FindAssets("t:Model", new[] { root }).Select(AssetDatabase.GUIDToAssetPath).FirstOrDefault();
            if (mesh == null) { Debug.LogWarning("[TrimForge] No model next to " + manifestPath); return; }
            Texture2D Tex(string suffix) => AssetDatabase.FindAssets("t:Texture2D", new[] { root })
                .Select(AssetDatabase.GUIDToAssetPath)
                .Where(p => Path.GetFileNameWithoutExtension(p).ToUpperInvariant().EndsWith(suffix))
                .Select(AssetDatabase.LoadAssetAtPath<Texture2D>).FirstOrDefault();

            var mat = CreateMaterial(m.asset, Tex("_BC"), Tex("_N"), Tex("_ORM"), root);
            var model = AssetDatabase.LoadAssetAtPath<GameObject>(mesh);
            var go = (GameObject)PrefabUtility.InstantiatePrefab(model);
            foreach (var r in go.GetComponentsInChildren<Renderer>()) r.sharedMaterial = mat;
            AddCollider(go, m.collider);
            var tag = go.AddComponent<TrimForgeAssetInfo>();
            tag.preset = m.preset; tag.dimsCm = m.dims_cm; tag.texelDensity = m.texel_density_px_per_m;
            var prefabPath = root + "/" + m.asset + ".prefab";
            PrefabUtility.SaveAsPrefabAsset(go, prefabPath);
            Object.DestroyImmediate(go);
            Debug.Log("[TrimForge] Built " + prefabPath + " (" + Pipeline() + ")");
        }

        static Material CreateMaterial(string name, Texture2D bc, Texture2D n, Texture2D orm, string folder)
        {
            var pipe = Pipeline();
            var shader = Shader.Find(pipe == "hdrp" ? "HDRP/Lit" : pipe == "urp" ? "Universal Render Pipeline/Lit" : "Standard");
            var mat = new Material(shader) { name = "M_" + name };
            if (bc) { mat.SetTexture(pipe == "builtin" ? "_MainTex" : "_BaseColorMap", bc); if (pipe == "urp") mat.SetTexture("_BaseMap", bc); }
            if (n) { mat.SetTexture(pipe == "hdrp" ? "_NormalMap" : "_BumpMap", n); mat.EnableKeyword("_NORMALMAP"); }
            if (orm)
            {
                // ORM (AO, Roughness, Metal) needs repacking for Unity's metallic/smoothness or HDRP mask map.
                // TrimForgeTextureTools.RepackORM writes the right map once and caches it next to the source.
                var packed = TrimForgeTextureTools.RepackORM(orm, pipe);
                if (pipe == "hdrp") { mat.SetTexture("_MaskMap", packed); mat.EnableKeyword("_MASKMAP"); }
                else { mat.SetTexture("_MetallicGlossMap", packed); mat.EnableKeyword("_METALLICSPECGLOSSMAP"); mat.EnableKeyword("_METALLICGLOSSMAP"); }
            }
            var path = folder + "/M_" + name + ".mat";
            AssetDatabase.CreateAsset(mat, AssetDatabase.GenerateUniqueAssetPath(path));
            return mat;
        }

        static void AddCollider(GameObject go, string kind)
        {
            if (kind == "none") return;
            var mf = go.GetComponentInChildren<MeshFilter>();
            if (kind == "box" || (kind == "auto" && mf == null)) { go.AddComponent<BoxCollider>(); return; }
            var mc = mf.gameObject.AddComponent<MeshCollider>();
            mc.sharedMesh = mf.sharedMesh;
            mc.convex = kind == "convex" || (kind == "auto" && mf.sharedMesh.vertexCount < 2000);
        }
    }

    public static class TrimForgeTextureTools
    {
        /// <summary>ORM -> Unity metallic (R=metal, A=smoothness) or HDRP mask (R=metal, G=AO, B=detail, A=smoothness).</summary>
        public static Texture2D RepackORM(Texture2D orm, string pipe)
        {
            var src = AssetDatabase.GetAssetPath(orm);
            var dst = src.Replace("_ORM", pipe == "hdrp" ? "_MASK" : "_MS");
            var existing = AssetDatabase.LoadAssetAtPath<Texture2D>(dst);
            if (existing) return existing;
            var ti = (TextureImporter)AssetImporter.GetAtPath(src);
            if (!ti.isReadable) { ti.isReadable = true; ti.SaveAndReimport(); }
            var px = orm.GetPixels();
            for (int i = 0; i < px.Length; i++)
            {
                var c = px[i]; // r = AO, g = roughness, b = metal
                px[i] = pipe == "hdrp" ? new Color(c.b, c.r, 0f, 1f - c.g) : new Color(c.b, c.b, c.b, 1f - c.g);
            }
            var outTex = new Texture2D(orm.width, orm.height, TextureFormat.RGBA32, true, true);
            outTex.SetPixels(px); outTex.Apply();
            File.WriteAllBytes(dst, outTex.EncodeToPNG());
            Object.DestroyImmediate(outTex);
            AssetDatabase.ImportAsset(dst);
            var di = (TextureImporter)AssetImporter.GetAtPath(dst);
            di.sRGBTexture = false; di.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(dst);
        }
    }
}
