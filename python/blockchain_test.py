import json
from pathlib import Path

from web3 import Web3


RPC_URL = "http://127.0.0.1:8545"

ARTIFACT_PATH = Path(
    "artifacts/contracts/EHRManagement.sol/EHRManagement.json"
)


def main():
    # Connect to local Hardhat blockchain
    w3 = Web3(Web3.HTTPProvider(RPC_URL))

    if not w3.is_connected():
        raise ConnectionError("Cannot connect to Hardhat")

    print("Connected to Hardhat.")
    print("Chain ID:", w3.eth.chain_id)

    # Load compiled contract
    with ARTIFACT_PATH.open() as file:
        artifact = json.load(file)

    abi = artifact["abi"]
    bytecode = artifact["bytecode"]

    # Use local unlocked Hardhat accounts
    admin = w3.eth.accounts[0]
    patient = w3.eth.accounts[1]

    print("Admin:", admin)
    print("Patient:", patient)

    # Deploy contract
    contract_factory = w3.eth.contract(
        abi=abi,
        bytecode=bytecode
    )

    print("\nDeploying EHRManagement...")

    deploy_tx = contract_factory.constructor().transact({
        "from": admin
    })

    deploy_receipt = w3.eth.wait_for_transaction_receipt(
        deploy_tx
    )

    if deploy_receipt.status != 1:
        raise RuntimeError("Contract deployment failed")

    contract_address = deploy_receipt.contractAddress

    print("Contract deployed:", contract_address)
    print("Deployment gas:", deploy_receipt.gasUsed)

    ehr = w3.eth.contract(
        address=contract_address,
        abi=abi
    )

    # Register patient
    print("\nRegistering patient...")

    registration_tx = ehr.functions.registerPatient().transact({
        "from": patient
    })

    registration_receipt = w3.eth.wait_for_transaction_receipt(
        registration_tx
    )

    if registration_receipt.status != 1:
        raise RuntimeError("Patient registration failed")

    print("Patient registered successfully.")

    # Generate five synthetic EHR hashes
    content_hashes = [
        Web3.keccak(text=f"PT068 synthetic EHR record {i}")
        for i in range(1, 6)
    ]

    # Submit all five records in ONE blockchain transaction
    print("\nSubmitting batch of five records...")

    batch_tx = ehr.functions.addRecordsBatch(
        content_hashes
    ).transact({
        "from": patient
    })

    batch_receipt = w3.eth.wait_for_transaction_receipt(
        batch_tx
    )

    if batch_receipt.status != 1:
        raise RuntimeError("Batch transaction failed")

    print("Batch submitted successfully.")
    print("Transaction hash:", Web3.to_hex(batch_receipt.transactionHash))
    print("Batch transaction gas:", batch_receipt.gasUsed)

    # Verify record count
    record_count = ehr.functions.recordCount(patient).call()

    print("\nBlockchain verification:")
    print("Records stored:", record_count)

    if record_count != 5:
        raise RuntimeError("Incorrect record count")

    # Verify every stored hash
    for record_id, expected_hash in enumerate(content_hashes, start=1):
        record = ehr.functions.getRecord(
            patient,
            record_id
        ).call({
            "from": patient
        })

        actual_hash = record[1]

        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Hash verification failed for record {record_id}"
            )

        print(f"Record {record_id}: hash verified")

    print("\nSUCCESS: Python deployed the contract,")
    print("registered the patient and submitted")
    print("five EHR records in one blockchain transaction.")


if __name__ == "__main__":
    main()
