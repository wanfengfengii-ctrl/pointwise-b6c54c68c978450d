from dataclasses import dataclass

from museum import Problem, text


@dataclass(frozen=True)
class DeskAssignment:
    desk_id: str
    exhibits: tuple[str, ...]


@dataclass(frozen=True)
class ShiftRoster:
    shift_id: str
    position: int
    desks: tuple[DeskAssignment, ...]

    def data(self):
        return {'shift_id': self.shift_id, 'position': self.position,
                'desks': {desk.desk_id: list(desk.exhibits) for desk in self.desks}}


def build_roster(shift_id, position, desks):
    text(shift_id, 'shift_id')
    if type(position) is not int or not 0 < position <= 2**63 - 1:
        raise Problem('invalid', 'position must be a positive SQLite integer')
    if not isinstance(desks, dict) or len(desks) != 2:
        raise Problem('invalid', 'a roster requires exactly two desk IDs')
    assignments = []
    for desk_id, exhibits in desks.items():
        text(desk_id, 'desk_id')
        if not isinstance(exhibits, list):
            raise Problem('invalid', 'desk coverage must be a list')
        names = {text(exhibit, 'exhibit') for exhibit in exhibits}
        assignments.append(DeskAssignment(desk_id, tuple(sorted(names))))
    assignments.sort(key=lambda assignment: assignment.desk_id)
    return ShiftRoster(shift_id, position, tuple(assignments))


def require_member(roster, desk_id):
    text(desk_id, 'desk_id')
    for desk in roster.desks:
        if desk.desk_id == desk_id:
            return desk
    raise Problem('not_found', 'desk is outside the shift roster')
