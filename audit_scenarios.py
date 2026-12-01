import argparse
from contextlib import contextmanager
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

from desk.store import DeskStore
from museum import JsonClient, Problem
from tests.support import Lab, accept_basis, assignments


SUBMIT = "/accept/audited"
LOOKUP = "/accept/audit/get"
REQUEST = dict(shift_id="S01", desk_id="B", transfer_id="XQ", operation_id="RQ")


def prepare(lab):
    lab.register("Q", "互动", "A", "两种光叠加后看到什么？")
    lab.register("P", "互动", "B", "可以先试哪组积木？")
    lab.register("PROBE", "互动", "A")
    lab.send("Q", "B", "XQ")
    lab.send("P", "A", "XP", source="B")


def accept_p(lab, through_operations):
    if through_operations:
        return lab.accept("A", "XP", "RP")
    return JsonClient(lab.desk_ports["A"]).post("/accept", shift_id="S01", transfer_id="XP", operation_id="RP")


@contextmanager
def park_ordinary_acceptance(operation_id):
    entered, released = Event(), Event()
    original = DeskStore.commit_acceptance

    def taking(store, shift_id, transfer_id, question_id, op):
        if store.desk_id == "A" and op == operation_id:
            entered.set()
            if not released.wait(8):
                raise AssertionError("ordinary acceptance was not released")
        return original(store, shift_id, transfer_id, question_id, op)

    with patch.object(DeskStore, "commit_acceptance", taking):
        try:
            yield entered, released
        finally:
            released.set()


def observe_b(lab):
    pending = lab.hold_accept("before_ack", "B", "XQ", "RQ")
    receipt = lab.receipt("B", "RQ")
    assert lab.call("/delivery", shift_id="S01", transfer_id="XQ")["stage"] == "started"
    return pending, receipt, lab.recommend("PROBE")["loads"]


def baseline_order(p_first, through_operations):
    with Lab() as lab:
        prepare(lab)
        if p_first:
            p_receipt = accept_p(lab, through_operations)
            pending, q_receipt, at_rq = observe_b(lab)
        else:
            with park_ordinary_acceptance("RP") as (entered, released):
                waiting_p = lab.pool.submit(accept_p, lab, through_operations)
                assert entered.wait(5), "RP did not reach the V1 acceptance write"
                assert lab.receipts("A") == []
                pending, q_receipt, at_rq = observe_b(lab)
                released.set()
                p_receipt = waiting_p.result(timeout=12)
        answer = lab.answer("Q", "AQ", accept_basis("B", "RQ"))
        assert pending.finish() == q_receipt
        assert lab.receipts("A") == [p_receipt] and lab.receipts("B") == [q_receipt]
        return at_rq, lab.recommend("PROBE")["loads"], (p_receipt, q_receipt, answer)


def verify_baseline():
    for through_operations in (False, True):
        first, late = (baseline_order(p_first, through_operations) for p_first in (True, False))
        assert first[0] == {"A": 1, "B": 1} and late[0] == {"A": 0, "B": 1}
        assert first[1:] == late[1:] and late[1] == {"A": 1, "B": 0}
        entry = "operations" if through_operations else "desk"
        print(entry, "RP before RQ:", first[0], "RP after RQ:", late[0], "final:", late[1])


def expect_error(code, invoke, *args, **values):
    try:
        invoke(*args, **values)
    except Problem as error:
        assert error.code == code, (code, error.code, error.detail)
    else:
        raise AssertionError(f"expected {code}")


def finish(lab):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        result = lab.call(SUBMIT, **REQUEST)
        if result["status"] == "ready":
            return result
        assert result["status"] == "waiting", result
        sleep(0.03)
    raise AssertionError("audited acceptance did not finish with all services available")


def check_certificate(lab, result, a_questions):
    assert result["status"] == "ready"
    assert result["shift_id"] == "S01" and result["operation_id"] == "RQ"
    receipt = lab.receipt("B", "RQ")
    assert result["accept_receipt"] == receipt
    assert (receipt["transfer_id"], receipt["question_id"], receipt["desk_id"]) == ("XQ", "Q", "B")
    expected = {"A": a_questions, "B": {"Q": {"RQ"}}}
    assert set(result["questions"]) == set(expected)
    assert result["loads"] == {desk: len(items) for desk, items in expected.items()}
    for desk, items in result["questions"].items():
        assert len(items) == len(expected[desk])
        assert {row["question_id"]: set(row["accept_operation_ids"]) for row in items} == expected[desk]
        assert all(len(row["accept_operation_ids"]) == len(set(row["accept_operation_ids"])) for row in items)


