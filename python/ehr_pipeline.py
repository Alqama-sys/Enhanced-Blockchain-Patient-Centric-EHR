import base64
import hashlib
import json
import os
import uuid
from pathlib import Path

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from web3 import Web3

from transaction_manager import TransactionManager


# Configuration
RPC_URL = "http" + chr(58) + chr(47) * 2 + "127.0.0.1:8545"
IPFS_API = "http" + chr(58) + chr(47) * 2 + "127.0.0.1:5001/api/v0"
CONTRACT_ADDRESS = Web3.to_checksum_address(
    "0x5FbDB2315678afecb367f032d93F642f64180aa3"
)

BATCH_SIZE = 5
RUN_ID = uuid.uuid4().hex[:8]
AAD_PREFIX = b"PT068-EHR-v1"

DATA_DIR = Path("data/pipeline")
KEY_DIR = Path("keys/pipeline")
ARTIFACT_PATH = Path(
    "artifacts/contracts/EHRManagement.sol/EHRManagement.json"
)


def encrypt_record(record):
    """Encrypt one synthetic EHR record using AES-256-GCM."""

    record_id = record["record_id"]
    key = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    aad = AAD_PREFIX + b":" + record_id.encode("utf-8")

    plaintext = json.dumps(
        record, sort_keys=True
    ).encode("utf-8")

    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)

    encrypted_package = {
        "algorithm": "AES-256-GCM",
        "record_id": record_id,
        "nonce": base64.b64encode(nonce).decode("utf-8"),
        "aad": base64.b64encode(aad).decode("utf-8"),
        "ciphertext": base64.b64encode(ciphertext).decode("utf-8")
    }

    encrypted_bytes = json.dumps(
        encrypted_package, indent=4
    ).encode("utf-8")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    KEY_DIR.mkdir(parents=True, exist_ok=True)

    encrypted_path = DATA_DIR / f"{record_id}.enc"
    key_path = KEY_DIR / f"{record_id}.key"

    with encrypted_path.open("xb") as encrypted_file:
        encrypted_file.write(encrypted_bytes)

    try:
        with key_path.open("xb") as key_file:
            key_file.write(key)
        os.chmod(key_path, 0o600)
    except Exception:
        encrypted_path.unlink(missing_ok=True)
        raise

    return encrypted_bytes, encrypted_path


def upload_to_ipfs(encrypted_bytes, filename):
    """Upload encrypted bytes to IPFS and return the CID."""

    response = requests.post(
        f"{IPFS_API}/add",
        files={
            "file": (
                filename,
                encrypted_bytes,
                "application/octet-stream"
            )
        },
        timeout=60
    )
    response.raise_for_status()

    cid = response.json()["Hash"]
    print("IPFS CID:", cid)

    return cid


def retrieve_and_verify(cid, original_bytes):
    """Retrieve encrypted data and verify its SHA-256 hash."""

    response = requests.post(
        f"{IPFS_API}/cat",
        params={"arg": cid},
        timeout=60
    )
    response.raise_for_status()

    retrieved_bytes = response.content

    if retrieved_bytes != original_bytes:
        raise RuntimeError("IPFS file comparison failed.")

    content_hash = hashlib.sha256(retrieved_bytes).hexdigest()
    print("IPFS retrieval: VERIFIED")
    print("SHA-256:", content_hash)

    return "0x" + content_hash


