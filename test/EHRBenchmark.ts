
import { expect } from "chai";
import { network } from "hardhat";

const { ethers } = await network.create();

describe("EHR Gas Benchmark", function () {

    it("Should compare individual uploads with batch uploads", async function () {

        const batchSizes = [5, 10, 20, 50];

        console.log("\n========== EHR GAS BENCHMARK ==========");
        console.log("Records | Individual Gas | Batch Gas | Gas Saved");
        console.log("----------------------------------------");

        for (const batchSize of batchSizes) {

            // Deploy separate contracts for a fair comparison.
            const [baselinePatient] = await ethers.getSigners();
            const [batchPatient] = await ethers.getSigners();

            const baselineEHR = await ethers.deployContract("EHRManagement");
            const batchEHR = await ethers.deployContract("EHRManagement");

            await baselineEHR.connect(baselinePatient).registerPatient();
            await batchEHR.connect(batchPatient).registerPatient();

            // Generate identical synthetic record data.
            const hashes = Array.from(
                { length: batchSize },
                (_, i) => ethers.keccak256(
                    ethers.toUtf8Bytes(`benchmark-record-${i + 1}`)
                )
            );

            const cids = Array.from(
                { length: batchSize },
                (_, i) => `benchmark-encrypted-cid-${i + 1}`
            );

            // Baseline: upload records individually.
            let individualGas = 0n;

            for (let i = 0; i < batchSize; i++) {

                const tx = await baselineEHR.connect(baselinePatient).addRecord(
                    hashes[i],
                    cids[i]
                );

                const receipt = await tx.wait();

                if (!receipt) {
                    throw new Error("Individual transaction receipt missing");
                }

                individualGas += receipt.gasUsed;
            }

            // Proposed: upload all records in one batch.
            const batchTx = await batchEHR.connect(batchPatient).addRecordsBatch(
                hashes,
                cids
            );

            const batchReceipt = await batchTx.wait();

            if (!batchReceipt) {
                throw new Error("Batch transaction receipt missing");
            }

            const batchGas = batchReceipt.gasUsed;
            const gasSaved = individualGas - batchGas;

            // Verify that both methods stored the same number of records.
            expect(
                await baselineEHR.recordCount(baselinePatient.address)
            ).to.equal(BigInt(batchSize));

            expect(
                await batchEHR.recordCount(batchPatient.address)
            ).to.equal(BigInt(batchSize));

            console.log(
                `${batchSize} | ${individualGas} | ${batchGas} | ${gasSaved}`
            );
        }

        console.log("========================================\n");
    });

});

