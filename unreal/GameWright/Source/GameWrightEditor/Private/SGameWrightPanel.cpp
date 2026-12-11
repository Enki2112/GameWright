#include "SGameWrightPanel.h"

#include "GameWrightPython.h"

#include "DesktopPlatformModule.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "IDesktopPlatform.h"
#include "Interfaces/IPluginManager.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/FileHelper.h"
#include "Misc/MessageDialog.h"
#include "Misc/Paths.h"
#include "Styling/AppStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SMultiLineEditableTextBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SExpandableArea.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

#define LOCTEXT_NAMESPACE "GameWright"

namespace
{
	const TCHAR* Section = TEXT("GameWright");
	const TCHAR* Stages[] = { TEXT("Read GDD"), TEXT("Systems"), TEXT("2D plan"), TEXT("Blockout"), TEXT("Dress"), TEXT("Wire"), TEXT("Validate") };

	FString LevelName(const FString& PlanPath)
	{
		return FPaths::GetCleanFilename(PlanPath).Replace(TEXT(".plan.json"), TEXT(""));
	}

	FString Sibling(const FString& PlanPath, const TCHAR* Suffix)
	{
		return PlanPath.LeftChop(FCString::Strlen(TEXT(".plan.json"))) + Suffix;
	}

	void OpenFile(const FString& Path)
	{
		FString Url = TEXT("file:///") + FPaths::ConvertRelativePathToFull(Path);
		Url.ReplaceInline(TEXT("\\"), TEXT("/"));
		Url.ReplaceInline(TEXT(" "), TEXT("%20"));
		FPlatformProcess::LaunchURL(*Url, nullptr, nullptr);
	}
}

void SGameWrightPanel::Construct(const FArguments& InArgs)
{
	if (!GConfig->GetString(Section, TEXT("OutputFolder"), Folder, GEditorPerProjectIni) || Folder.IsEmpty())
	{
		Folder = GameWrightPlans::DefaultFolder();
	}

	ChildSlot
	[
		SNew(SVerticalBox)
		+ SVerticalBox::Slot().AutoHeight()
		[
			SNew(SBorder).BorderImage(FAppStyle::GetBrush("ToolPanel.GroupBorder")).Padding(4)
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().AutoWidth().Padding(2, 0)
				[
					SNew(SButton)
					.Text_Lambda([this] { return FText::FromString(HasFolder() ? FPaths::GetCleanFilename(Folder) : TEXT("Choose output folder…")); })
					.ToolTipText_Lambda([this] { return FText::FromString(HasFolder() ? Folder : TEXT("Pick the folder written by python -m gamewright")); })
					.OnClicked_Lambda([this] { ChooseFolder(); return FReply::Handled(); })
				]
				+ SHorizontalBox::Slot().AutoWidth().Padding(2, 0)
				[
					SNew(SButton).Text(LOCTEXT("Reload", "Reload")).ToolTipText(LOCTEXT("ReloadTip", "Read the files again"))
					.OnClicked_Lambda([this] { Load(); return FReply::Handled(); })
				]
				+ SHorizontalBox::Slot().FillWidth(1.f)
				+ SHorizontalBox::Slot().AutoWidth().Padding(2, 0)
				[
					SNew(SButton).Text(LOCTEXT("Help", "?")).ToolTipText(LOCTEXT("HelpTip", "How GameWright works"))
					.OnClicked_Lambda([]
					{
						FMessageDialog::Open(EAppMsgType::Ok, LOCTEXT("HelpText",
							"Run the GameWright CLI on your GDD:\n  python -m gamewright GDD.md --out <Project>/GameWright --engine unreal\n\n"
							"Then pick that folder here and review the GDD lint and the suggested systems. Open each 2D plan and "
							"Approve it; nothing is built from a draft plan.\n"
							"Blockout: rooms, doors, stairs, NavMesh, lights and VFX. Preview shows it in 3D.\n"
							"Dress: python -m gamewright dress <folder> --catalog <dress_catalog.json>, then Dress.\n"
							"Wire: python -m gamewright wire <folder>, then Wire (mission, triggers, locks, spawners, music, SFX, HUD).\n"
							"Validate: python -m gamewright validate <folder>, then Validate, then Play in Editor to watch the playtest bot.\n\n"
							"Tools > GameWright has the same steps as menu entries."));
						return FReply::Handled();
					})
				]
			]
		]
		+ SVerticalBox::Slot().FillHeight(1.f)
		[
			SNew(SScrollBox)
			+ SScrollBox::Slot().Padding(6)
			[
				SAssignNew(Body, SVerticalBox)
			]
		]
	];
	Load();
}

