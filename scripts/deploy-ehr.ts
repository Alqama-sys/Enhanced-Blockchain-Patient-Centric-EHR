import { network } from "hardhat";

async function main() {
    const { ethers } = await network.create();

    const [admin, patient] = await ethers.getSigners();

    console.log("Deploying EHRManagement...");
    console.log("Admin:", admin.address);
    console.log("Patient:", patient.address);

    const EHRManagement = await ethers.getContractFactory(
        "EHRManagement"
    );

    const ehr = await EHRManagement.deploy();

    await ehr.waitForDeployment();

    const contractAddress = await ehr.getAddress();

    console.log("EHRManagement deployed at:", contractAddress);

    const registrationTx = await ehr.connect(patient).registerPatient();
    await registrationTx.wait();

    console.log("Patient registered successfully.");

    const isRegistered = await ehr.registeredPatients(patient.address);

    console.log("Patient registration verified:", isRegistered);
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
});