from museum import Problem
from tests.support import Lab, accept_basis, assignments, emit


def main():
    with Lab() as lab:
        lab.register('Q01', '力学', 'B', '杠杆为什么能省力？')
        lab.register('PROBE', '互动', 'B', '我也可以试操作吗？')
        route = lab.recommend('Q01')
        assert route['desk_id'] == 'A'
        lab.send('Q01', route['desk_id'], 'X01', source='B')
        receipt = lab.accept('A', 'X01', 'ACCEPT-01')
        busy = lab.recommend('PROBE')
        lab.answer('Q01', 'ANSWER-01', accept_basis('A', receipt['operation_id']), '用长力臂举起同一重物')
        done = lab.recommend('PROBE')
        assert (busy['loads'], busy['desk_id']) == ({'A': 1, 'B': 0}, 'B')
        assert (done['loads'], done['desk_id']) == ({'A': 0, 'B': 0}, 'A')
        emit('T3', {'accepted': 'Q01', 'comparison': 'PROBE'}, [{'A': 1, 'B': 0}, {'A': 0, 'B': 0}],
             [busy['loads'], done['loads']], ['B', 'A'], [busy['desk_id'], done['desk_id']],
             ['question/load.py', 'question/answering.py', 'routing/recommendation.py'],
             '手算 A 只有一题，答毕后两席均为零。')

        lab.register('P', '光学', original_text='放大镜怎样成像？')
        lab.register('Q', '光学', original_text='棱镜怎样分光？')
        lab.send('P', 'B', 'XP')
        lab.send('Q', 'B', 'XQ')
        ack = lab.hold_accept('before_ack', 'B', 'XP', 'AP')
        late = lab.hold_accept('before_delivery', 'B', 'XQ', 'AQ')
        original = lab.receipt('B', 'AP')
        lab.seal('B')
        assert lab.close()['status'] == 'waiting'
        lab.seal('A')
        result = lab.close()
        expected = {'X01': 'original', 'XP': 'original', 'XQ': 'next'}
        owners = assignments(result)
        assert owners == expected, 'HANDOFF_WRONG_OWNER'
        try:
            late.finish()
        except Problem as error:
            assert error.code == 'sealed', 'HANDOFF_WRONG_OWNER'
        else:
            raise AssertionError('HANDOFF_WRONG_OWNER: late first acceptance succeeded')
        assert ack.finish() == original
        assert lab.receipt('B', 'AP') == original
        lab.stop_desks()
        claim = lab.claim('XQ', 'NQ')
        assert lab.claim('XQ', 'NQ') == claim
        handoff = {'shift': claim['next_shift'], 'question': claim['question_id'], 'transfer': claim['transfer_id']}
        expected_claim = {'shift': 'S02', 'question': 'Q', 'transfer': 'XQ'}
        assert handoff == expected_claim, 'HANDOFF_WRONG_OWNER'
        emit('T6', {'seated_before_seal': ['X01', 'XP'], 'released_after_seal': 'XQ'}, expected,
             owners, expected_claim, handoff, ['desk/sealing.py', 'handoff/publication.py',
                                              'handoff/reconciliation.py', 'handoff/continuation.py'],
             '逐笔核对实接发生顺序，并在原席停机后凭册领取最后一笔。')


if __name__ == '__main__':
    main()
