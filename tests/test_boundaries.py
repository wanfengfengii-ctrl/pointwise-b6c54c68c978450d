import unittest

from museum import Problem
from tests.support import Lab, assignments


class TestBoundaries(unittest.TestCase):
    def test_lost_desk_read_is_not_empty_outcome_or_zero_load(self):
        with Lab() as lab:
            lab.register('P', '互动')
            lab.seal('B')
            lab.seal('A')
            lab.stop_desk('B')
            with self.assertRaises(Problem) as unavailable:
                lab.recommend('P')
            self.assertEqual(unavailable.exception.code, 'unavailable')
            waiting = lab.close()
            self.assertEqual(waiting, {'status': 'waiting', 'shift_id': 'S01', 'operation_id': 'C'})
            lab.start_desk('B')
            reopened = lab.close()
            self.assertEqual(reopened['status'], 'closed')
            self.assertEqual(reopened['book']['entries'], [])
            self.assertEqual({item['desk_id'] for item in reopened['book']['seals']}, {'A', 'B'})

    def test_send_committed_during_close_is_included(self):
        with Lab() as lab:
            lab.register('Q', '光学')
            lab.register('LATE', '光学')
            lab.seal('A')
            lab.seal('B')
            closing = lab.hold('before_freeze', 'C', '/close', shift_id='S01', operation_id='C')
            sent = lab.send('Q', 'B', 'XQ')
            result = closing.finish()
            self.assertEqual(assignments(result), {'XQ': 'next'})
            self.assertEqual(result['book']['entries'][0]['send_sequence'], sent['sequence'])
            self.assertEqual(lab.send('Q', 'B', 'XQ'), sent)
            with self.assertRaises(Problem) as refused:
                lab.send('LATE', 'B', 'XL')
            self.assertEqual(refused.exception.code, 'conflict')
            self.assertEqual(lab.call('/transfers', shift_id='S01')['transfers'], [sent])
            self.assertEqual(lab.call('/lookup', operation_id='C'), result)

    def test_two_claims_create_only_one_formal_receipt(self):
        with Lab() as lab:
            lab.register('Q', '光学')
            lab.send('Q', 'B', 'XQ')
            lab.seal('A')
            lab.seal('B')
            lab.close()
            lab.stop_desks()
            claims = [lab.pool.submit(lab.claim, 'XQ', name) for name in ('N1', 'N2')]
            succeeded, errors = [], []
            for claim in claims:
                try:
                    succeeded.append(claim.result(timeout=12))
                except Problem as error:
                    errors.append(error.code)
            self.assertEqual(errors, ['not_eligible'])
            self.assertEqual(len(succeeded), 1)
            winner = succeeded[0]
            self.assertEqual(lab.claim('XQ', winner['operation_id']), winner)
