from museum import write
from shift.roster import build_roster


DEFAULT_SHIFT_SEEDS = (
    build_roster('S01', 10, {'A': ['力学', '互动'], 'B': ['光学', '互动']}),
    build_roster('S02', 20, {'A': ['力学', '互动'], 'B': ['光学', '互动']}),
)


def initialize_shift_seeds(store):
    with write(store.db):
        return store.fill_missing_seeds(DEFAULT_SHIFT_SEEDS)
