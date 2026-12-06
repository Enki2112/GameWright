#pragma once

#include "CoreMinimal.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/SCompoundWidget.h"

class SVerticalBox;

/**
 * Window > GameWright (and Tools > GameWright): the Unreal counterpart of the Unity GameWright window.
 * Pick the folder the GameWright CLI wrote (default <Project>/GameWright), read the GDD lint and the suggested systems,
 * open each 2D plan, approve it, build its blockout and preview it in 3D; publish from the same tab.
 */
class SGameWrightPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SGameWrightPanel) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

private:
	void Load();
	void Rebuild();
	void ChooseFolder();
	int32 CurrentStage() const;
	bool HasFolder() const;

	TSharedRef<SWidget> MakeStageLine() const;
	TSharedRef<SWidget> MakeTextSection(const FText& Title, const FString& Text, const FString& Key, bool bOpenByDefault);
	TSharedRef<SWidget> MakePlans();
	TSharedRef<SWidget> MakePlanRow(const FString& PlanPath);
	TSharedRef<SWidget> MakePublish();

	void Approve(const FString& PlanPath);
	static bool ReadSection(const FString& Key, bool bDefault);
	static void WriteSection(const FString& Key, bool bOpen);

	FString Folder;
	FString LintMd, SystemsMd;
	bool bHasSpec = false;
	TArray<FString> Plans;
	TMap<FString, bool> Approved;
	TSharedPtr<SVerticalBox> Body;
};
