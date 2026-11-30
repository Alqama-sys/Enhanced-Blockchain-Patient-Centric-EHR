
import json
from web3 import Web3
from transaction_manager import TransactionManager


RPC_URL = "http://127.0.0.1:8545"
CONTRACT_ADDRESS = "0x5FbDB2315678afecb367f032d93F642f64180aa3"

# Connect to the local Hardhat blockchain
web3 = Web3(Web3.HTTPProvider(RPC_URL))

if not web3.is_connected():
    raise ConnectionError("Cannot connect to Hardhat.")

print("Connected to Hardhat.")

# Load contract ABI
with open(
    "artifacts/contracts/EHRManagement.sol/EHRManagement.json",
    encoding="utf-8"
) as file:
    artifact = json.load(file)

contract = web3.eth.contract(
    address=Web3.to_checksum_address(CONTRACT_ADDRESS),
    abi=artifact["abi"]
)

# Use the registered Hardhat patient account
patient = Web3.to_checksum_address(web3.eth.accounts[1])

if not contract.functions.registeredPatients(patient).call():
    raise RuntimeError("Patient is not registered.")

initial_count = contract.functions.recordCount(patient).call()

print("Patient:", patient)
print("Existing records:", initial_count)


# Submit one batch to the Solidity contract
def submit_batch(patient_address, hashes):

    patient_address = Web3.to_checksum_address(patient_address)

    batch_bytes = [
        Web3.to_bytes(hexstr=content_hash)
        for content_hash in hashes
    ]

    transaction_hash = contract.functions.addRecordsBatch(
        batch_bytes
    ).transact({
        "from": patient_address
    })

    receipt = web3.eth.wait_for_transaction_receipt(
        transaction_hash
    )

    if receipt["status"] != 1:
        raise RuntimeError("Blockchain transaction failed.")

    return {
        "transaction_hash": transaction_hash.hex(),
        "gas_used": receipt["gasUsed"],
        "block_number": receipt["blockNumber"],
        "record_count": len(hashes)
    }


# Connect TransactionManager to blockchain
manager = TransactionManager(
    batch_size=5,
    submit_callback=submit_batch
)

# Generate and queue five synthetic record hashes
expected_hashes = []

print("\nAdding five synthetic EHR records...")

batch_result = None

for i in range(1, 6):

    content_hash = Web3.to_hex(
        Web3.keccak(
            text=f"PT068 manager integration record {i}"
        )
    )

    expected_hashes.append(content_hash)

    result = manager.add_transaction(
        patient,
        content_hash
    )

    if result is not None:
        batch_result = result


if batch_result is None:
    raise AssertionError("No blockchain batch was submitted.")

print("\nBlockchain batch result:")
print("Transaction hash:", batch_result["transaction_hash"])
print("Gas used:", batch_result["gas_used"])
print("Block number:", batch_result["block_number"])
print("Batch records:", batch_result["record_count"])

# Confirm the transaction was mined successfully
tx_receipt = web3.eth.get_transaction_receipt(
    batch_result["transaction_hash"]
)

assert tx_receipt["status"] == 1
assert batch_result["record_count"] == 5

# Verify record count
final_count = contract.functions.recordCount(patient).call()

print("\nVerifying blockchain records...")
print("Records before:", initial_count)
print("Records after:", final_count)

assert final_count == initial_count + 5, (
    "Unexpected blockchain record count."
)

# Retrieve and compare every submitted hash
for index, expected_hash in enumerate(expected_hashes):

    record_id = initial_count + index + 1

    record = contract.functions.getRecord(
        patient,
        record_id
    ).call({
        "from": patient
    })

    actual_hash = Web3.to_hex(record[1])

    assert actual_hash.lower() == expected_hash.lower(), (
        f"Hash mismatch for record {record_id}"
    )

    print(f"Record {record_id}: hash matches")


# Verify TransactionManager statistics
stats = manager.get_statistics()

print("\nTransaction Manager Statistics:")
print(stats)

assert stats["submitted_batches"] == 1
assert stats["submitted_records"] == 5
assert stats["pending_records"] == 0

print("\nSUCCESS: All five hashes match the blockchain.")
print("TransactionManager submitted exactly one batch.")

