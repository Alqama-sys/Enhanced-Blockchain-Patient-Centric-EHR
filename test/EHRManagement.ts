
import { expect } from "chai";
import { network } from "hardhat";

const { ethers } = await network.create();

describe("EHRManagement", function () {

  async function deployEHR() {
    const [admin, patient, provider, unauthorizedUser] =
      await ethers.getSigners();

    const ehr = await ethers.deployContract("EHRManagement");

    return { ehr, admin, patient, provider, unauthorizedUser };
  }

  it("Should assign the contract deployer as admin", async function () {
    const { ehr, admin } = await deployEHR();

    expect(await ehr.admin()).to.equal(admin.address);
  });

  it("Should register a patient", async function () {
    const { ehr, patient } = await deployEHR();

    await expect(ehr.connect(patient).registerPatient())
      .to.emit(ehr, "PatientRegistered")
      .withArgs(patient.address);

    expect(await ehr.registeredPatients(patient.address)).to.equal(true);
  });

  it("Should allow admin to register a healthcare provider", async function () {
    const { ehr, admin, provider } = await deployEHR();

    await expect(ehr.connect(admin).registerProvider(provider.address))
      .to.emit(ehr, "ProviderRegistered")
      .withArgs(provider.address);

    expect(await ehr.registeredProviders(provider.address)).to.equal(true);
  });

  it("Should prevent non-admin users from registering providers", async function () {
    const { ehr, patient, provider } = await deployEHR();

    await expect(
      ehr.connect(patient).registerProvider(provider.address)
    ).to.be.revertedWith("Only admin");
  });

  it("Should reject a zero provider address", async function () {
    const { ehr, admin } = await deployEHR();

    await expect(
      ehr.connect(admin).registerProvider(ethers.ZeroAddress)
    ).to.be.revertedWith("Invalid provider address");
  });

  it("Should reject duplicate provider registration", async function () {
    const { ehr, admin, provider } = await deployEHR();

    await ehr.connect(admin).registerProvider(provider.address);

    await expect(
      ehr.connect(admin).registerProvider(provider.address)
    ).to.be.revertedWith("Provider already registered");
  });

  it("Should allow a patient to grant provider access", async function () {
    const { ehr, admin, patient, provider } = await deployEHR();

    await ehr.connect(patient).registerPatient();
    await ehr.connect(admin).registerProvider(provider.address);

    await expect(ehr.connect(patient).grantAccess(provider.address))
      .to.emit(ehr, "AccessGranted")
      .withArgs(patient.address, provider.address);

    expect(await ehr.hasAccess(patient.address, provider.address)).to.equal(true);
  });

  it("Should allow a patient to revoke provider access", async function () {
    const { ehr, admin, patient, provider } = await deployEHR();

    await ehr.connect(patient).registerPatient();
    await ehr.connect(admin).registerProvider(provider.address);
    await ehr.connect(patient).grantAccess(provider.address);

    await expect(ehr.connect(patient).revokeAccess(provider.address))
      .to.emit(ehr, "AccessRevoked")
      .withArgs(patient.address, provider.address);

    expect(await ehr.hasAccess(patient.address, provider.address)).to.equal(false);
  });

  it("Should add an EHR record using its content hash", async function () {
    const { ehr, patient } = await deployEHR();

    await ehr.connect(patient).registerPatient();

    const hash = ethers.keccak256(ethers.toUtf8Bytes("test-record"));

    await expect(ehr.connect(patient).addRecord(hash))
      .to.emit(ehr, "RecordAdded")
      .withArgs(patient.address, 1n, hash, patient.address);

    expect(await ehr.recordCount(patient.address)).to.equal(1n);

    const record = await ehr.connect(patient).getRecord(patient.address, 1);

    expect(record.recordId).to.equal(1n);
    expect(record.contentHash).to.equal(hash);
    expect(record.uploadedBy).to.equal(patient.address);
    expect(record.createdAt).to.be.greaterThan(0n);
  });

  it("Should allow an authorized provider to retrieve a record", async function () {
    const { ehr, admin, patient, provider } = await deployEHR();

    await ehr.connect(patient).registerPatient();
    await ehr.connect(admin).registerProvider(provider.address);
    await ehr.connect(patient).grantAccess(provider.address);

    const hash = ethers.keccak256(ethers.toUtf8Bytes("private-record"));

    await ehr.connect(patient).addRecord(hash);

    const record = await ehr.connect(provider).getRecord(patient.address, 1);

    expect(record.contentHash).to.equal(hash);
  });

  it("Should block an unauthorized provider from retrieving a record", async function () {
    const { ehr, patient, unauthorizedUser } = await deployEHR();

    await ehr.connect(patient).registerPatient();

    await ehr.connect(patient).addRecord(
      ethers.keccak256(ethers.toUtf8Bytes("record"))
    );

    await expect(
      ehr.connect(unauthorizedUser).getRecord(patient.address, 1)
    ).to.be.revertedWith("Access denied");
  });

  it("Should block a provider after access has been revoked", async function () {
    const { ehr, admin, patient, provider } = await deployEHR();

    await ehr.connect(patient).registerPatient();
    await ehr.connect(admin).registerProvider(provider.address);
    await ehr.connect(patient).grantAccess(provider.address);

    await ehr.connect(patient).addRecord(
      ethers.keccak256(ethers.toUtf8Bytes("record"))
    );

    await ehr.connect(patient).revokeAccess(provider.address);

    await expect(
      ehr.connect(provider).getRecord(patient.address, 1)
    ).to.be.revertedWith("Access denied");
  });

  it("Should reject duplicate patient registration", async function () {
    const { ehr, patient } = await deployEHR();

    await ehr.connect(patient).registerPatient();

    await expect(
      ehr.connect(patient).registerPatient()
    ).to.be.revertedWith("Patient already registered");
  });

  it("Should reject record creation by an unregistered user", async function () {
    const { ehr, patient } = await deployEHR();

    await expect(
      ehr.connect(patient).addRecord(
        ethers.keccak256(ethers.toUtf8Bytes("record"))
      )
    ).to.be.revertedWith("Patient not registered");
  });

  it("Should reject an empty content hash", async function () {
    const { ehr, patient } = await deployEHR();

    await ehr.connect(patient).registerPatient();

    await expect(
      ehr.connect(patient).addRecord(ethers.ZeroHash)
    ).to.be.revertedWith("Invalid content hash");
  });

});
