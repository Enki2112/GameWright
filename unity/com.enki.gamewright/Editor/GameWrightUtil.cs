using UnityEngine.Rendering;

namespace Enki.GameWright.Editor
{
    public static class GameWrightUtil
    {
        /// <summary>builtin | urp | hdrp | custom</summary>
        public static string Pipeline()
        {
            var rp = GraphicsSettings.currentRenderPipeline;
            if (rp == null) return "builtin";
            var t = rp.GetType().Name;
            return t.Contains("HD") ? "hdrp" : t.Contains("Universal") ? "urp" : "custom";
        }

        public static string LitShader()
        {
            var p = Pipeline();
            return p == "hdrp" ? "HDRP/Lit" : p == "urp" ? "Universal Render Pipeline/Lit" : "Standard";
        }
    }
}
