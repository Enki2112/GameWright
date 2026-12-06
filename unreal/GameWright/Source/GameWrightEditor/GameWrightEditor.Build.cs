using UnrealBuildTool;

// Editor-only module: the GameWright and Room Kit tabs. The building itself stays in the plugin's Python
// (Content/Python), which the tabs call through the Python Editor Script Plugin.
public class GameWrightEditor : ModuleRules
{
	public GameWrightEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"Core", "CoreUObject", "Engine", "Slate", "SlateCore", "InputCore", "UnrealEd", "ToolMenus", "Projects",
			"WorkspaceMenuStructure", "DesktopPlatform", "Json", "PythonScriptPlugin",
		});
	}
}
