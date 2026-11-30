import re

from collections import defaultdict, deque
from math import isfinite
from threading import Lock, RLock
from time import monotonic


class TransactionManager:
    """
    Manages patient-specific EHR queues and batch formation.

    Supports automatic batch formation and timeout-based flushing.
    Uses independent submission locks for different patients.
    """

    ALLOWED_BATCH_SIZES = (5, 10, 20, 50)
    ADDRESS_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")
    HASH_PATTERN = re.compile(r"^0x[a-fA-F0-9]{64}$")

    def __init__(
        self,
        batch_size=5,
        submit_callback=None,
        flush_timeout_seconds=30
    ):
        if batch_size not in self.ALLOWED_BATCH_SIZES:
            raise ValueError(
                "Batch size must be 5, 10, 20, or 50"
            )

        if (
            not isinstance(flush_timeout_seconds, (int, float))
            or isinstance(flush_timeout_seconds, bool)
            or not isfinite(flush_timeout_seconds)
            or flush_timeout_seconds <= 0
        ):
            raise ValueError(
                "Flush timeout must be a finite positive number"
            )

        self.batch_size = batch_size
        self.submit_callback = submit_callback
        self.flush_timeout_seconds = float(flush_timeout_seconds)

        self.queues = defaultdict(deque)
        self.submitted_batches = 0
        self.submitted_records = 0
        self.prepared_batches = 0
        self.prepared_records = 0
        self._in_flight_records = 0
        self._in_flight_by_patient = defaultdict(int)

        # Protects queue and statistics data.
        self._lock = RLock()

        # Serializes submissions for the same patient only.
        self._patient_locks = {}

    def _get_patient_lock(self, patient_address):
        with self._lock:
            if patient_address not in self._patient_locks:
                self._patient_locks[patient_address] = Lock()

            return self._patient_locks[patient_address]

    def add_transaction(self, patient_address, content_hash):
        if (
            not isinstance(patient_address, str)
            or not self.ADDRESS_PATTERN.fullmatch(patient_address)
        ):
            raise ValueError("Invalid patient Ethereum address")

        if (
            not isinstance(content_hash, str)
            or not self.HASH_PATTERN.fullmatch(content_hash)
        ):
            raise ValueError("Invalid EHR content hash")

        operation = {
            "patient": patient_address,
            "content_hash": content_hash,
            "queued_at": monotonic()
        }

        with self._lock:
            self.queues[patient_address].append(operation)
            pending = len(self.queues[patient_address])

        print("EHR transaction added to queue.")

        if pending >= self.batch_size:
            return self.process_batch(patient_address, force=False)

        return None

    def process_batch(self, patient_address, force=True):
        patient_lock = self._get_patient_lock(patient_address)

        with patient_lock:
            with self._lock:
                queue = self.queues[patient_address]

                if not queue:
                    return None

                if not force and len(queue) < self.batch_size:
                    return None

                batch = [
                    queue.popleft()
                    for _ in range(min(self.batch_size, len(queue)))
                ]

                self._in_flight_records += len(batch)
                self._in_flight_by_patient[patient_address] += len(batch)

            hashes = [item["content_hash"] for item in batch]

            try:
                if self.submit_callback is not None:
                    result = self.submit_callback(patient_address, hashes)

                    with self._lock:
                        self._in_flight_records -= len(batch)
                        self._in_flight_by_patient[patient_address] -= len(batch)
                        self.submitted_batches += 1
                        self.submitted_records += len(batch)
                else:
                    result = {
                        "status": "prepared",
                        "patient": patient_address,
                        "record_count": len(hashes)
                    }

                    with self._lock:
                        self._in_flight_records -= len(batch)
                        self._in_flight_by_patient[patient_address] -= len(batch)
                        self.prepared_batches += 1
                        self.prepared_records += len(batch)

            except Exception:
                with self._lock:
                    self._in_flight_records -= len(batch)
                    self._in_flight_by_patient[patient_address] -= len(batch)

                    for item in reversed(batch):
                        self.queues[patient_address].appendleft(item)

                raise

            return result

    def flush_expired(self):
        """
        Process partial batches whose oldest record has waited
        at least the configured timeout.

        This method must be called periodically by the application.
        """

        current_time = monotonic()
        expired_patients = []

        with self._lock:
            for patient_address, queue in self.queues.items():
                if not queue:
                    continue

                oldest_record_time = queue[0]["queued_at"]

                if (
                    current_time - oldest_record_time
                    >= self.flush_timeout_seconds
                ):
                    expired_patients.append(patient_address)

        results = []

        for patient_address in expired_patients:
            result = self.process_batch(
                patient_address,
                force=True
            )

            if result is not None:
                results.append(result)

        return results

    def get_pending_count(self, patient_address):
        with self._lock:
            return (
                len(self.queues[patient_address])
                + self._in_flight_by_patient[patient_address]
            )

    def get_statistics(self):
        with self._lock:
            queued_records = sum(
                len(queue)
                for queue in self.queues.values()
            )

            return {
                "batch_size": self.batch_size,
                "flush_timeout_seconds": self.flush_timeout_seconds,
                "submitted_batches": self.submitted_batches,
                "submitted_records": self.submitted_records,
                "prepared_batches": self.prepared_batches,
                "prepared_records": self.prepared_records,
                "in_flight_records": self._in_flight_records,
                "pending_records": queued_records + self._in_flight_records
            }