bool SGameWrightPanel::HasFolder() const
{
	return !Folder.IsEmpty() && IFileManager::Get().DirectoryExists(*Folder);
}

void SGameWrightPanel::ChooseFolder()
{
	IDesktopPlatform* Desktop = FDesktopPlatformModule::Get();
	if (!Desktop)
	{
		return;
	}
	const void* Parent = FSlateApplication::Get().FindBestParentWindowHandleForDialogs(AsShared());
	FString Picked;
	if (Desktop->OpenDirectoryDialog(Parent, TEXT("GameWright output folder"), HasFolder() ? Folder : FPaths::ProjectDir(), Picked))
	{
		Folder = FPaths::ConvertRelativePathToFull(Picked);
		GConfig->SetString(Section, TEXT("OutputFolder"), *Folder, GEditorPerProjectIni);
		Load();
	}
}

void SGameWrightPanel::Load()
{
	LintMd.Reset();
	SystemsMd.Reset();
	Plans.Reset();
	Approved.Reset();
	bHasSpec = false;
	if (HasFolder())
	{
		bHasSpec = FPaths::FileExists(FPaths::Combine(Folder, TEXT("gamespec.json")));
		FFileHelper::LoadFileToString(LintMd, *FPaths::Combine(Folder, TEXT("gdd_lint.md")));
		FFileHelper::LoadFileToString(SystemsMd, *FPaths::Combine(Folder, TEXT("systems.md")));
		TArray<FString> Names;
		IFileManager::Get().FindFiles(Names, *FPaths::Combine(Folder, TEXT("*.plan.json")), true, false);
		Names.Sort();
		for (const FString& Name : Names)
		{
			const FString Path = FPaths::Combine(Folder, Name);
			FString Json;
			FFileHelper::LoadFileToString(Json, *Path);
			Plans.Add(Path);
			Approved.Add(Path, GameWrightPlans::IsApproved(Json));
		}
	}
	Rebuild();
}

int32 SGameWrightPanel::CurrentStage() const
{
	// The stage to do next (earlier ones show ticked), from the files the furthest approved plan has.
	if (!bHasSpec) return 0;
	if (Plans.Num() == 0) return 1;
	int32 Best = 2;
	for (const TPair<FString, bool>& P : Approved)
	{
		if (!P.Value) continue;
		int32 Stage = 3;
		FString Playtest;
		if (FFileHelper::LoadFileToString(Playtest, *Sibling(P.Key, TEXT(".playtest.json"))) && Playtest.Contains(TEXT("\"passed\": true"))) Stage = 7;
		else if (FPaths::FileExists(Sibling(P.Key, TEXT(".validate.json")))) Stage = 6;
		else if (FPaths::FileExists(Sibling(P.Key, TEXT(".wire.json")))) Stage = 5;
		else if (FPaths::FileExists(Sibling(P.Key, TEXT(".dress.json")))) Stage = 4;
		Best = FMath::Max(Best, Stage);
	}
	return Best;
}

bool SGameWrightPanel::ReadSection(const FString& Key, bool bDefault)
{
	bool bOpen = bDefault;
	GConfig->GetBool(Section, *(TEXT("Show") + Key), bOpen, GEditorPerProjectIni);
	return bOpen;
}

