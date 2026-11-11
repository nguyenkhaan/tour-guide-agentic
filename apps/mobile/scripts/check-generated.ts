const generatedFiles = ["openapi.json", "src/api/generated/schema.ts"];

async function readGenerated(path: string): Promise<Uint8Array | null> {
  const file = Bun.file(path);
  return (await file.exists()) ? new Uint8Array(await file.arrayBuffer()) : null;
}

const before = await Promise.all(generatedFiles.map(readGenerated));
const generation = Bun.spawn(["bun", "run", "api:generate"], {
  stdout: "inherit",
  stderr: "inherit",
});
const exitCode = await generation.exited;
if (exitCode !== 0) {
  process.exit(exitCode);
}

const after = await Promise.all(generatedFiles.map(readGenerated));
const drifted = generatedFiles.filter((_, index) => {
  const oldValue = before[index];
  const newValue = after[index];
  return (
    oldValue === null ||
    newValue === null ||
    oldValue.length !== newValue.length ||
    oldValue.some((byte, position) => byte !== newValue[position])
  );
});

if (drifted.length > 0) {
  console.error(`Generated API contract drift: ${drifted.join(", ")}`);
  process.exit(1);
}

console.log("Generated API contract is up to date.");
