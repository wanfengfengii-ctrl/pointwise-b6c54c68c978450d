import unittest

from museum import Problem
from tests.support import Lab, accept_basis, emit


class TestRouting(unittest.TestCase):
    def test_answer_changes_next_recommendation(self):
        with Lab() as lab:
            lab.register('Q01', '力学', 'B', '杠杆为什么能省力？')
            selected = lab.recommend('Q01')
            self.assertEqual(selected['desk_id'], 'A')
            lab.send('Q01', selected['desk_id'], 'X01', source='B')
            lab.register('PROBE1', '互动', 'B')
            before = lab.recommend('PROBE1')
            self.assertEqual(before['loads'], {'A': 0, 'B': 0})
            with self.assertRaises(Problem) as no_basis:
                lab.answer('Q01', 'BAD', accept_basis('A', 'AP'))
            self.assertEqual(no_basis.exception.code, 'not_eligible')
            lab.accept('A', 'X01', 'AP')
            after_accept = lab.recommend('PROBE1')
            self.assertEqual(after_accept['loads'], {'A': 1, 'B': 0})
            self.assertEqual(after_accept['desk_id'], 'B')
            receipt = lab.answer('Q01', 'ANSWER', accept_basis('A', 'AP'))
            self.assertEqual(lab.answer('Q01', 'ANSWER', accept_basis('A', 'AP')), receipt)
            with self.assertRaises(Problem) as changed:
                lab.answer('Q01', 'ANSWER', accept_basis('A', 'AP'), summary='另一项实验')
            self.assertEqual(changed.exception.code, 'conflict')
            lab.register('PROBE2', '互动', 'B')
            after_answer = lab.recommend('PROBE2')
            self.assertEqual(after_answer['loads'], {'A': 0, 'B': 0})
            self.assertEqual(after_answer['desk_id'], 'A')
            emit('T3', {'transfer': 'X01', 'answer': 'ANSWER'},
                 [{'A': 0, 'B': 0}, {'A': 1, 'B': 0}, {'A': 0, 'B': 0}],
                 [before['loads'], after_accept['loads'], after_answer['loads']],
                 ['B', 'A'], [after_accept['desk_id'], after_answer['desk_id']],
                 ['desk/acceptance.py', 'question/load.py', 'question/answering.py', 'routing/recommendation.py'],
                 '只接一题且只答这一题。另一席始终未接，最后按席号取 A。')

    def test_same_text_questions_remain_independent(self):
        with Lab() as lab:
            for number in (1, 2):
                lab.register(f'Q{number}', '力学', 'B', '为什么斜面省力？')
                lab.send(f'Q{number}', 'A', f'X{number}', source='B')
                lab.accept('A', f'X{number}', f'AP{number}')
            lab.send('Q2', 'A', 'X2-COPY', source='B')
            lab.accept('A', 'X2-COPY', 'AP2-COPY')
            lab.register('PROBE', '互动', 'B')
            self.assertEqual(lab.recommend('PROBE')['loads'], {'A': 2, 'B': 0})
            with self.assertRaises(Problem) as wrong_basis:
                lab.answer('Q1', 'BAD', accept_basis('A', 'AP2'))
            self.assertEqual(wrong_basis.exception.code, 'not_eligible')
            lab.answer('Q1', 'A1', accept_basis('A', 'AP1'))
            current = lab.recommend('PROBE')
            self.assertEqual(current['loads'], {'A': 1, 'B': 0})
            self.assertEqual(current['desk_id'], 'B')

    def test_accept_retry_keeps_receipt(self):
        with Lab() as lab:
            lab.register('P', '光学')
            sent = lab.send('P', 'B', 'XP')
            self.assertEqual(lab.send('P', 'B', 'XP'), sent)
            with self.assertRaises(Problem) as wrong_desk:
                lab.accept('A', 'XP', 'AP')
            self.assertEqual(wrong_desk.exception.code, 'conflict')
            initial = lab.accept('B', 'XP', 'AP')
            self.assertEqual(lab.accept('B', 'XP', 'AP'), initial)
            lab.register('Q', '光学')
            lab.send('Q', 'B', 'XQ')
            second = lab.accept('B', 'XQ', 'AQ')
            self.assertGreater(second['sequence'], initial['sequence'])
            lab.restart_desk('B')
            self.assertEqual(lab.accept('B', 'XP', 'AP'), initial)
            self.assertEqual(lab.receipt('B', 'AP'), initial)
            self.assertEqual(lab.receipts('B'), [initial, second])
            with self.assertRaises(Problem) as changed:
                lab.accept('B', 'XQ', 'AP')
            self.assertEqual(changed.exception.code, 'conflict')
            with self.assertRaises(Problem) as another:
                lab.accept('B', 'XP', 'AP-NEW')
            self.assertEqual(another.exception.code, 'conflict')
            with self.assertRaises(Problem) as changed_send:
                lab.send('Q', 'B', 'XP')
            self.assertEqual(changed_send.exception.code, 'conflict')
