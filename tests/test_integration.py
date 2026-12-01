import unittest

from museum import Problem
from tests.support import Lab, accept_basis, assignments, emit


class TestWorkday(unittest.TestCase):
    def test_mixed_seal_outcomes(self):
        with Lab() as lab:
            lab.register('Q01', '力学', 'B', '杠杆为什么能省力？')
            recommended = lab.recommend('Q01')['desk_id']
            self.assertEqual(recommended, 'A')
            lab.send('Q01', recommended, 'X01', source='B')
            answered_receipt = lab.accept('A', 'X01', 'A01')
            lab.answer('Q01', 'D01', accept_basis('A', 'A01'))
            lab.register('P', '光学', original_text='透镜怎样放大？')
            lab.register('Q', '光学', original_text='棱镜怎样分光？')
            lab.send('P', 'B', 'XP')
            lab.send('Q', 'B', 'XQ')
            ack = lab.hold_accept('before_ack', 'B', 'XP', 'AP')
            late = lab.hold_accept('before_delivery', 'B', 'XQ', 'AQ')
            first = lab.receipt('B', 'AP')
            self.assertEqual(lab.call('/delivery', shift_id='S01', transfer_id='XP')['stage'], 'started')
            self.assertEqual(lab.call('/delivery', shift_id='S01', transfer_id='XQ')['stage'], 'sent')
            lab.seal('B')
            self.assertEqual(lab.close()['status'], 'waiting')
            lab.seal('A')
            result = lab.close()
            expected = {'X01': 'original', 'XP': 'original', 'XQ': 'next'}
            calculated = assignments(result)
            self.assertEqual(calculated, expected, 'HANDOFF_WRONG_OWNER')
            entries = result['book']['entries']
            self.assertEqual([entry['transfer_id'] for entry in entries], ['X01', 'XP', 'XQ'])
            self.assertEqual(entries[0]['accept_receipt'], answered_receipt)
            self.assertEqual(entries[1]['accept_receipt'], first)
            lab.restart_desk('B')
            try:
                late.finish()
            except Problem as refused:
                late_result = refused.code
            else:
                late_result = 'accepted'
            self.assertEqual(late_result, 'sealed', 'HANDOFF_WRONG_OWNER')
            self.assertEqual(ack.finish(), first)
            self.assertEqual(lab.receipt('B', 'AP'), first)
            self.assertEqual(lab.receipts('B'), [first])
            lab.stop_desks()
            with self.assertRaises(Problem) as refused_claim:
                lab.claim('XP', 'NP')
            self.assertEqual(refused_claim.exception.code, 'not_eligible', 'HANDOFF_WRONG_OWNER')
            claim = lab.claim('XQ', 'NQ')
            self.assertEqual(lab.claim('XQ', 'NQ'), claim)
            downstream = {'late': late_result, 'claim_shift': claim['next_shift'],
                          'claim_question': claim['question_id'], 'claim_transfer': claim['transfer_id']}
            expected_downstream = {'late': 'sealed', 'claim_shift': 'S02',
                                   'claim_question': 'Q', 'claim_transfer': 'XQ'}
            self.assertEqual(downstream, expected_downstream, 'HANDOFF_WRONG_OWNER')
            emit('T7', {'answered': 'X01', 'held_ack': 'XP', 'held_delivery': 'XQ'}, expected,
                 calculated, expected_downstream, downstream,
                 ['routing/delivery.py', 'desk/store.py', 'desk/sealing.py', 'handoff/reconciliation.py',
                  'handoff/publication.py', 'handoff/continuation.py'],
                 'X01 与 XP 的实接早于各自封席，XQ 的首次投递晚于 B 封席。按已知事件顺序逐笔核对。')
