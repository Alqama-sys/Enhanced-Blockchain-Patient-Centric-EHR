
import { expect } from "chai";
import { network } from "hardhat";

const { ethers } = await network.create();

describe("EHR Batch Management", function () {

    async function deployEHR() {
        const [patient, provider, unauthorizedUser] =
            await ethers.getSigners();

        const ehr = await ethers.deployContract("EHRManagement");

        await ehr.connect(patient).registerPatient();

        return { ehr, patient, provider, unauthorizedUser };
    }

    it("Should upload 5 EHR records in one transaction", async function () {
        const { ehr, patient } = await deployEHR();

        const hashes = Array.from(
            { length: 5 },
            (_, i) => ethers.keccak256(
                ethers.toUtf8Bytes(`record-${i + 1}`)
            )
        );

        const cids = Array.from(
            { length: 5 },
            (_, i) => `encrypted-cid-${i + 1}`
        );

        await expect(
            ehr.connect(patient).addRecordsBatch(hashes, cids)
        ).to.emit(ehr, "RecordAdded");

        expect(await ehr.recordCount(patient.address)).to.equal(5n);

        for (let i = 0; i < 5; i++) {
            const record = await ehr.connect(patient).getRecord(
                patient.address,
                i + 1
            );

            expect(record[1]).to.equal(hashes[i]);
            expect(record[2]).to.equal(cids[i]);
        }
    });

    it("Should reject an empty batch", async function () {
        const { ehr, patient } = await deployEHR();

        await expect(
            ehr.connect(patient).addRecordsBatch([], [])
        ).to.be.revertedWith("Batch cannot be empty");
    });

    it("Should reject mismatched array lengths", async function () {
        const { ehr, patient } = await deployEHR();

        const hashes = [
            ethers.keccak256(ethers.toUtf8Bytes("record-1"))
        ];

        await expect(
            ehr.connect(patient).addRecordsBatch(
                hashes,
                []
            )
        ).to.be.revertedWith("Array length mismatch");
    });

    it("Should reject an invalid hash and revert the entire batch", async function () {
        const { ehr, patient } = await deployEHR();

        const hashes = [
            ethers.keccak256(ethers.toUtf8Bytes("valid-record")),
            ethers.ZeroHash
        ];

        const cids = [
            "encrypted-cid-1",
            "encrypted-cid-2"
        ];

        await expect(
            ehr.connect(patient).addRecordsBatch(hashes, cids)
        ).to.be.revertedWith("Invalid content hash");

        expect(await ehr.recordCount(patient.address)).to.equal(0n);
    });

    it("Should reject an empty encrypted CID and revert the entire batch", async function () {
        const { ehr, patient } = await deployEHR();

        const hashes = [
            ethers.keccak256(ethers.toUtf8Bytes("record-1")),
            ethers.keccak256(ethers.toUtf8Bytes("record-2"))
        ];

        const cids = [
            "encrypted-cid-1",
            ""
        ];

        await expect(
            ehr.connect(patient).addRecordsBatch(hashes, cids)
        ).to.be.revertedWith("Encrypted CID required");

        expect(await ehr.recordCount(patient.address)).to.equal(0n);
    });

    it("Should reject a batch containing more than 50 records", async function () {
        const { ehr, patient } = await deployEHR();

        const hashes = Array.from(
            { length: 51 },
            (_, i) => ethers.keccak256(
                ethers.toUtf8Bytes(`record-${i + 1}`)
            )
        );

        const cids = Array.from(
            { length: 51 },
            (_, i) => `encrypted-cid-${i + 1}`
        );

        await expect(
            ehr.connect(patient).addRecordsBatch(hashes, cids)
        ).to.be.revertedWith("Batch size exceeds limit");

        expect(await ehr.recordCount(patient.address)).to.equal(0n);
    });

    it("Should reject batch uploads from an unregistered user", async function () {
        const { ehr, unauthorizedUser } = await deployEHR();

        const hashes = [
            ethers.keccak256(ethers.toUtf8Bytes("record-1"))
        ];

        const cids = ["encrypted-cid-1"];

        await expect(
            ehr.connect(unauthorizedUser).addRecordsBatch(hashes, cids)
        ).to.be.revertedWith("Patient not registered");
    });

    // Test different batch sizes.
    for (const batchSize of [5, 10, 20, 50]) {

        it(`Should upload ${batchSize} EHR records in one transaction`, async function () {

            const { ehr, patient } = await deployEHR();

            const hashes = Array.from(
                { length: batchSize },
                (_, i) => ethers.keccak256(
                    ethers.toUtf8Bytes(`batch-${batchSize}-record-${i + 1}`)
                )
            );

            const cids = Array.from(
                { length: batchSize },
                (_, i) => `encrypted-cid-${batchSize}-${i + 1}`
            );

            const tx = await ehr.connect(patient).addRecordsBatch(
                hashes,
                cids
            );

            await tx.wait();

            expect(
                await ehr.recordCount(patient.address)
            ).to.equal(BigInt(batchSize));

        });
    }

});

