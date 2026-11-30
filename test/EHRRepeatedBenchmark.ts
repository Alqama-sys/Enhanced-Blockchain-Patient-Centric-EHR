import { expect } from "chai";
import { network } from "hardhat";
import { performance } from "node:perf_hooks";
import { writeFile } from "node:fs/promises";

const { ethers } = await network.create();

type Measurement = {
  batchSize: number;
  trial: number;
  method: string;
  latencyMs: number;
  gasUsed: number;
  transactions: number;
  throughput: number;
  executionOrder: string;
};

function average(values: number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function sampleStdDev(values: number[]): number {
  if (values.length < 2) return 0;

  const mean = average(values);
  const squaredDifferences = values.map(value => (value - mean) ** 2);

  return Math.sqrt(
    squaredDifferences.reduce((sum, value) => sum + value, 0) /
    (values.length - 1)
  );
}

async function verifyRecords(
  contract: any,
  patientAddress: string,
  hashes: string[],
) {
  expect(await contract.recordCount(patientAddress)).to.equal(
    BigInt(hashes.length)
  );

  for (let i = 0; i < hashes.length; i++) {
    const record = await contract.getRecord(
      patientAddress,
      BigInt(i + 1)
    );

    expect(record[1].toLowerCase()).to.equal(hashes[i].toLowerCase());
  }
}

describe("Repeated EHR Performance Benchmark", function () {
  this.timeout(0);

  it("compares individual and batch uploads over repeated trials", async function () {
    const batchSizes = [5, 10, 20, 50];
    const measuredTrials = 10;
    const allMeasurements: Measurement[] = [];

    console.log("\n========== REPEATED EHR BENCHMARK ==========");
    console.log("Warm-up: 1 per batch size");
    console.log(`Measured trials: ${measuredTrials} per batch size`);
    console.log("Batch sizes: 5, 10, 20, 50");
    console.log("---------------------------------------------");

    const [patient] = await ethers.getSigners();

    async function executeTrial(
      batchSize: number,
      trialNumber: number,
      measured: boolean,
      executionOrder: string,
    ) {
      const individualEHR = await ethers.deployContract("EHRManagement");
      const batchEHR = await ethers.deployContract("EHRManagement");

      await individualEHR.connect(patient).registerPatient();
      await batchEHR.connect(patient).registerPatient();

      const hashes = Array.from(
        { length: batchSize },
        (_, i) => ethers.keccak256(
          ethers.toUtf8Bytes(
            `repeated-benchmark-${batchSize}-${trialNumber}-${i + 1}`
          )
        )
      );

      let individualMeasurement: Measurement;
      let batchMeasurement: Measurement;

      const uploadIndividual = async (): Promise<Measurement> => {
        let totalGas = 0n;
        const start = performance.now();

        for (const hash of hashes) {
          const tx = await individualEHR.connect(patient).addRecord(hash);
          const receipt = await tx.wait();

          if (!receipt) {
            throw new Error("Individual transaction receipt missing");
          }

          totalGas += receipt.gasUsed;
        }

        const elapsed = performance.now() - start;

        return {
          batchSize,
          trial: trialNumber,
          method: "Individual",
          latencyMs: elapsed,
          gasUsed: Number(totalGas),
          transactions: batchSize,
          throughput: batchSize / (elapsed / 1000),
          executionOrder,
        };
      };

      const uploadBatch = async (): Promise<Measurement> => {
        const start = performance.now();

        const tx = await batchEHR.connect(patient).addRecordsBatch(hashes);
        const receipt = await tx.wait();

        if (!receipt) {
          throw new Error("Batch transaction receipt missing");
        }

        const elapsed = performance.now() - start;

        return {
          batchSize,
          trial: trialNumber,
          method: "Batch",
          latencyMs: elapsed,
          gasUsed: Number(receipt.gasUsed),
          transactions: 1,
          throughput: batchSize / (elapsed / 1000),
          executionOrder,
        };
      };

      if (executionOrder === "Individual-first") {
        individualMeasurement = await uploadIndividual();
        batchMeasurement = await uploadBatch();
      } else {
        batchMeasurement = await uploadBatch();
        individualMeasurement = await uploadIndividual();
      }

      // Verify record counts and every stored hash for both methods.
      await verifyRecords(
        individualEHR,
        patient.address,
        hashes
      );

      await verifyRecords(
        batchEHR,
        patient.address,
        hashes
      );

      if (measured) {
        allMeasurements.push(individualMeasurement!);
        allMeasurements.push(batchMeasurement!);
      }

      return { individualMeasurement, batchMeasurement };
    }

    for (const batchSize of batchSizes) {
      console.log(`\nBatch size: ${batchSize}`);

      // One unrecorded warm-up trial.
      await executeTrial(
        batchSize,
        0,
        false,
        "Individual-first"
      );

      console.log("Warm-up completed and verified.");

      for (let trial = 1; trial <= measuredTrials; trial++) {
        const order =
          trial % 2 === 1
            ? "Individual-first"
            : "Batch-first";

        await executeTrial(
          batchSize,
          trial,
          true,
          order
        );

        console.log(`Trial ${trial}/${measuredTrials} completed and verified.`);
      }
    }

    // Build summary CSV.
    const summaryRows: string[] = [
      "Batch_Size,Method,Trials,Average_Latency_ms,StdDev_Latency_ms,Average_Gas_Used,StdDev_Gas_Used,Average_Throughput_Records_Per_Second,Blockchain_Transactions_Per_Trial"
    ];

    for (const batchSize of batchSizes) {
      for (const method of ["Individual", "Batch"]) {
        const samples = allMeasurements.filter(
          item =>
            item.batchSize === batchSize &&
            item.method === method
        );

        const latencies = samples.map(item => item.latencyMs);
        const gasValues = samples.map(item => item.gasUsed);
        const throughputs = samples.map(item => item.throughput);

        summaryRows.push([
          batchSize,
          method,
          samples.length,
          average(latencies).toFixed(3),
          sampleStdDev(latencies).toFixed(3),
          average(gasValues).toFixed(2),
          sampleStdDev(gasValues).toFixed(2),
          average(throughputs).toFixed(2),
          samples[0].transactions,
        ].join(","));
      }
    }

    // Build raw trial CSV.
    const trialRows: string[] = [
      "Batch_Size,Trial,Method,Latency_ms,Gas_Used,Transactions,Throughput_Records_Per_Second,Execution_Order"
    ];

    for (const item of allMeasurements) {
      trialRows.push([
        item.batchSize,
        item.trial,
        item.method,
        item.latencyMs.toFixed(3),
        item.gasUsed,
        item.transactions,
        item.throughput.toFixed(2),
        item.executionOrder,
      ].join(","));
    }

    await writeFile(
      "results/repeated_benchmark_summary.csv",
      summaryRows.join("\n") + "\n",
      "utf8"
    );

    await writeFile(
      "results/repeated_benchmark_trials.csv",
      trialRows.join("\n") + "\n",
      "utf8"
    );

    console.log("\n========== BENCHMARK SUMMARY ==========");
    console.log(summaryRows.join("\n"));
    console.log("\nBoth new CSV files have been written.");
    console.log("=======================================\n");

    expect(allMeasurements.length).to.equal(
      batchSizes.length * measuredTrials * 2
    );
  });
});
