
import { expect } from "chai";
import { network } from "hardhat";
import { performance } from "node:perf_hooks";

const { ethers } = await network.create();

describe("EHR Performance Benchmark", function () {

    it("Should compare upload time and throughput", async function () {

        const batchSizes = [5, 10, 20, 50];
        const trials = 3;

        console.log("\n========== EHR PERFORMANCE BENCHMARK ==========");
        console.log("Records | Method | Avg Time (ms) | Throughput (records/sec)");
        console.log("------------------------------------------------");

        for (const batchSize of batchSizes) {

            let individualTotalTime = 0;
            let batchTotalTime = 0;

            for (let trial = 0; trial < trials; trial++) {

                const [patient] = await ethers.getSigners();

                // Deploy contracts outside the measurement period.
                const individualEHR = await ethers.deployContract("EHRManagement");
                const batchEHR = await ethers.deployContract("EHRManagement");

                await individualEHR.connect(patient).registerPatient();
                await batchEHR.connect(patient).registerPatient();

                const hashes = Array.from(
                    { length: batchSize },
                    (_, i) => ethers.keccak256(
                        ethers.toUtf8Bytes(`performance-${batchSize}-${i + 1}`)
                    )
                );

                const cids = Array.from(
                    { length: batchSize },
                    (_, i) => `performance-encrypted-cid-${i + 1}`
                );

                // Measure individual upload workload.
                const individualStart = performance.now();

                for (let i = 0; i < batchSize; i++) {

                    const tx = await individualEHR.connect(patient).addRecord(
                        hashes[i],
                        cids[i]
                    );

                    await tx.wait();
                }

                const individualEnd = performance.now();

                individualTotalTime += individualEnd - individualStart;

                // Measure batch upload workload.
                const batchStart = performance.now();

                const batchTx = await batchEHR.connect(patient).addRecordsBatch(
                    hashes,
                    cids
                );

                await batchTx.wait();

                const batchEnd = performance.now();

                batchTotalTime += batchEnd - batchStart;

                // Verify both methods stored the expected records.
                expect(
                    await individualEHR.recordCount(patient.address)
                ).to.equal(BigInt(batchSize));

                expect(
                    await batchEHR.recordCount(patient.address)
                ).to.equal(BigInt(batchSize));
            }

            const averageIndividualTime = individualTotalTime / trials;
            const averageBatchTime = batchTotalTime / trials;

            const individualThroughput =
                batchSize / (averageIndividualTime / 1000);

            const batchThroughput =
                batchSize / (averageBatchTime / 1000);

            console.log(
                `${batchSize} | Individual | ${averageIndividualTime.toFixed(2)} | ${individualThroughput.toFixed(2)}`
            );

            console.log(
                `${batchSize} | Batch | ${averageBatchTime.toFixed(2)} | ${batchThroughput.toFixed(2)}`
            );
        }

        console.log("================================================\n");
    });

});