def main():
    print("Connecting to Hardhat...")

    w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 30}))

    if not w3.is_connected():
        raise ConnectionError("Cannot connect to Hardhat.")

    with ARTIFACT_PATH.open(encoding="utf-8") as file:
        artifact = json.load(file)

    contract = w3.eth.contract(
        address=CONTRACT_ADDRESS,
        abi=artifact["abi"]
    )

    patient = Web3.to_checksum_address(w3.eth.accounts[1])

    if not contract.functions.registeredPatients(patient).call():
        raise RuntimeError("Patient is not registered.")

    initial_count = contract.functions.recordCount(patient).call()

    print("Patient:", patient)
    print("Existing records:", initial_count)

    def submit_batch(patient_address, hashes):
        """Submit a verified batch to the Solidity contract."""

        if len(hashes) != BATCH_SIZE:
            raise ValueError("Unexpected blockchain batch size.")

        batch_bytes = [
            Web3.to_bytes(hexstr=content_hash)
            for content_hash in hashes
        ]

        tx_hash = contract.functions.addRecordsBatch(
            batch_bytes
        ).transact({"from": patient_address})

        receipt = w3.eth.wait_for_transaction_receipt(
            tx_hash, timeout=120
        )

        if receipt["status"] != 1:
            raise RuntimeError("Blockchain transaction failed.")

        return {
            "transaction_hash": tx_hash.hex(),
            "gas_used": receipt["gasUsed"],
            "block_number": receipt["blockNumber"],
            "record_count": len(hashes)
        }

    manager = TransactionManager(
        batch_size=BATCH_SIZE,
        submit_callback=submit_batch
    )

    records = [
        {
            "record_id": f"PT068-{RUN_ID}-PIPELINE-{i:03d}",
            "patient_name": "Synthetic Patient",
            "age": 30 + i,
            "diagnosis": f"Synthetic test diagnosis {i}",
            "doctor": "Synthetic Doctor",
            "record_type": "General Checkup"
        }
        for i in range(1, BATCH_SIZE + 1)
    ]

    expected_hashes = []
    manifest_entries = []
    batch_result = None

    print("\nStarting EHR encryption and IPFS upload...")

    for record in records:
        print(f"\nProcessing {record['record_id']}")

        encrypted_bytes, encrypted_path = encrypt_record(record)
        print("Encryption: AES-256-GCM")
        print("Encrypted file:", encrypted_path)

        cid = upload_to_ipfs(
            encrypted_bytes,
            encrypted_path.name
        )

        content_hash = retrieve_and_verify(cid, encrypted_bytes)
        expected_hashes.append(content_hash)
        manifest_entries.append({
            "record_id": record["record_id"],
            "encrypted_file": str(encrypted_path),
            "ipfs_cid": cid,
            "sha256": content_hash.removeprefix("0x")
        })

        result = manager.add_transaction(patient, content_hash)

        if result is not None:
            batch_result = result

    if batch_result is None:
        raise RuntimeError("No blockchain batch was submitted.")

    print("\nBlockchain batch submitted.")
    print("Transaction hash:", batch_result["transaction_hash"])
    print("Gas used:", batch_result["gas_used"])
    print("Block number:", batch_result["block_number"])
    print("Batch size:", batch_result["record_count"])

    final_count = contract.functions.recordCount(patient).call()

    print("\nVerifying blockchain records...")

    if final_count != initial_count + BATCH_SIZE:
        raise AssertionError("Unexpected blockchain record count.")

    for index, expected_hash in enumerate(expected_hashes):
        record_id = initial_count + index + 1

        stored_record = contract.functions.getRecord(
            patient, record_id
        ).call({"from": patient})

        actual_hash = Web3.to_hex(stored_record[1])

        if actual_hash.lower() != expected_hash.lower():
            raise AssertionError(
                f"Blockchain hash mismatch for record {record_id}"
            )

        print(f"Record {record_id}: HASH VERIFIED")

    stats = manager.get_statistics()

    print("\nTransactionManager statistics:")
    print(json.dumps(stats, indent=4))

    assert stats["submitted_batches"] == 1
    assert stats["submitted_records"] == BATCH_SIZE
    assert stats["pending_records"] == 0

    manifest = {
        "run_id": RUN_ID,
        "patient_address": patient,
        "transaction_hash": batch_result["transaction_hash"],
        "block_number": batch_result["block_number"],
        "gas_used": batch_result["gas_used"],
        "batch_size": BATCH_SIZE,
        "initial_record_count": initial_count,
        "final_record_count": final_count,
        "records": manifest_entries
    }
    manifest_path = DATA_DIR / (RUN_ID + "_manifest.json")
    manifest_path.write_text(
        json.dumps(manifest, indent=4) + "\n",
        encoding="utf-8"
    )
    print("\nManifest saved:", manifest_path)

    print("\nInitial blockchain records:", initial_count)
    print("Final blockchain records:", final_count)
    print("\nSUCCESS: Complete EHR pipeline verified.")


if __name__ == "__main__":
    main()
