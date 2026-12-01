import unittest

from museum import Problem
from tests.support import Lab, emit


class TestOpening(unittest.TestCase):
    def test_repeat_seed_preserves_staff_changes(self):
        desks = {'B': ['光学', '互动'], 'A': ['声学', '互动', '力学']}
        with Lab(seed=False, open_default=False) as lab:
            original = lab.call('/open', shift_id='S01', position=10, desks=desks)
            with self.assertRaises(Problem) as absent:
                lab.call('/open', shift_id='S02')
            self.assertEqual(absent.exception.code, 'not_found')
            self.assertEqual(lab.call('/seed'), {'inserted': ['S02']})
            self.assertEqual(lab.call('/seed'), {'inserted': []})
            self.assertEqual(lab.call('/open', shift_id='S02')['roster']['position'], 20)
            lab.seed = True
            lab.restart_operations()
            self.assertEqual(lab.call('/open', shift_id='S01', position=10, desks=desks), original)
            with self.assertRaises(Problem) as conflict:
                lab.call('/open', shift_id='S01', desks={'A': ['力学'], 'B': ['光学']})
            self.assertEqual(conflict.exception.code, 'conflict')
            lab.register('SOUND', '声学', origin='B')
            lab.register('SHARED', '互动', origin='B')
            sound = lab.recommend('SOUND')
            shared = lab.recommend('SHARED')
            self.assertEqual(sound['loads'], {'A': 0})
            self.assertEqual(sound['desk_id'], 'A')
            self.assertEqual(shared['loads'], {'A': 0, 'B': 0})
            self.assertEqual(shared['desk_id'], 'A')
            emit('T1', {'staff_coverage': desks, 'seed_missing': 'S02'},
                 {'A': 0, 'B': 0}, shared['loads'], {'sound': 'A', 'shared': 'A'},
                 {'sound': sound['desk_id'], 'shared': shared['desk_id']},
                 ['shift/seed.py', 'shift/store.py', 'routing/recommendation.py'],
                 '声学只有 A 覆盖。两席尚无接题，互动题按席号取 A。')

    def test_no_coverage_keeps_origin(self):
        with Lab() as lab:
            original = lab.register('SKY', '天文', 'B', '为什么星星会闪？')
            self.assertEqual(lab.register('SKY', '天文', 'B', '为什么星星会闪？'), original)
            self.assertEqual(lab.call('/original', shift_id='S01', question_id='SKY'), original)
            with self.assertRaises(Problem) as changed:
                lab.register('SKY', '天文', 'B', '这是一道不同的问题')
            self.assertEqual(changed.exception.code, 'conflict')
            result = lab.recommend('SKY')
            self.assertEqual((result['question_id'], result['desk_id'], result['reason'], result['loads']),
                             ('SKY', 'B', 'no_coverage', {}))
            with self.assertRaises(Problem) as uncovered:
                lab.send('SKY', 'A', 'X-SKY', source='B')
            self.assertEqual(uncovered.exception.code, 'uncovered')
            self.assertEqual(lab.call('/transfers', shift_id='S01'), {'transfers': []})
            answer = lab.answer('SKY', 'LOCAL', result['basis'])
            self.assertEqual((answer['question_id'], answer['work_shift']), ('SKY', 'S01'))

    def test_invalid_registration_and_unknown_question(self):
        with Lab() as lab:
            with self.assertRaises(Problem) as empty:
                lab.register('EMPTY', '光学', original_text='  ')
            self.assertEqual(empty.exception.code, 'invalid')
            with self.assertRaises(Problem) as nonmember:
                lab.register('OUT', '光学', origin='Z')
            self.assertEqual(nonmember.exception.code, 'not_found')
            with self.assertRaises(Problem) as missing:
                lab.recommend('OUT')
            self.assertEqual(missing.exception.code, 'not_found')