def candidate_order(order):
    with Lab() as lab:
        prepare(lab)
        lab.send("P", "A", "XP-COPY", source="B")

        def receive_p():
            accept_p(lab, through_operations=False)
            lab.accept("A", "XP-COPY", "RP-COPY")

        def answer_p():
            return lab.answer("P", "AP", accept_basis("A", "RP"))

        if order != "accept-after":
            receive_p()
        if order == "answer-before":
            answer_p()
        first = finish(lab)
        if order == "accept-after":
            receive_p()
        if order == "answer-after":
            answer_p()
        lab.answer("Q", "AQ", accept_basis("B", "RQ"))
        a_questions = {"P": {"RP", "RP-COPY"}} if order in ("accept-before", "answer-after") else {}
        check_certificate(lab, first, a_questions)
        assert lab.call(LOOKUP, operation_id="RQ") == first
        assert lab.recommend("PROBE")["loads"] == ({"A": 1, "B": 0} if order.startswith("accept-") else {"A": 0, "B": 0})
        if order == "accept-after":
            lab.seal("A")
            lab.seal("B")
            book = lab.close()
            assert assignments(book) == {"XQ": "original", "XP": "original", "XP-COPY": "original"}
            assert next(entry for entry in book["book"]["entries"] if entry["transfer_id"] == "XQ")["accept_receipt"] == first["accept_receipt"]
            assert lab.call(SUBMIT, **REQUEST) == first
        print(order, first["loads"], first["questions"])


@contextmanager
def omit_reply(service, matches):
    handler = service.server.RequestHandlerClass
    reply = handler.reply
    omitted = Event()

    def send(request, status, value):
        if not omitted.is_set() and matches(request.path, value):
            omitted.set()
            request.close_connection = True
            return
        return reply(request, status, value)

    with patch.object(handler, "reply", send):
        yield omitted


def candidate_recovery():
    with Lab() as lab:
        prepare(lab)
        expect_error("not_found", lab.call, LOOKUP, operation_id="unknown")
        expect_error("invalid", lab.call, SUBMIT, **dict(REQUEST, operation_id=""))
        lab.stop_desk("B")
        assert lab.call(SUBMIT, **REQUEST)["status"] == "waiting"
        lab.restart_operations()
        assert lab.call(LOOKUP, operation_id="RQ")["status"] == "waiting"
        competing = dict(REQUEST, desk_id="A", transfer_id="XP", operation_id="OTHER")
        expect_error("conflict", lab.call, SUBMIT, **competing)
        lab.start_desk("B")
        with omit_reply(lab.operations, lambda path, value: path == SUBMIT and value.get("status") == "ready") as dropped:
            expect_error("unavailable", finish, lab)
            assert dropped.is_set(), "ready reply was not dropped"
        original = lab.receipt("B", "RQ")
        lab.restart_desk("B")
        lab.restart_operations()
        result = finish(lab)
        check_certificate(lab, result, {})
        assert result["accept_receipt"] == original and lab.receipts("B") == [original]
        expect_error("conflict", lab.call, SUBMIT, **competing)
        expect_error("conflict", lab.call, SUBMIT, **dict(competing, operation_id="RQ"))
        print("recovered", result["operation_id"], result["loads"])

    with Lab() as lab:
        prepare(lab)
        ordinary = lab.accept("B", "XQ", "RQ")
        for op in ("RQ", "AUDIT-NEW"):
            expect_error("conflict", lab.call, SUBMIT, **dict(REQUEST, operation_id=op))
        assert lab.receipt("B", "RQ") == ordinary and lab.receipts("B") == [ordinary]


def main():
    parser = argparse.ArgumentParser(description="Replay the question load timelines")
    parser.add_argument("--candidate", action="store_true", help="use the audited acceptance API")
    args = parser.parse_args()
    if args.candidate:
        for order in ("accept-before", "accept-after", "answer-before", "answer-after"):
            candidate_order(order)
        candidate_recovery()
    else:
        verify_baseline()


if __name__ == "__main__":
    main()
