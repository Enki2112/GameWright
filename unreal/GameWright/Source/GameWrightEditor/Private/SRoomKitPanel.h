#pragma once

#include "CoreMinimal.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/SCompoundWidget.h"

/**
 * Window > GameWright Room Kit (and Tools > GameWright): one parametric blockout piece (room with doors, corridor,
 * stair flight, arena with pillars) built where the level viewport is looking. The Unreal counterpart of the Unity
 * Room Kit window, with the same settings and ranges; gamewright_roomkit.py does the building.
 */
class SRoomKitPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SRoomKitPanel) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

private:
	enum class EPiece : uint8 { Room, Corridor, Stairs, Arena };
	enum class EShape : uint8 { Straight, Left, Right };

	TSharedRef<SWidget> PieceButton(EPiece Value, const FText& Label);
	TSharedRef<SWidget> ShapeButton(EShape Value, const FText& Label);
	TSharedRef<SWidget> FloatRow(const FText& Label, float* Value, float Min, float Max, EPiece Only);
	TSharedRef<SWidget> IntRow(const FText& Label, int32* Value, int32 Min, int32 Max, EPiece Only);
	EVisibility ShowFor(EPiece Only) const { return Piece == Only ? EVisibility::Visible : EVisibility::Collapsed; }
	FText StairSummary() const;
	FString PieceName() const;
	FString ParamsJson() const;
	void Build();

	EPiece Piece = EPiece::Room;
	float W = 10.f, D = 8.f, H = 3.4f, DoorW = 1.2f, DoorH = 2.2f;
	int32 DN = 1, DS = 1, DE = 0, DW = 0;
	float CorLen = 8.f, CorW = 2.4f, CorH = 3.f, AfterTurn = 6.f;
	EShape Shape = EShape::Straight;
	int32 Storeys = 1;
	float StairW = 1.2f;
	bool bSwitchback = false;
	float ArenaSize = 24.f, ArenaH = 8.f;
	int32 ArenaDoors = 1, Pillars = 3;
	bool bSnap = true;
};