void SGameWrightPanel::WriteSection(const FString& Key, bool bOpen)
{
	GConfig->SetBool(Section, *(TEXT("Show") + Key), bOpen, GEditorPerProjectIni);
}

TSharedRef<SWidget> SGameWrightPanel::MakeStageLine() const
{
	TSharedRef<SHorizontalBox> Line = SNew(SHorizontalBox);
	const int32 Stage = CurrentStage();
	const int32 Count = UE_ARRAY_COUNT(Stages);
	for (int32 i = 0; i < Count; ++i)
	{
		const FString Label = (i < Stage ? TEXT("✓ ") : TEXT("")) + FString(Stages[i]);
		Line->AddSlot().AutoWidth().Padding(0, 0, 4, 0)
		[
			SNew(STextBlock).Text(FText::FromString(Label))
			.Font(i == Stage ? FAppStyle::GetFontStyle("SmallFontBold") : FAppStyle::GetFontStyle("SmallFont"))
			.ColorAndOpacity(i > Stage ? FSlateColor::UseSubduedForeground() : FSlateColor::UseForeground())
		];
		if (i < Count - 1)
		{
			Line->AddSlot().AutoWidth().Padding(0, 0, 4, 0)
			[
				SNew(STextBlock).Text(FText::FromString(TEXT("›"))).ColorAndOpacity(FSlateColor::UseSubduedForeground())
			];
		}
	}
	return Line;
}

TSharedRef<SWidget> SGameWrightPanel::MakeTextSection(const FText& Title, const FString& Text, const FString& Key, bool bOpenByDefault)
{
	return SNew(SExpandableArea)
		.AreaTitle(Title)
		.InitiallyCollapsed(!ReadSection(Key, bOpenByDefault))
		.OnAreaExpansionChanged_Lambda([Key](bool bOpen) { WriteSection(Key, bOpen); })
		.BodyContent()
		[
			SNew(SBox).MaxDesiredHeight(320.f)
			[
				SNew(SMultiLineEditableTextBox).Text(FText::FromString(Text)).IsReadOnly(true).AutoWrapText(true)
			]
		];
}

