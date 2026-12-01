from shift.roster import require_member


def covered_desks(roster, exhibit):
    return tuple(desk.desk_id for desk in roster.desks if exhibit in desk.exhibits)


def covers_exhibit(roster, desk_id, exhibit):
    return exhibit in require_member(roster, desk_id).exhibits
