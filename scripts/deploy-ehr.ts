
import { network } from "hardhat";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const IPFS_CID =
    "Qmedm7jk8HS26W2ypUZwjc3nades3kYqF78Ajnp8rzEhzW";

async function main() {
    const { ethers } = await network.create();

    const [admin, patient] = await ethers.getSigners();

    console.log("Deploying EHRManagement...");
    console.log("Admin:", admin.address);
    console.log("Patient:", patient.address);

    // Deploy smart contract
    const EHRManagement = await ethers.getContractFactory(
        "EHRManagement"
    );

    const ehr = await EHRManagement.deploy();
    await ehr.waitForDeployment();

    const contractAddress = await ehr.getAddress();

    console.log("EHRManagement deployed at:", contractAddress);

    // Register patient
    const registrationTx = await ehr.connect(patient).registerPatient();
    await registrationTx.wait();

    console.log("Patient registered successfully.");

    // Read original encrypted file
    const originalFile = await readFile(
        new URL("../data/record_001.enc", import.meta.url)
    );

    console.log("Original encrypted file loaded.");

    // Retrieve encrypted file from IPFS
    const ipfsFile = execFileSync("ipfs", ["cat", IPFS_CID]);

    console.log("Encrypted file retrieved from IPFS.");

    // Compare original and retrieved files
    const filesMatch = originalFile.equals(ipfsFile);

    console.log("IPFS file comparison:", filesMatch);

    if (!filesMatch) {
        throw new Error("IPFS file integrity verification failed.");
    }

    // Calculate SHA-256 from IPFS-retrieved file
    const hash = createHash("sha256")
        .update(ipfsFile)
        .digest("hex");

    const contentHash = `0x${hash}`;

    console.log("SHA-256 hash:", contentHash);

    // Store hash on blockchain
    const addRecordTx = await ehr.connect(patient).addRecord(contentHash);
    await addRecordTx.wait();

    console.log("EHR record stored on blockchain.");

    // Retrieve blockchain record
    const record = await ehr.connect(patient).getRecord(
        patient.address,
        1
    );

    console.log("Retrieved record ID:", record.recordId.toString());
    console.log("Retrieved content hash:", record.contentHash);

    // Verify blockchain hash
    const verified =
        record.contentHash.toLowerCase() === contentHash.toLowerCase();

    console.log("Blockchain hash verification:", verified);

    if (!verified) {
        throw new Error("Blockchain hash verification failed.");
    }

    console.log(
        "SUCCESS: IPFS retrieval and blockchain integrity verification completed."
    );
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
