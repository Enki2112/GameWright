#include "SGameWrightPanel.h"
#include "SRoomKitPanel.h"

#include "Brushes/SlateImageBrush.h"
#include "Framework/Application/SlateApplication.h"
#include "Framework/Docking/TabManager.h"
#include "Interfaces/IPluginManager.h"
#include "Modules/ModuleManager.h"
#include "Styling/SlateStyle.h"
#include "Styling/SlateStyleRegistry.h"
#include "ToolMenus.h"
#include "WorkspaceMenuStructure.h"
#include "WorkspaceMenuStructureModule.h"
#include "Widgets/Docking/SDockTab.h"

#define LOCTEXT_NAMESPACE "GameWright"

/**
 * GameWright editor tabs for Unreal: Window > GameWright and Window > GameWright Room Kit (also under Tools > GameWright,
 * next to the Python menu entries). The tabs collect settings and call the plugin's Python, which does the building.
 */
class FGameWrightEditorModule : public IModuleInterface
{
public:
	static inline const FName PanelTab = TEXT("GameWright");
	static inline const FName RoomKitTab = TEXT("GameWrightRoomKit");

	virtual void StartupModule() override
	{
		RegisterStyle();
		const TSharedRef<FWorkspaceItem> Group = WorkspaceMenu::GetMenuStructure().GetToolsCategory();
		FGlobalTabmanager::Get()->RegisterNomadTabSpawner(PanelTab, FOnSpawnTab::CreateLambda([](const FSpawnTabArgs&)
		{
			return SNew(SDockTab).TabRole(ETabRole::NomadTab) [ SNew(SGameWrightPanel) ];
		}))
		.SetDisplayName(LOCTEXT("PanelTab", "GameWright"))
		.SetTooltipText(LOCTEXT("PanelTabTip", "GDD lint, systems, 2D plans: approve, blockout, preview, dress, wire, validate with a playtest bot; publish"))
		.SetIcon(FSlateIcon(Style->GetStyleSetName(), "GameWright.Tab"))
		.SetGroup(Group);
		FGlobalTabmanager::Get()->RegisterNomadTabSpawner(RoomKitTab, FOnSpawnTab::CreateLambda([](const FSpawnTabArgs&)
		{
			return SNew(SDockTab).TabRole(ETabRole::NomadTab) [ SNew(SRoomKitPanel) ];
		}))
		.SetDisplayName(LOCTEXT("RoomKitTab", "GameWright Room Kit"))
		.SetTooltipText(LOCTEXT("RoomKitTabTip", "Build one blockout piece (room, corridor, stairs, arena) in front of the viewport"))
		.SetIcon(FSlateIcon(Style->GetStyleSetName(), "GameWright.Tab"))
		.SetGroup(Group);
		UToolMenus::RegisterStartupCallback(FSimpleMulticastDelegate::FDelegate::CreateRaw(this, &FGameWrightEditorModule::RegisterMenus));
	}

	virtual void ShutdownModule() override
	{
		UToolMenus::UnRegisterStartupCallback(this);
		UToolMenus::UnregisterOwner(this);
		if (FSlateApplication::IsInitialized())
		{
			FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(PanelTab);
			FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(RoomKitTab);
		}
		if (Style.IsValid())
		{
			FSlateStyleRegistry::UnRegisterSlateStyle(*Style);
			Style.Reset();
		}
	}

private:
	void RegisterStyle()
	{
		Style = MakeShared<FSlateStyleSet>(TEXT("GameWrightStyle"));
		const TSharedPtr<IPlugin> Plugin = IPluginManager::Get().FindPlugin(TEXT("GameWright"));
		if (Plugin.IsValid())
		{
			Style->SetContentRoot(Plugin->GetBaseDir() / TEXT("Resources"));
			Style->Set("GameWright.Tab", new FSlateImageBrush(Style->RootToContentDir(TEXT("Icon128"), TEXT(".png")), FVector2D(16.f, 16.f)));
		}
		FSlateStyleRegistry::RegisterSlateStyle(*Style);
	}

	void RegisterMenus()
	{
		FToolMenuOwnerScoped Owner(this);
		UToolMenu* Tools = UToolMenus::Get()->ExtendMenu("LevelEditor.MainMenu.Tools");
		FToolMenuSection& Section = Tools->FindOrAddSection("GameWright", LOCTEXT("Section", "GameWright"));
		Section.AddMenuEntry("GameWrightOpenPanel", LOCTEXT("OpenPanel", "GameWright window"),
			LOCTEXT("OpenPanelTip", "Lint, systems and 2D plans: approve, blockout, preview, dress, wire, validate; publish"),
			FSlateIcon(Style->GetStyleSetName(), "GameWright.Tab"),
			FUIAction(FExecuteAction::CreateLambda([] { FGlobalTabmanager::Get()->TryInvokeTab(PanelTab); })));
		Section.AddMenuEntry("GameWrightOpenRoomKit", LOCTEXT("OpenRoomKit", "GameWright Room Kit"),
			LOCTEXT("OpenRoomKitTip", "Build one blockout piece (room, corridor, stairs, arena) in front of the viewport"),
			FSlateIcon(Style->GetStyleSetName(), "GameWright.Tab"),
			FUIAction(FExecuteAction::CreateLambda([] { FGlobalTabmanager::Get()->TryInvokeTab(RoomKitTab); })));
	}

	TSharedPtr<FSlateStyleSet> Style;
};

IMPLEMENT_MODULE(FGameWrightEditorModule, GameWrightEditor)

#undef LOCTEXT_NAMESPACE