TSharedRef<SWidget> SGameWrightPanel::MakePlanRow(const FString& PlanPath)
{
	const bool bApproved = Approved.FindRef(PlanPath);
	const bool bHasBlockout = FPaths::FileExists(Sibling(PlanPath, TEXT(".blockout.json")));
	const bool bHasSvg = FPaths::FileExists(Sibling(PlanPath, TEXT(".plan.svg")));
	const bool bHasDress = FPaths::FileExists(Sibling(PlanPath, TEXT(".dress.json")));
	const bool bHasWire = FPaths::FileExists(Sibling(PlanPath, TEXT(".wire.json")));
	const bool bHasValidate = FPaths::FileExists(Sibling(PlanPath, TEXT(".validate.json")));
	// Two rows: the plan (name, status, Open, Approve), then its stages, so the tab stays usable when docked narrow.
	return SNew(SVerticalBox)
		+ SVerticalBox::Slot().AutoHeight()
		[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().FillWidth(1.f).VAlign(VAlign_Center)
		[
			SNew(STextBlock).Text(FText::FromString(LevelName(PlanPath))).ToolTipText(FText::FromString(PlanPath))
		]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(6, 0)
		[
			SNew(STextBlock).Text(bApproved ? LOCTEXT("Approved", "Approved") : LOCTEXT("Draft", "Draft"))
			.Font(FAppStyle::GetFontStyle("SmallFont")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Open", "Open")).IsEnabled(bHasSvg)
			.ToolTipText(LOCTEXT("OpenTip", "Open the top-down plan in your browser"))
			.OnClicked_Lambda([PlanPath] { OpenFile(Sibling(PlanPath, TEXT(".plan.svg"))); return FReply::Handled(); })
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Approve", "Approve")).IsEnabled(!bApproved)
			.ToolTipText(LOCTEXT("ApproveTip", "Mark this 2D plan approved so the blockout may use it"))
			.OnClicked_Lambda([this, PlanPath] { Approve(PlanPath); return FReply::Handled(); })
		]
		]
		+ SVerticalBox::Slot().AutoHeight().Padding(16, 2, 0, 4)
		[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Blockout", "Blockout")).IsEnabled(bApproved)
			.ToolTipText(LOCTEXT("BlockoutTip", "Build rooms, walls with door openings, corridors, stairs, props, NavMesh, lights and VFX "
				"from the approved plan into the open level (one undo removes it)"))
			.OnClicked_Lambda([PlanPath]
			{
				GameWrightPython::Run(TEXT("import gamewright_blockout as g; g.build(") + GameWrightPython::Literal(PlanPath) + TEXT(")"));
				return FReply::Handled();
			})
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Preview", "Preview")).IsEnabled(bHasBlockout)
			.ToolTipText(LOCTEXT("PreviewTip", "Look at this level's blockout.json in 3D in your browser (walls, doors, stairs, "
				"NavMesh links, lights, VFX, props). Changes nothing in the level."))
			.OnClicked_Lambda([PlanPath]
			{
				GameWrightPython::Run(TEXT("import gamewright_preview as g; g.preview(plan=") + GameWrightPython::Literal(PlanPath) + TEXT(")"));
				return FReply::Handled();
			})
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("LevelForge", "LevelForge"))
			.OnClicked_Lambda([]
			{
				const auto Plugin = IPluginManager::Get().FindPlugin(TEXT("GameWright"));
				if (Plugin.IsValid())
					FPlatformProcess::LaunchFileInDefaultExternalApplication(*FPaths::ConvertRelativePathToFull(
						Plugin->GetBaseDir() / TEXT("Resources/LevelForge/LevelForge.html")));
				return FReply::Handled();
			})
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Dress", "Dress")).IsEnabled(bApproved && bHasDress)
			.ToolTipText(LOCTEXT("DressTip", "Place the tagged assets from <level>.dress.json (python -m gamewright dress) over the "
				"blockout; boxes with no asset stay. One undo removes it."))
			.OnClicked_Lambda([PlanPath]
			{
				GameWrightPython::Run(TEXT("import gamewright_dress as g; g.build(") + GameWrightPython::Literal(PlanPath) + TEXT(")"));
				return FReply::Handled();
			})
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Wire", "Wire")).IsEnabled(bApproved && bHasWire)
			.ToolTipText(LOCTEXT("WireTip", "Place the mission, triggers, locked doors, spawners, pickups, checkpoints, music zones, "
				"SFX map, HUD and cutscene hooks from <level>.wire.json (python -m gamewright wire). One undo removes it."))
			.OnClicked_Lambda([PlanPath]
			{
				GameWrightPython::Run(TEXT("import gamewright_wire as g; g.build(") + GameWrightPython::Literal(PlanPath) + TEXT(")"));
				return FReply::Handled();
			})
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(1, 0)
		[
			SNew(SButton).Text(LOCTEXT("Validate", "Validate")).IsEnabled(bApproved && bHasValidate)
			.ToolTipText(LOCTEXT("ValidateTip", "Show <level>.validate.json's findings (python -m gamewright validate), walk its route on "
				"the NavMesh and place a playtest bot. Play in Editor to watch it run the mission; it writes <level>.playtest.json."))
			.OnClicked_Lambda([PlanPath]
			{
				GameWrightPython::Run(TEXT("import gamewright_validate as g; g.build(") + GameWrightPython::Literal(PlanPath) + TEXT(")"));
				return FReply::Handled();
			})
		]
		];
}

