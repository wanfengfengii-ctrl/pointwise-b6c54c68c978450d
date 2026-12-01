import unittest

from museum import Problem
from tests.support import Lab, assignments


class TestHandoff(unittest.TestCase):
    def test_first_seal_keeps_other_desk_open(self):
        with Lab() as lab:
            lab.register('P', '力学', 'B')
            lab.send('P', 'A', 'XP', source='B')
            with self.assertRaises(Problem) as unknown:
                lab.call('/lookup', operation_id='C')
            self.assertEqual(unknown.exception.code, 'not_found')
            sealed = lab.seal('B')
            self.assertEqual(lab.seal('B'), sealed)
            with self.assertRaises(Problem) as different_seal:
                lab.call('/seal', shift_id='S02', desk_id='B', operation_id='SEAL-B')
            self.assertEqual(different_seal.exception.code, 'conflict')
            expected_wait = {'status': 'waiting', 'operation_id': 'C', 'shift_id': 'S01'}
            self.assertEqual(lab.close(), expected_wait)
            self.assertEqual(lab.call('/lookup', operation_id='C'), expected_wait)
            with self.assertRaises(Problem) as not_yet:
                lab.claim('XP', 'NO-BOOK')
            self.assertEqual(not_yet.exception.code, 'not_eligible')
            receipt = lab.accept('A', 'XP', 'AP')
            lab.seal('A')
            finished = lab.close()
            self.assertEqual(assignments(finished), {'XP': 'original'})
            self.assertEqual(finished['book']['entries'][0]['accept_receipt'], receipt)
            self.assertEqual(lab.call('/lookup', operation_id='C'), finished)

    def test_late_transfer_is_carried_once(self):
        with Lab() as lab:
            original = lab.register('Q', '光学', original_text='光通过棱镜后为什么分色？')
            lab.send('Q', 'B', 'XQ')
            late = lab.hold_accept('before_delivery', 'B', 'XQ', 'AQ')
            lab.seal('B')
            lab.seal('A')
            lab.restart_desk('B')
            closed = lab.close()
            self.assertEqual(assignments(closed), {'XQ': 'next'}, 'HANDOFF_WRONG_OWNER')
            self.assertEqual(closed['book']['entries'][0]['original'], original)
            with self.assertRaises(Problem) as refused:
                late.finish()
            self.assertEqual(refused.exception.code, 'sealed', 'HANDOFF_WRONG_OWNER')
            self.assertEqual(lab.receipts('B'), [])
            lab.stop_desks()
            with self.assertRaises(Problem) as wrong_shift:
                lab.claim('XQ', 'N-WRONG', next_shift='S01')
            self.assertEqual(wrong_shift.exception.code, 'not_eligible')
            claim = lab.claim('XQ', 'NQ')
            self.assertEqual((claim['next_shift'], claim['question_id'], claim['transfer_id']), ('S02', 'Q', 'XQ'))
            self.assertEqual(lab.claim('XQ', 'NQ'), claim)
            self.assertEqual(lab.call('/continuation/receipt', operation_id='NQ'), claim)
            with self.assertRaises(Problem) as duplicate:
                lab.claim('XQ', 'NQ-NEW')
            self.assertEqual(duplicate.exception.code, 'not_eligible')
            answer = lab.answer('Q', 'FOLLOWUP', {'kind': 'continue', 'operation_id': 'NQ'})
            self.assertEqual((answer['shift_id'], answer['work_shift'], answer['question_id']), ('S01', 'S02', 'Q'))

    def test_lost_accept_ack_stays_in_original_shift(self):
        with Lab() as lab:
            lab.register('Q', '光学')
            lab.send('Q', 'B', 'XQ')
            held = lab.hold_accept('before_ack', 'B', 'XQ', 'AQ')
            initial = lab.receipt('B', 'AQ')
            self.assertEqual(lab.call('/delivery', shift_id='S01', transfer_id='XQ')['stage'], 'started')
            lab.seal('B')
            lab.seal('A')
            finished = lab.close()
            self.assertEqual(assignments(finished), {'XQ': 'original'}, 'HANDOFF_WRONG_OWNER')
            self.assertEqual(finished['book']['entries'][0]['accept_receipt'], initial)
            with self.assertRaises(Problem) as refused:
                lab.claim('XQ', 'NQ')
            self.assertEqual(refused.exception.code, 'not_eligible')
            self.assertEqual(held.finish(), initial)
            self.assertEqual(lab.accept('B', 'XQ', 'AQ'), initial)
            self.assertEqual(lab.receipt('B', 'AQ'), initial)
            self.assertEqual(lab.call('/lookup', operation_id='C'), finished)

    def test_close_retry_after_restart(self):
        with Lab() as lab:
            lab.register('Q', '光学')
            lab.send('Q', 'B', 'XQ')
            lab.seal('A')
            lab.seal('B')
            result = lab.close()
            claim = lab.claim('XQ', 'NQ')
            lab.stop_desks()
            lab.restart_operations()
            self.assertEqual(lab.call('/lookup', operation_id='C'), result)
            self.assertEqual(lab.close(), result)
            with self.assertRaises(Problem) as changed:
                lab.call('/close', shift_id='S02', operation_id='C')
            self.assertEqual(changed.exception.code, 'conflict')
            self.assertEqual(lab.call('/lookup', operation_id='C'), result)
            self.assertEqual(lab.claim('XQ', 'NQ'), claim)
            with self.assertRaises(Problem) as changed_claim:
                lab.claim('XQ', 'NQ', next_shift='S01')
            self.assertEqual(changed_claim.exception.code, 'conflict')
            with self.assertRaises(Problem) as another:
                lab.claim('XQ', 'N-OTHER')
            self.assertEqual(another.exception.code, 'not_eligible')
