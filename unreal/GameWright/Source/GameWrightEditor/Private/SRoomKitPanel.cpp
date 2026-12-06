#include "SRoomKitPanel.h"

#include "GameWrightPython.h"

#include "Styling/AppStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SSpinBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SUniformGridPanel.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

#define LOCTEXT_NAMESPACE "GameWrightRoomKit"

namespace
{
	constexpr float RiserMax = 0.18f;
	constexpr float Tread = 0.28f;
	constexpr float Storey = 3.6f;
}

void SRoomKitPanel::Construct(const FArguments& InArgs)
{
	ChildSlot
	[
		SNew(SScrollBox)
		+ SScrollBox::Slot().Padding(8)
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 8)
			[
				SNew(SBorder).BorderImage(FAppStyle::GetBrush("ToolPanel.GroupBorder")).Padding(6)
				[
					SNew(STextBlock).AutoWrapText(true).Font(FAppStyle::GetFontStyle("SmallFont"))
					.Text(LOCTEXT("Sketch", "Sketch pieces skip the 2D plan and approval. For whole levels, add a GDD template "
						"(web planner, or python -m gamewright template) and build from the approved plan."))
				]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 8)
			[
				SNew(SUniformGridPanel).SlotPadding(2)
				+ SUniformGridPanel::Slot(0, 0) [ PieceButton(EPiece::Room, LOCTEXT("Room", "Room")) ]
				+ SUniformGridPanel::Slot(1, 0) [ PieceButton(EPiece::Corridor, LOCTEXT("Corridor", "Corridor")) ]
				+ SUniformGridPanel::Slot(2, 0) [ PieceButton(EPiece::Stairs, LOCTEXT("Stairs", "Stairs")) ]
				+ SUniformGridPanel::Slot(3, 0) [ PieceButton(EPiece::Arena, LOCTEXT("Arena", "Arena")) ]
			]

			// Room
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("Width", "Width (m)"), &W, 2.5f, 40.f, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("Depth", "Depth (m)"), &D, 2.5f, 40.f, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("Height", "Height (m)"), &H, 2.4f, 12.f, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("DoorsN", "Doors north"), &DN, 0, 3, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("DoorsS", "Doors south"), &DS, 0, 3, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("DoorsE", "Doors east"), &DE, 0, 3, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("DoorsW", "Doors west"), &DW, 0, 3, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("DoorW", "Door width (m)"), &DoorW, 0.9f, 4.f, EPiece::Room) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("DoorH", "Door height (m)"), &DoorH, 2.f, 4.f, EPiece::Room) ]

			// Corridor
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("Length", "Length (m)"), &CorLen, 1.f, 40.f, EPiece::Corridor) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("CorW", "Width (m)"), &CorW, 1.f, 6.f, EPiece::Corridor) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("CorH", "Height (m)"), &CorH, 2.4f, 6.f, EPiece::Corridor) ]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(SHorizontalBox).Visibility_Lambda([this] { return ShowFor(EPiece::Corridor); })
				+ SHorizontalBox::Slot().FillWidth(0.45f).VAlign(VAlign_Center) [ SNew(STextBlock).Text(LOCTEXT("Shape", "Shape")) ]
				+ SHorizontalBox::Slot().FillWidth(0.55f)
				[
					SNew(SUniformGridPanel).SlotPadding(1)
					+ SUniformGridPanel::Slot(0, 0) [ ShapeButton(EShape::Straight, LOCTEXT("Straight", "Straight")) ]
					+ SUniformGridPanel::Slot(1, 0) [ ShapeButton(EShape::Left, LOCTEXT("Left", "Turn left")) ]
					+ SUniformGridPanel::Slot(2, 0) [ ShapeButton(EShape::Right, LOCTEXT("Right", "Turn right")) ]
				]
			]
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SBox).Visibility_Lambda([this] { return Piece == EPiece::Corridor && Shape != EShape::Straight ? EVisibility::Visible : EVisibility::Collapsed; })
				[
					FloatRow(LOCTEXT("After", "After the turn (m)"), &AfterTurn, 1.f, 40.f, EPiece::Corridor)
				]
			]

			// Stairs
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("Storeys", "Storeys (3.6 m each)"), &Storeys, 1, 3, EPiece::Stairs) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("StairW", "Width (m)"), &StairW, 0.9f, 4.f, EPiece::Stairs) ]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(SCheckBox).Visibility_Lambda([this] { return ShowFor(EPiece::Stairs); })
				.ToolTipText(LOCTEXT("SwitchbackTip", "Two half flights with a half landing; for short stairwells"))
				.IsChecked_Lambda([this] { return bSwitchback ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
				.OnCheckStateChanged_Lambda([this](ECheckBoxState S) { bSwitchback = S == ECheckBoxState::Checked; })
				[ SNew(STextBlock).Text(LOCTEXT("Switchback", "Switchback")) ]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(STextBlock).Visibility_Lambda([this] { return ShowFor(EPiece::Stairs); })
				.Font(FAppStyle::GetFontStyle("SmallFont")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
				.Text_Lambda([this] { return StairSummary(); })
			]

			// Arena
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("Size", "Size (m)"), &ArenaSize, 12.f, 60.f, EPiece::Arena) ]
			+ SVerticalBox::Slot().AutoHeight() [ FloatRow(LOCTEXT("ArenaH", "Height (m)"), &ArenaH, 4.f, 20.f, EPiece::Arena) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("ArenaDoors", "Doors per side"), &ArenaDoors, 0, 3, EPiece::Arena) ]
			+ SVerticalBox::Slot().AutoHeight() [ IntRow(LOCTEXT("Pillars", "Pillars per row"), &Pillars, 0, 5, EPiece::Arena) ]

			+ SVerticalBox::Slot().AutoHeight().Padding(0, 10, 0, 2)
			[
				SNew(SCheckBox)
				.IsChecked_Lambda([this] { return bSnap ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
				.OnCheckStateChanged_Lambda([this](ECheckBoxState S) { bSnap = S == ECheckBoxState::Checked; })
				[ SNew(STextBlock).Text(LOCTEXT("Snap", "Snap to 1 m grid")) ]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2)
			[
				SNew(STextBlock).AutoWrapText(true).Font(FAppStyle::GetFontStyle("SmallFont")).ColorAndOpacity(FSlateColor::UseSubduedForeground())
				.Text(LOCTEXT("Where", "Builds as scaled cubes where the level viewport looks at the ground (or 10 m ahead), "
					"in World Outliner folder GameWright/RoomKit. One undo removes the piece."))
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 8)
			[
				SNew(SBox).HeightOverride(30.f)
				[
					SNew(SButton).HAlign(HAlign_Center).VAlign(VAlign_Center)
					.Text(LOCTEXT("Build", "Build in front of the viewport"))
					.OnClicked_Lambda([this] { Build(); return FReply::Handled(); })
				]
			]
		]
	];
}