TSharedRef<SWidget> SGameWrightPanel::MakePlans()
{
	TSharedRef<SVerticalBox> Rows = SNew(SVerticalBox);
	if (Plans.Num() == 0)
	{
		Rows->AddSlot().AutoHeight().Padding(2)
		[
			SNew(STextBlock).Text(LOCTEXT("NoPlans", "No plans in this folder yet.")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
		];
	}
	for (const FString& Plan : Plans)
	{
		Rows->AddSlot().AutoHeight().Padding(0, 2) [ MakePlanRow(Plan) ];
	}
	Rows->AddSlot().AutoHeight().Padding(0, 6, 0, 0)
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth()
		[
			SNew(SButton).Text(LOCTEXT("CheckNav", "Check NavMesh"))
			.ToolTipText(LOCTEXT("CheckNavTip", "Find a path from each level's start room to every room on the built NavMesh "
				"and list the rooms the player cannot reach"))
			.OnClicked_Lambda([this]
			{
				GameWrightPython::Run(TEXT("import gamewright_blockout as g; g.check_navigation(") + GameWrightPython::Literal(Folder) + TEXT(")"));
				return FReply::Handled();
			})
		]
	];
	return SNew(SExpandableArea)
		.AreaTitle(FText::Format(LOCTEXT("Plans", "2D plans ({0})"), Plans.Num()))
		.InitiallyCollapsed(!ReadSection(TEXT("Plans"), true))
		.OnAreaExpansionChanged_Lambda([](bool bOpen) { WriteSection(TEXT("Plans"), bOpen); })
		.BodyContent() [ Rows ];
}

TSharedRef<SWidget> SGameWrightPanel::MakePublish()
{
	auto PackageFirst = MakeShared<bool>(true);
	GConfig->GetBool(Section, TEXT("PackageFirst"), *PackageFirst, GEditorPerProjectIni);
	const FString ConfigPath = FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectDir(), TEXT("publish.json")));
	const bool bReady = FPaths::FileExists(ConfigPath);
	auto Py = [](const FString& Call)
	{
		GameWrightPython::Run(TEXT("import gamewright_publish as p; ") + Call);
		return FReply::Handled();
	};
	return SNew(SExpandableArea)
		.AreaTitle(LOCTEXT("Publish", "Publish (Steam, itch.io, Epic)"))
		.InitiallyCollapsed(!ReadSection(TEXT("Publish"), false))
		.OnAreaExpansionChanged_Lambda([](bool bOpen) { WriteSection(TEXT("Publish"), bOpen); })
		.BodyContent()
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().FillWidth(1.f).VAlign(VAlign_Center)
				[
					SNew(STextBlock).Text(FText::FromString(TEXT("Config: publish.json"))).ToolTipText(FText::FromString(ConfigPath))
				]
				+ SHorizontalBox::Slot().AutoWidth()
				[
					SNew(SButton).Text(bReady ? LOCTEXT("Show", "Show") : LOCTEXT("Create", "Create"))
					.ToolTipText(LOCTEXT("CreateTip", "Create <Project>/publish.json (stores, app ids, build folders) or show it"))
					.OnClicked_Lambda([this, Py] { Py(TEXT("p.create_config()")); Load(); return FReply::Handled(); })
				]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(SCheckBox).IsChecked(*PackageFirst ? ECheckBoxState::Checked : ECheckBoxState::Unchecked)
				.OnCheckStateChanged_Lambda([PackageFirst](ECheckBoxState S)
				{
					*PackageFirst = S == ECheckBoxState::Checked;
					GConfig->SetBool(Section, TEXT("PackageFirst"), *PackageFirst, GEditorPerProjectIni);
				})
				[
					SNew(STextBlock).Text(LOCTEXT("PackageFirst", "Package (Shipping) before publishing"))
				]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(SHorizontalBox).IsEnabled(bReady)
				+ SHorizontalBox::Slot().AutoWidth().Padding(0, 0, 2, 0)
				[
					SNew(SButton).Text(LOCTEXT("Check", "Check"))
					.ToolTipText(LOCTEXT("CheckTip", "Check the packaged build and show what would be uploaded. Uploads nothing."))
					.OnClicked_Lambda([Py] { return Py(TEXT("p.check()")); })
				]
				+ SHorizontalBox::Slot().AutoWidth().Padding(0, 0, 2, 0)
				[
					SNew(SButton).Text(LOCTEXT("PublishTest", "Publish to test"))
					.ToolTipText(LOCTEXT("PublishTestTip", "Package (optional), check, and upload to the test destinations: "
						"Steam beta branch, itch.io test project, Epic (not labelled)"))
					.OnClicked_Lambda([Py, PackageFirst] { return Py(FString::Printf(TEXT("p.publish_test(package=%s)"), *PackageFirst ? TEXT("True") : TEXT("False"))); })
				]
				+ SHorizontalBox::Slot().AutoWidth()
				[
					SNew(SButton).Text(LOCTEXT("GoLive", "Go live…"))
					.ToolTipText(LOCTEXT("GoLiveTip", "Upload to the live destinations after you confirm"))
					.OnClicked_Lambda([Py, PackageFirst] { return Py(FString::Printf(TEXT("p.publish_live(package=%s)"), *PackageFirst ? TEXT("True") : TEXT("False"))); })
				]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(STextBlock).AutoWrapText(true).Font(FAppStyle::GetFontStyle("SmallFont")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
				.Text(bReady ? LOCTEXT("PublishLog", "Progress and results appear in the Output Log (filter: GameWright).")
					: LOCTEXT("PublishFirst", "Create publish.json and fill in your store ids first."))
			]
		];
}

