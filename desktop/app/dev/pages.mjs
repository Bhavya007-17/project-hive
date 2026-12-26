// Checks a message against its shared page (JSON Schema), with the same Ajv set-up as tools/check-contracts.mjs.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import Ajv from "ajv/dist/2020.js";

const OWNERS = ["package", "onboarding", "perception", "executive", "gateway"];
const PREFIX = "https://hive.local/";
const contracts = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../contracts");

const readJson = (file) => JSON.parse(fs.readFileSync(file, "utf8"));

const lists = new Map();
for (const owner of OWNERS) {
  const file = path.join(contracts, owner, "lists.json");
  if (!fs.existsSync(file)) continue;
  for (const [name, list] of Object.entries(readJson(file))) {
    lists.set(`${owner}:${name}`, new Set(list.values.map((v) => v.value)));
  }
}

const ajv = new Ajv({
  allErrors: true,
  strict: true,
  strictRequired: false,
  strictTypes: "log",
  allowUnionTypes: true,
  logger: { log() {}, warn() {}, error: (message) => console.error(message) },
});
for (const keyword of ["x-from", "x-to", "x-carrier", "x-label", "x-src", "x-why", "x-note", "x-task"]) ajv.addKeyword({ keyword });
ajv.addKeyword({
  keyword: "x-list",
  type: "string",
  error: { message: (cxt) => `is not in the list ${cxt.schema}` },
  validate: (name, value) => lists.get(name)?.has(value) ?? false,
});

export const schemas = new Map();
const byFile = new Map();
for (const owner of OWNERS) {
  const dir = path.join(contracts, owner);
  for (const file of fs.readdirSync(dir).filter((f) => f.endsWith(".schema.json")).sort()) {
    const schema = readJson(path.join(dir, file));
    const id = schema.$id.slice(PREFIX.length);
    schemas.set(id, schema);
    byFile.set(`${owner}/${file.replace(".schema.json", "")}`, id);
    ajv.addSchema(schema);
  }
}

function said(errors) {
  return (errors ?? [])
    .slice(0, 3)
    .map((e) => `${e.instancePath || "/"} ${e.message}${e.params?.additionalProperty ? ` (${e.params.additionalProperty})` : ""}`)
    .join("; ");
}

export function checkPage(body, schemaId = body?.schema) {
  const validate = schemaId ? ajv.getSchema(PREFIX + schemaId) : undefined;
  if (!validate) throw new Error(`There is no shared page "${schemaId}".`);
  if (!validate(body)) throw new Error(`The message does not fit ${schemaId}: ${said(validate.errors)}`);
  return body;
}

export function exampleSchemaId(owner, fileName) {
  const key = path.basename(fileName, ".json").split("--")[0];
  const id = byFile.get(`${owner}/${key}`);
  if (!id) throw new Error(`There is no shared page for the example "${owner}/${fileName}".`);
  return id;
}
