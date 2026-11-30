import unittest
from threading import Event, Thread
from time import monotonic as real_monotonic
from unittest.mock import patch

from transaction_manager import TransactionManager


PATIENT_A = "0x1111111111111111111111111111111111111111"
PATIENT_B = "0x2222222222222222222222222222222222222222"


def make_hash(number):
    return "0x" + format(number, "064x")


class TestTransactionManager(unittest.TestCase):

    def test_automatic_batch_submission(self):
        submitted = []
        manager = TransactionManager(
            batch_size=5,
            submit_callback=lambda patient, hashes: (
                submitted.append((patient, hashes)) or {"status": "ok"}
            )
        )

        for i in range(1, 6):
            result = manager.add_transaction(PATIENT_A, make_hash(i))

        self.assertEqual(len(submitted), 1)
        self.assertEqual(len(submitted[0][1]), 5)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(manager.get_statistics()["pending_records"], 0)
        self.assertEqual(manager.get_statistics()["submitted_records"], 5)

    def test_partial_batch_flush(self):
        manager = TransactionManager(batch_size=5)

        for i in range(1, 4):
            manager.add_transaction(PATIENT_A, make_hash(i))

        result = manager.process_batch(PATIENT_A, force=True)

        self.assertEqual(result["status"], "prepared")
        self.assertEqual(result["record_count"], 3)
        self.assertEqual(manager.get_statistics()["prepared_records"], 3)
        self.assertEqual(manager.get_pending_count(PATIENT_A), 0)

    def test_timeout_flush(self):
        submitted = []
        manager = TransactionManager(
            batch_size=5,
            submit_callback=lambda patient, hashes: (
                submitted.append(hashes) or {"status": "ok"}
            ),
            flush_timeout_seconds=30
        )

        manager.add_transaction(PATIENT_A, make_hash(1))
        manager.add_transaction(PATIENT_A, make_hash(2))

        with patch(
            "transaction_manager.monotonic",
            return_value=real_monotonic() + 31
        ):
            results = manager.flush_expired()

        self.assertEqual(len(results), 1)
        self.assertEqual(len(submitted), 1)
        self.assertEqual(len(submitted[0]), 2)
        self.assertEqual(manager.get_pending_count(PATIENT_A), 0)

    def test_failed_callback_restores_batch(self):
        def failing_callback(patient, hashes):
            raise RuntimeError("Simulated submission failure")

        manager = TransactionManager(
            batch_size=5,
            submit_callback=failing_callback
        )

        for i in range(1, 5):
            manager.add_transaction(PATIENT_A, make_hash(i))

        with self.assertRaises(RuntimeError):
            manager.add_transaction(PATIENT_A, make_hash(5))

        self.assertEqual(manager.get_pending_count(PATIENT_A), 5)
        self.assertEqual(manager.get_statistics()["submitted_records"], 0)

    def test_invalid_inputs_are_rejected(self):
        manager = TransactionManager(batch_size=5)

        with self.assertRaises(ValueError):
            manager.add_transaction("invalid-address", make_hash(1))

        with self.assertRaises(ValueError):
            manager.add_transaction(PATIENT_A, "invalid-hash")

    def test_invalid_timeout_values_are_rejected(self):
        invalid_values = [
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            0,
            -1,
            "30"
        ]

        for value in invalid_values:
            with self.subTest(timeout=value):
                with self.assertRaises(ValueError):
                    TransactionManager(flush_timeout_seconds=value)

    def test_different_patients_do_not_block_each_other(self):
        callback_entered = Event()
        release_callback = Event()
        second_patient_finished = Event()

        def blocking_callback(patient, hashes):
            callback_entered.set()
            if not release_callback.wait(timeout=3):
                raise TimeoutError("Test callback timed out")
            return {"status": "ok"}

        manager = TransactionManager(
            batch_size=5,
            submit_callback=blocking_callback
        )

        def submit_first_patient():
            for i in range(1, 6):
                manager.add_transaction(PATIENT_A, make_hash(i))

        def submit_second_patient():
            manager.add_transaction(PATIENT_B, make_hash(10))
            second_patient_finished.set()

        first_thread = Thread(target=submit_first_patient, daemon=True)
        second_thread = Thread(target=submit_second_patient, daemon=True)

        first_thread.start()
        self.assertTrue(callback_entered.wait(timeout=2))

        try:
            second_thread.start()
            self.assertTrue(
                second_patient_finished.wait(timeout=1),
                "Patient B's queue was blocked by Patient A's callback"
            )
        finally:
            release_callback.set()
            first_thread.join(timeout=4)
            second_thread.join(timeout=4)


if __name__ == "__main__":
    unittest.main()