void SGameWrightPanel::Approve(const FString& PlanPath)
{
	FString Json;
	if (!FFileHelper::LoadFileToString(Json, *PlanPath) || !GameWrightPlans::SetApproved(Json, true))
	{
		FMessageDialog::Open(EAppMsgType::Ok, FText::Format(LOCTEXT("NoApprovedField",
			"{0} has no \"approved\" field. Re-run the GameWright CLI to regenerate it."), FText::FromString(FPaths::GetCleanFilename(PlanPath))));
	}
	else
	{
		FFileHelper::SaveStringToFile(Json, *PlanPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}
	Load();
}

void SGameWrightPanel::Rebuild()
{
	if (!Body.IsValid())
	{
		return;
	}
	Body->ClearChildren();
	Body->AddSlot().AutoHeight().Padding(0, 0, 0, 8) [ MakeStageLine() ];
	if (!HasFolder())
	{
		Body->AddSlot().AutoHeight().Padding(0, 4)
		[
			SNew(STextBlock).AutoWrapText(true)
			.Text(LOCTEXT("NoFolder", "Run the GameWright CLI on your GDD with --out <Project>/GameWright, then choose its output folder."))
		];
		Body->AddSlot().AutoHeight().HAlign(HAlign_Left).Padding(0, 4)
		[
			SNew(SButton).Text(LOCTEXT("Choose", "Choose output folder…")).OnClicked_Lambda([this] { ChooseFolder(); return FReply::Handled(); })
		];
		Body->AddSlot().AutoHeight().Padding(0, 8) [ MakePublish() ];   // publishing works for any finished game
		return;
	}
	if (!LintMd.IsEmpty())
	{
		Body->AddSlot().AutoHeight().Padding(0, 2) [ MakeTextSection(LOCTEXT("Lint", "GDD lint"), LintMd, TEXT("Lint"), false) ];
	}
	if (!SystemsMd.IsEmpty())
	{
		Body->AddSlot().AutoHeight().Padding(0, 2) [ MakeTextSection(LOCTEXT("Systems", "Systems: installed and suggested"), SystemsMd, TEXT("Systems"), true) ];
	}
	Body->AddSlot().AutoHeight().Padding(0, 2) [ MakePlans() ];
	Body->AddSlot().AutoHeight().Padding(0, 2) [ MakePublish() ];
}

#undef LOCTEXT_NAMESPACE
