// The form that hands a robot's files to the Composer. What is missing is marked, never made up.
import { useId, useState } from "react";
import { startRun } from "../api/composer.js";
import { useAction } from "../api/useAction.js";
import { label, means, values } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card, SectionHead } from "../ui/Section.jsx";
import { buildIntake, requiredKinds, unansweredKinds } from "./intake.js";

const KIND = "onboarding:input_kind";
const kindName = (kind) => label(KIND, kind);

function Text({ name, hint, value, onChange, mono = true }) {
  const id = useId();
  return (
    <div className="min-w-0">
      <label className="block text-[14px] font-medium" htmlFor={id}>
        {name}
      </label>
      <input
        aria-describedby={hint ? `${id}-hint` : undefined}
        autoComplete="off"
        className={`field mt-1 w-full px-3 ${mono ? "font-mono text-[14px]" : ""}`}
        id={id}
        onChange={(event) => onChange(event.target.value)}
        spellCheck={false}
        value={value}
      />
      {hint && (
        <p className="mt-1 text-[13px] text-muted" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

function Select({ name, value, onChange, children }) {
  const id = useId();
  return (
    <div className="min-w-0">
      <label className="block text-[14px] font-medium" htmlFor={id}>
        {name}
      </label>
      <select className="field mt-1 w-full px-3" id={id} onChange={(event) => onChange(event.target.value)} value={value}>
        {children}
      </select>
    </div>
  );
}

function Check({ checked, onChange, children }) {
  return (
    <label className="flex items-start gap-2 text-[14px]">
      <input checked={checked} className="mt-1 size-4 accent-coral" onChange={(event) => onChange(event.target.checked)} type="checkbox" />
      <span>{children}</span>
    </label>
  );
}

function InputRow({ row, number, onChange, onRemove }) {
  const fileId = useId();
  return (
    <li aria-label={`File ${number}`} className="space-y-3 rounded-xl border border-line p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Select name="What is it?" onChange={(kind) => onChange({ kind })} value={row.kind}>
          {values(KIND).map(({ value }) => (
            <option key={value} value={value}>
              {kindName(value)}
            </option>
          ))}
        </Select>
        <Select name="Where is it?" onChange={(from) => onChange({ from })} value={row.from}>
          <option value="repo">In the repository</option>
          <option value="computer">On this computer</option>
        </Select>
      </div>
      <p className="text-[13px] text-muted">{means(KIND, row.kind)}</p>
      {row.from === "repo" ? (
        <Text name="Path in the repository" onChange={(path) => onChange({ path })} value={row.path} />
      ) : (
        <div>
          <label className="block text-[14px] font-medium" htmlFor={fileId}>
            File
          </label>
          <input
            className="mt-1 block w-full text-[14px] text-muted"
            id={fileId}
            onChange={(event) => onChange({ file: event.target.files[0] ?? null })}
            type="file"
          />
        </div>
      )}
      {row.kind === "urdf" && (
        <Text hint="Only for a xacro file. Put a space between two." name="Arguments, name:=value" onChange={(args) => onChange({ args })} value={row.args} />
      )}
      <Button kind="quiet" onClick={onRemove}>
        Remove
      </Button>
    </li>
  );
}

const emptyRow = (id, kind) => ({ id, kind, from: "repo", path: "", file: null, args: "" });
const NO_FIRMWARE = { autopilot: "px4", version: "", build_target: "", airframe: "" };
const lines = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean);

function Firmware({ value, onChange }) {
  const set = (name) => (text) => onChange({ ...value, [name]: text });
  return (
    <Card title="Firmware">
      <p className="mb-3 text-[14px] text-muted">Leave it empty if you do not know it. Then the drone cannot fly yet.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Select name="Autopilot" onChange={set("autopilot")} value={value.autopilot}>
          <option value="px4">PX4</option>
          <option value="ardupilot">ArduPilot</option>
        </Select>
        <Text name="Version" onChange={set("version")} value={value.version} />
        <Text name="Build target" onChange={set("build_target")} value={value.build_target} />
        <Text name="Airframe" onChange={set("airframe")} value={value.airframe} />
      </div>
    </Card>
  );
}

function Commands({ form, set }) {
  return (
    <Card title="How Hive may command it">
      <p className="mb-3 text-[14px] text-muted">While one of the first three answers is missing, Hive reads the robot and sends no commands.</p>
      <div className="space-y-3">
        <Text
          hint="The topic or port that takes movement commands, such as /cmd_vel."
          name="Command entry"
          onChange={(entry) => set({ entry })}
          value={form.entry}
        />
        <Check checked={form.noKeys} onChange={(noKeys) => set({ noKeys })}>
          The link to the robot uses no security keys
        </Check>
        <Check checked={form.noOthers} onChange={(noOthers) => set({ noOthers })}>
          Nothing else can command the robot
        </Check>
        {!form.noOthers && <Others onChange={(others) => set({ others })} value={form.others} />}
        <Text hint="Can follow later." name="Address of its Wi-Fi radio" onChange={(mac) => set({ mac })} value={form.mac} />
      </div>
    </Card>
  );
}

function Others({ value, onChange }) {
  const id = useId();
  return (
    <div>
      <label className="block text-[14px] font-medium" htmlFor={id}>
        What else can command it, one per line
      </label>
      <textarea
        className="field mt-1 w-full px-3 py-2"
        id={id}
        onChange={(event) => onChange(event.target.value)}
        placeholder="radio of the safety pilot"
        rows={2}
        value={value}
      />
    </div>
  );
}

function firstForm(robotId) {
  return {
    robotId,
    repo: "",
    commit: "",
    rows: [emptyRow(1, "code")],
    notProvided: [],
    drone: null,
    firmware: NO_FIRMWARE,
    entry: "",
    noKeys: false,
    noOthers: false,
    others: "",
    mac: "",
  };
}

/** The fields of buildIntake(), from what stands in the form. */
function intakeOf(form, hasFirmware) {
  const others = lines(form.others);
  return {
    robotId: form.robotId,
    files: form.rows.map((row) => ({
      kind: row.kind,
      ...(row.from === "repo" ? { path: row.path } : { file: row.file }),
      xacroArgs: row.args.split(/\s+/).filter(Boolean),
    })),
    repo: form.repo,
    commit: form.commit,
    firmware: hasFirmware ? form.firmware : undefined,
    commandEntry: form.entry,
    otherSources: form.noOthers ? [] : others.length ? others : undefined,
    notProvided: form.notProvided.filter((kind) => requiredKinds(hasFirmware).includes(kind)),
    mac: form.mac,
    security: form.noKeys ? "none" : undefined,
  };
}

/** robotId fills in the id when a robot is added again. onStarted(run) */
export function AddRobot({ robotId = "", onStarted }) {
  const [form, setForm] = useState(() => firstForm(robotId));
  const { run, busy, error, clear } = useAction();
  const set = (patch) => setForm((was) => ({ ...was, ...patch }));
  const hasFirmware = form.drone ?? form.robotId.trim().startsWith("drone-");
  const missing = unansweredKinds({ files: form.rows, notProvided: form.notProvided, hasFirmware });
  const wanted = requiredKinds(hasFirmware).filter((kind) => !form.rows.some((row) => row.kind === kind));

  const setRow = (id, patch) => set({ rows: form.rows.map((row) => (row.id === id ? { ...row, ...patch } : row)) });
  const addRow = () => {
    const id = Math.max(0, ...form.rows.map((row) => row.id)) + 1;
    set({ rows: [...form.rows, emptyRow(id, missing[0] ?? wanted[0] ?? "user_doc")] });
  };
  const mark = (kind, on) => set({ notProvided: on ? [...form.notProvided, kind] : form.notProvided.filter((entry) => entry !== kind) });

  const start = () =>
    run(async () => {
      const started = await startRun(await buildIntake(intakeOf(form, hasFirmware)));
      onStarted?.(started);
    });

  return (
    <div className="space-y-4">
      <SectionHead title={robotId ? `Add ${robotId} again` : "Add a robot"} />
      <p className="text-[14px] text-warn">
        Take keys and passwords out of the files. If one is found, its place is shown, never its value.
      </p>
      <Card title="Robot">
        <div className="space-y-3">
          <Text
            hint="Small letters, a dash and two digits, such as rover-01. It keeps this id for good."
            name="Robot id"
            onChange={(id) => set({ robotId: id })}
            value={form.robotId}
          />
          <Check checked={hasFirmware} onChange={(drone) => set({ drone })}>
            It is a drone with a flight controller
          </Check>
        </div>
      </Card>
      <Card title="Files">
        <div className="grid gap-3 sm:grid-cols-2">
          <Text name="Repository" onChange={(repo) => set({ repo })} value={form.repo} />
          <Text hint="All 40 characters." name="Commit" onChange={(commit) => set({ commit })} value={form.commit} />
        </div>
        <ul className="mt-4 space-y-3">
          {form.rows.map((row, i) => (
            <InputRow
              key={row.id}
              number={i + 1}
              onChange={(patch) => setRow(row.id, patch)}
              onRemove={() => set({ rows: form.rows.filter((entry) => entry.id !== row.id) })}
              row={row}
            />
          ))}
        </ul>
        <div className="mt-3">
          <Button onClick={addRow}>Add a file</Button>
        </div>
        {wanted.length > 0 && (
          <fieldset className="mt-4 space-y-2">
            <legend className="mb-2 text-[14px] font-medium">What do you not have? Each becomes a gap.</legend>
            {wanted.map((kind) => (
              <Check checked={form.notProvided.includes(kind)} key={kind} onChange={(on) => mark(kind, on)}>
                {kindName(kind)} not provided
              </Check>
            ))}
          </fieldset>
        )}
      </Card>
      {hasFirmware && <Firmware onChange={(firmware) => set({ firmware })} value={form.firmware} />}
      <Commands form={form} set={set} />
      <ActionError error={error} onClose={clear} />
      <Button
        busy={busy}
        disabled={missing.length > 0}
        kind="primary"
        onClick={start}
        reason={`Add these or mark them as not provided: ${missing.map(kindName).join(", ")}.`}
      >
        Start reading
      </Button>
    </div>
  );
}
