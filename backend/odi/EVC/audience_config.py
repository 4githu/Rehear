"""Logical audience configuration; no Unity coordinates or client inputs added."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .schema import AudiencePlacement, AudienceRuntimeState, ClipPoolCatalog


def validate_audience_count(count: int) -> int:
    if type(count) is not int or not 1 <= count <= 50:
        raise ValueError("audience_count must be a strict integer from 1 to 50")
    return count


def resolve_audience_count(snapshot: dict | None) -> int:
    if snapshot is None:
        return 6
    if not isinstance(snapshot, dict):
        raise ValueError("template_snapshot must be an object")
    if "audience" not in snapshot:
        return 6
    audience = snapshot["audience"]
    if not isinstance(audience, dict):
        raise ValueError("snapshot audience must be an object")
    if "audience_count" not in audience:
        return 6
    return validate_audience_count(audience["audience_count"])


def validate_product_audience_count(count: int) -> int:
    if type(count) is not int or not 4 <= count <= 10:
        raise ValueError("발표 청중 규모는 4~10명의 정수여야 합니다.")
    return count


def resolve_product_audience_count(snapshot: dict | None) -> int:
    return validate_product_audience_count(resolve_audience_count(snapshot))


def validate_audience_placements(placements: list[AudiencePlacement], count: int) -> list[AudiencePlacement]:
    expected = {f"audience_{index:02d}" for index in range(1, count + 1)}
    actors = {item.agent_id: item for item in placements}
    seats = {item.physical_seat_id: item for item in placements}
    if len(placements) != count or set(actors) != expected or len(seats) != count:
        raise ValueError("Audience layout requires one unique physical seat per audience ID")
    seat_order = ("front_left", "middle_left", "rear_left", "rear_right", "middle_right", "front_right",
                  "extra_1_left", "extra_1_right", "extra_2_left", "extra_2_right")
    indices = (0, 1, 4, 5) if count == 4 else (0, 1, 2, 4, 5) if count == 5 else range(count)
    if set(seats) != {seat_order[index] for index in indices}:
        raise ValueError("Audience layout does not match the selected conference capacity")
    if any(item.seat_id not in (None, "", item.physical_seat_id) for item in placements):
        raise ValueError("Audience seat_id must match its physical row and side")
    codes = [item.actor_code for item in placements if item.actor_code]
    if len(codes) != len(set(codes)):
        raise ValueError("Duplicate audience character code")
    normalized = []
    for item in placements:
        partner_id = item.conversation_partner_id or None
        # Older Unity requests include only row and side. Its conference pair is the two rear seats.
        if all(other.conversation_partner_id is None for other in placements) and item.row == "rear":
            other = seats.get(f"rear_{'right' if item.seat == 'left' else 'left'}")
            partner_id = other.agent_id if other else None
        if partner_id:
            partner = actors.get(partner_id)
            if (not partner or partner.row != "rear" or item.row != "rear" or partner.seat == item.seat
                    or partner.conversation_partner_id not in (item.agent_id, None)):
                raise ValueError("Conversation partners must occupy opposite rear seats")
            if any(other.conversation_partner_id is not None for other in placements) and partner.conversation_partner_id != item.agent_id:
                raise ValueError("Conversation partners must be mutual")
        normalized.append(item.model_copy(update={"seat_id": item.physical_seat_id, "conversation_partner_id": partner_id}))
    return normalized


def build_audience_layout(count: int) -> tuple[tuple[str, str, str], ...]:
    """Contiguous balanced thirds, alternating left/right within each logical row.

    Six actors retain front 01/02, middle 03/04, rear 05/06. Larger rows
    reuse the existing seat categories; these are not unique physical seats.
    """
    validate_audience_count(count)
    rows = ("front", "middle", "rear")
    row_counts = [0, 0, 0]
    layout = []
    for index in range(count):
        row_index = index * 3 // count
        seat = "left" if row_counts[row_index] % 2 == 0 else "right"
        layout.append((f"audience_{index + 1:02d}", rows[row_index], seat))
        row_counts[row_index] += 1
    return tuple(layout)


def bind_audience_catalog(
    catalog: ClipPoolCatalog, audiences: list[AudienceRuntimeState],
) -> ClipPoolCatalog:
    """Bind ACT08's legacy 05/06 gate to this population's actual rear actors.

    Keep the on-disk catalog and the entire six-actor path unchanged. Rear
    adjacency/pair eligibility is checked separately by the reaction scheduler.
    """
    explicit_layout = any(a.profile.seat_id is not None for a in audiences)
    if len(audiences) == 6 and not explicit_layout:
        return catalog
    bound = catalog.model_copy(deep=True)
    rear_ids = sorted(a.agent_id for a in audiences if a.profile.row == "rear")
    paired_rear_ids = ({a.agent_id for a in audiences if a.profile.conversation_partner_id} if explicit_layout
                       else set(rear_ids[:len(rear_ids) - len(rear_ids) % 2]))
    for clip in bound.actions:
        if clip.behavior_id == "ACT_08":
            clip.scene_gate.allowed_agents = paired_rear_ids or None
            if not paired_rear_ids:
                # An empty row gate admits nobody, including an unpaired rear.
                clip.scene_gate.allowed_rows = set()
    return bound