TSharedRef<SWidget> SRoomKitPanel::PieceButton(EPiece Value, const FText& Label)
{
	return SNew(SCheckBox).Style(FAppStyle::Get(), "ToggleButtonCheckbox")
		.IsChecked_Lambda([this, Value] { return Piece == Value ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
		.OnCheckStateChanged_Lambda([this, Value](ECheckBoxState) { Piece = Value; })
		[
			SNew(SBox).HAlign(HAlign_Center).Padding(4, 3) [ SNew(STextBlock).Text(Label) ]
		];
}

TSharedRef<SWidget> SRoomKitPanel::ShapeButton(EShape Value, const FText& Label)
{
	return SNew(SCheckBox).Style(FAppStyle::Get(), "ToggleButtonCheckbox")
		.IsChecked_Lambda([this, Value] { return Shape == Value ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
		.OnCheckStateChanged_Lambda([this, Value](ECheckBoxState) { Shape = Value; })
		[
			SNew(SBox).HAlign(HAlign_Center).Padding(2, 2) [ SNew(STextBlock).Text(Label).Font(FAppStyle::GetFontStyle("SmallFont")) ]
		];
}

TSharedRef<SWidget> SRoomKitPanel::FloatRow(const FText& Label, float* Value, float Min, float Max, EPiece Only)
{
	return SNew(SHorizontalBox).Visibility_Lambda([this, Only] { return ShowFor(Only); })
		+ SHorizontalBox::Slot().FillWidth(0.45f).VAlign(VAlign_Center).Padding(0, 2) [ SNew(STextBlock).Text(Label) ]
		+ SHorizontalBox::Slot().FillWidth(0.55f).Padding(0, 2)
		[
			SNew(SSpinBox<float>).MinValue(Min).MaxValue(Max).MinSliderValue(Min).MaxSliderValue(Max).Delta(0.1f)
			.Value_Lambda([Value] { return *Value; })
			.OnValueChanged_Lambda([Value](float V) { *Value = V; })
			.OnValueCommitted_Lambda([Value](float V, ETextCommit::Type) { *Value = V; })
		];
}

TSharedRef<SWidget> SRoomKitPanel::IntRow(const FText& Label, int32* Value, int32 Min, int32 Max, EPiece Only)
{
	return SNew(SHorizontalBox).Visibility_Lambda([this, Only] { return ShowFor(Only); })
		+ SHorizontalBox::Slot().FillWidth(0.45f).VAlign(VAlign_Center).Padding(0, 2) [ SNew(STextBlock).Text(Label) ]
		+ SHorizontalBox::Slot().FillWidth(0.55f).Padding(0, 2)
		[
			SNew(SSpinBox<int32>).MinValue(Min).MaxValue(Max).MinSliderValue(Min).MaxSliderValue(Max).Delta(1)
			.Value_Lambda([Value] { return *Value; })
			.OnValueChanged_Lambda([Value](int32 V) { *Value = V; })
			.OnValueCommitted_Lambda([Value](int32 V, ETextCommit::Type) { *Value = V; })
		];
}

FText SRoomKitPanel::StairSummary() const
{
	const int32 Steps = FMath::CeilToInt(Storeys * Storey / RiserMax - 1e-4f);
	if (bSwitchback)
	{
		return FText::FromString(FString::Printf(TEXT("%d steps; footprint %.1f x %.1f m + 1.2 m landing"),
			Steps, 2.f * StairW, (Steps + 1) / 2 * Tread + StairW));
	}
	return FText::FromString(FString::Printf(TEXT("%d steps, %.1f m run + 1.2 m landing"), Steps, Steps * Tread));
}

FString SRoomKitPanel::PieceName() const
{
	switch (Piece)
	{
	case EPiece::Room: return TEXT("room");
	case EPiece::Corridor: return TEXT("corridor");
	case EPiece::Stairs: return TEXT("stairs");
	default: return TEXT("arena");
	}
}

FString SRoomKitPanel::ParamsJson() const
{
	switch (Piece)
	{
	case EPiece::Room:
		return FString::Printf(TEXT("{\"width\": %g, \"depth\": %g, \"height\": %g, \"doors_n\": %d, \"doors_s\": %d, \"doors_e\": %d, "
			"\"doors_w\": %d, \"door_w\": %g, \"door_h\": %g}"), W, D, H, DN, DS, DE, DW, DoorW, DoorH);
	case EPiece::Corridor:
		return FString::Printf(TEXT("{\"length\": %g, \"width\": %g, \"height\": %g, \"shape\": \"%s\", \"after_turn\": %g}"),
			CorLen, CorW, CorH, Shape == EShape::Straight ? TEXT("straight") : Shape == EShape::Left ? TEXT("left") : TEXT("right"), AfterTurn);
	case EPiece::Stairs:
		return FString::Printf(TEXT("{\"storeys\": %d, \"width\": %g, \"switchback\": %s}"), Storeys, StairW, bSwitchback ? TEXT("true") : TEXT("false"));
	default:
		return FString::Printf(TEXT("{\"size\": %g, \"height\": %g, \"doors\": %d, \"pillars\": %d}"), ArenaSize, ArenaH, ArenaDoors, Pillars);
	}
}

void SRoomKitPanel::Build()
{
	GameWrightPython::Run(FString::Printf(TEXT("import gamewright_roomkit as k; k.build(%s, %s, snap=%s)"),
		*GameWrightPython::Literal(PieceName()), *GameWrightPython::Literal(ParamsJson()), bSnap ? TEXT("True") : TEXT("False")));
}

#undef LOCTEXT_NAMESPACE
