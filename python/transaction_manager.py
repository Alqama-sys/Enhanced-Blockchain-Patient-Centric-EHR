
import re
from collections import defaultdict, deque
from threading import RLock
from time import monotonic


class TransactionManager:
    """
    Manages patient-specific EHR queues and batch formation.
    Supports automatic batch formation and timeout-based flushing.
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
            or flush_timeout_seconds <= 0
        ):
            raise ValueError(
                "Flush timeout must be a positive number"
            )

        self.batch_size = batch_size
        self.submit_callback = submit_callback
        self.flush_timeout_seconds = float(flush_timeout_seconds)

        self.queues = defaultdict(deque)

        self.submitted_batches = 0
        self.submitted_records = 0

        self.prepared_batches = 0
        self.prepared_records = 0

        self._lock = RLock()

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
            return self.process_batch(
                patient_address,
                force=False
            )

        return None

    def process_batch(self, patient_address, force=True):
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

            hashes = [
                item["content_hash"]
                for item in batch
            ]

            try:
                if self.submit_callback is not None:
                    result = self.submit_callback(
                        patient_address,
                        hashes
                    )

                    self.submitted_batches += 1
                    self.submitted_records += len(batch)

                else:
                    result = {
                        "status": "prepared",
                        "patient": patient_address,
                        "record_count": len(hashes)
                    }

                    self.prepared_batches += 1
                    self.prepared_records += len(batch)

            except Exception:
                for item in reversed(batch):
                    queue.appendleft(item)

                raise

            return result

    def flush_expired(self):
        """
        Process partial batches whose oldest record has
        been waiting for at least the configured timeout.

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
            return len(self.queues[patient_address])

    def get_statistics(self):
        with self._lock:
            return {
                "batch_size": self.batch_size,
                "flush_timeout_seconds": self.flush_timeout_seconds,
                "submitted_batches": self.submitted_batches,
                "submitted_records": self.submitted_records,
                "prepared_batches": self.prepared_batches,
                "prepared_records": self.prepared_records,
                "pending_records": sum(
                    len(queue)
                    for queue in self.queues.values()
                )
            }
