
import { network } from "hardhat";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";

async function main() {
    const { ethers } = await network.create();

    const [admin, patient] = await ethers.getSigners();

    console.log("Deploying EHRManagement...");
    console.log("Admin:", admin.address);
    console.log("Patient:", patient.address);

    // Deploy the smart contract
    const EHRManagement = await ethers.getContractFactory(
        "EHRManagement"
    );

    const ehr = await EHRManagement.deploy();
    await ehr.waitForDeployment();

    const contractAddress = await ehr.getAddress();

    console.log("EHRManagement deployed at:", contractAddress);

    // Register the patient
    const registrationTx = await ehr.connect(patient).registerPatient();
    await registrationTx.wait();

    console.log("Patient registered successfully.");

    const isRegistered = await ehr.registeredPatients(patient.address);
    console.log("Patient registration verified:", isRegistered);

    // Read the encrypted EHR file
    const encryptedFile = await readFile(
        new URL("../data/record_001.enc", import.meta.url)
    );

    // Calculate SHA-256 hash of the encrypted file
    const hash = createHash("sha256")
        .update(encryptedFile)
        .digest("hex");

    const contentHash = `0x${hash}`;

    console.log("Encrypted EHR file loaded successfully.");
    console.log("SHA-256 hash:", contentHash);

    // Store the hash on the blockchain
    const addRecordTx = await ehr.connect(patient).addRecord(contentHash);
    await addRecordTx.wait();

    console.log("EHR record stored successfully.");

    // Verify record count
    const count = await ehr.recordCount(patient.address);
    console.log("Patient record count:", count.toString());

    // Retrieve the record as the patient
    const record = await ehr.connect(patient).getRecord(
        patient.address,
        1
    );

    console.log("Retrieved record ID:", record.recordId.toString());
    console.log("Retrieved content hash:", record.contentHash);
    console.log("Uploaded by:", record.uploadedBy);

    // Verify hash integrity
    const verified =
        record.contentHash.toLowerCase() === contentHash.toLowerCase();

    console.log("Record hash verification:", verified);

    if (!verified) {
        throw new Error("EHR record hash verification failed.");
    }

    console.log("SUCCESS: Encrypted EHR hash stored and verified.");
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
