import { Agent } from "@cursor/sdk";

function parsePayload(argv) {
  const raw = argv[2];
  if (!raw) throw new Error("Missing JSON payload argument.");
  return JSON.parse(raw);
}

function extractTextFromEvent(event) {
  if (!event || typeof event !== "object") return "";
  const data = event.data ?? {};

  const candidates = [
    data.text,
    data.content,
    data.output_text,
    event.text,
    event.content,
  ];
  for (const value of candidates) {
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}

function mergeTextChunks(chunks) {
  return chunks.join("\n").trim();
}

async function run() {
  const payload = parsePayload(process.argv);
  const model = payload.model?.id ? payload.model : { id: "composer-2" };

  const createArgs = {
    apiKey: payload.apiKey,
    model,
  };

  if (payload.cloud && typeof payload.cloud === "object") {
    createArgs.cloud = payload.cloud;
  } else {
    createArgs.local = { cwd: payload.localCwd || process.cwd() };
  }

  const agent = await Agent.create(createArgs);
  const runResult = await agent.send(payload.prompt);
  const chunks = [];

  for await (const event of runResult.stream()) {
    const text = extractTextFromEvent(event);
    if (text) chunks.push(text);
  }

  const text = mergeTextChunks(chunks);
  process.stdout.write(JSON.stringify({ text, result: text || null }));
}

run().catch((error) => {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(message);
  process.exit(1);
});
