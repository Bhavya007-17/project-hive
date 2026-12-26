// The review before anything moves: what the Composer found, pane by pane, and the first decision.
import { useEffect, useId, useState } from "react";
import { getBundle, getFile, getTestPlan, sendReview } from "../api/composer.js";
import { useRuns } from "../api/hooks.js";
import { useAction } from "../api/useAction.js";
import { useRequest } from "../api/useRequest.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { SectionHead } from "../ui/Section.jsx";
import { FactsPane } from "./FactsPane.jsx";
import { GapsPane } from "./GapsPane.jsx";
import { LimitsPane } from "./LimitsPane.jsx";
import { RemotePane } from "./RemotePane.jsx";
import { ReviewItems, Warnings } from "./ReviewItems.jsx";
import { SkillsPane } from "./SkillsPane.jsx";
import { StreamsPane } from "./StreamsPane.jsx";
import { openItems, paneOf, PANES, reviewDecision, shortHash, stepCaps } from "./reviewModel.js";

const TIER = { 1: "Nothing moves", 2: "Small motion", 3: "Whole skill" };

function TestPlan({ plan }) {
  return (
    <ol className="rounded-2xl border border-line bg-card px-4 py-1">
      {plan.tests.map((test) => (
        <li className="border-t border-line py-3 first:border-t-0" key={test.test_id}>
          <h4 className="font-semibold">{means("onboarding:test_kind", test.kind)}</h4>
          <p className="text-[13px] text-faint">
            {TIER[test.tier] ?? "Kind of motion not reported"}, {test.test_id}, with {test.robot_id}
            {test.observer && `, measured by ${test.observer}`}
            {test.pilot && ", with a safety pilot"}
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-[14px]">
            {test.steps.map((step, i) => {
              const caps = stepCaps(step);
              return (
                <li key={i}>
                  {step.says} {caps && <span className="text-muted">({caps})</span>}
                </li>
              );
            })}
          </ul>
          {test.deferred && <p className="mt-1 text-[14px] text-warn">Waits for {test.deferred.robot_id}. {test.deferred.says}</p>}
          {test.skills.length > 0 && (
            <p className="mt-1 text-[14px] text-muted">
              If it fails, these skills go: {test.skills.map((skill) => label("package:skill", skill)).join(", ")}.
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}

function PaneList({ pane, viewed, counts, onOpen }) {
  return (
    <nav aria-label="Parts of the review" className="flex flex-wrap gap-1 lg:flex-col">
      {PANES.map(({ id, title }) => (
        <button
          aria-current={pane === id ? "true" : undefined}
          className={`flex min-h-10 items-center gap-2 rounded-lg px-3 text-left text-[15px] ${
            pane === id ? "bg-raised font-semibold" : "text-muted hover:bg-raised hover:text-ink"
          }`}
          key={id}
          onClick={() => onOpen(id)}
          type="button"
        >
          {title}
          {counts[id] > 0 && <span className="font-mono text-[13px] text-warn">{counts[id]}</span>}
          {viewed.has(id) && <span className="text-[13px] font-normal text-faint lg:ml-auto">viewed</span>}
        </button>
      ))}
    </nav>
  );
}

function RejectDialog({ robotId, busy, off, error, onReject, onClose }) {
  const id = useId();
  const [says, setSays] = useState("");
  return (
    <Dialog
      actions={
        <>
          <Button onClick={onClose}>Keep reviewing</Button>
          <Button busy={busy} disabled={off !== null || !says.trim()} kind="danger" onClick={() => onReject(says)} reason={off ?? "Say why first."}>
            Reject and end the run
          </Button>
        </>
      }
      onClose={onClose}
      title={`Reject ${robotId}?`}
    >
      <p className="mb-3 text-muted">The run ends. Add the robot again with better files.</p>
      <label className="block font-medium" htmlFor={id}>
        Why?
      </label>
      <textarea className="field mt-1 w-full px-3 py-2" id={id} onChange={(event) => setSays(event.target.value)} rows={3} value={says} />
      <div className="mt-3">
        <ActionError error={error} />
      </div>
    </Dialog>
  );
}

/** Why "Approve" is off, or null. */
function whyNoApproval({ bundle, plan, pkg, run, unsent }) {
  if (bundle.plan_hash !== plan.plan_hash || (run.plan_hash && run.plan_hash !== plan.plan_hash)) return "The newest version is loading.";
  if (!pkg) return "The description of the robot is not loaded.";
  if (bundle.questions.length > 0) return "Answer the open questions first.";
  if (unsent) return "Send your answers first.";
  return null;
}

/* One bundle on the table. Another bundle gets a fresh desk, so no answer moves over to it. */
function Desk({ run, bundle, plan, pkg, pane, onPane, down, old, onSent, onStale }) {
  const { run: act, busy, error, clear } = useAction();
  const [answers, setAnswers] = useState({});
  const [margins, setMargins] = useState([]);
  const [viewed, setViewed] = useState(() => new Set([pane]));
  const [target, setTarget] = useState(null);
  const [rejecting, setRejecting] = useState(false);
  const [sentAt, setSentAt] = useState(null);
  const unsent = Object.keys(answers).length + margins.length > 0;
  const noApproval = whyNoApproval({ bundle, plan, pkg, run, unsent });
  // Once sent, this bundle is spent until the run changes.
  const sent = sentAt === run.changed_at ? "Sent. The Composer works on it." : null;
  const off = down ? "The Composer does not answer." : (sent ?? old);

  useEffect(() => {
    if (!target) return;
    const row = document.getElementById(`about-${target}`);
    row?.scrollIntoView?.({ block: "center" });
    row?.focus();
  }, [target, pane]);

  function open(id, about = null) {
    onPane(id);
    setTarget(about);
    setViewed((was) => new Set(was).add(id));
  }

  const show = (item) => {
    const id = paneOf(item, pkg);
    return id && (() => open(id, item.kind === "body_prompt" ? "body_prompt" : item.about));
  };

  const answer = (itemId, given) =>
    setAnswers(({ [itemId]: _before, ...rest }) => (given ? { ...rest, [itemId]: given } : rest));

  const setMargin = (limitId, margin) =>
    setMargins((was) => [...was.filter((entry) => entry.limit_id !== limitId), ...(margin ? [margin] : [])]);

  const decide = (verdict, says) =>
    act(async () => {
      try {
        await sendReview(run.run_id, reviewDecision({ bundle, answers, margins, says, verdict }));
        setSentAt(run.changed_at);
        onSent();
      } catch (refused) {
        if (refused.code !== "stale_hash") throw refused;
        onStale();
      }
    });

  const needsPackage = (draw) => (pkg ? draw() : <p className="text-muted">The Composer has no description for this version.</p>);
  const screens = {
    questions: () => <ReviewItems answers={answers} inputs={pkg?.inputs} items={bundle.questions} onAnswer={answer} onShow={show} />,
    warnings: () => <Warnings bundle={bundle} inputs={pkg?.inputs} />,
    facts: () => needsPackage(() => <FactsPane pkg={pkg} />),
    limits: () => needsPackage(() => <LimitsPane margins={margins} onMargin={setMargin} pkg={pkg} />),
    skills: () => needsPackage(() => <SkillsPane pkg={pkg} />),
    gaps: () => needsPackage(() => <GapsPane gaps={pkg.gaps} inputs={pkg.inputs} />),
    streams: () => needsPackage(() => <StreamsPane pkg={pkg} />),
    remote: () => needsPackage(() => <RemotePane pkg={pkg} />),
    plan: () => <TestPlan plan={plan} />,
  };
  const counts = {
    questions: openItems(bundle, answers).length,
    warnings: bundle.warnings.length + (bundle.constants_changed ?? []).length,
    limits: margins.length,
  };
  const tests = plan.tests.length === 1 ? "this 1 test" : `these ${plan.tests.length} tests`;

  return (
    <div className={down ? "opacity-60" : ""}>
      <div className="grid items-start gap-5 lg:grid-cols-[200px_minmax(0,1fr)]">
        <PaneList counts={counts} onOpen={open} pane={pane} viewed={viewed} />
        <section aria-label={PANES.find((entry) => entry.id === pane).title} className="min-w-0">
          {screens[pane]()}
        </section>
      </div>
      <section aria-label="Decision" className="mt-5 rounded-2xl border border-line-strong bg-card p-4 md:sticky md:bottom-0">
        <p>You approve the description of the robot and {tests}. Then calibration may move the robot.</p>
        <p className="mt-1 text-[13px] text-faint">
          Bundle <span className="font-mono">{shortHash(bundle.bundle_hash)}</span>, plan{" "}
          <span className="font-mono">{shortHash(plan.plan_hash)}</span>
        </p>
        <div className="mt-3 flex flex-wrap items-start gap-3">
          {unsent && (
            <Button busy={busy} disabled={off !== null} kind="primary" onClick={() => decide("change")} reason={off}>
              Send my answers
            </Button>
          )}
          <Button
            busy={busy && !unsent && !rejecting}
            disabled={off !== null || busy || noApproval !== null}
            kind={unsent ? "secondary" : "primary"}
            onClick={() => decide("approve")}
            reason={off ?? noApproval}
          >
            Approve
          </Button>
          <Button disabled={off !== null || busy} onClick={() => setRejecting(true)}>
            Reject this version
          </Button>
        </div>
        {error && !rejecting && (
          <div className="mt-3">
            <ActionError error={error} onClose={clear} />
          </div>
        )}
      </section>
      {rejecting && (
        <RejectDialog
          busy={busy}
          error={error}
          onClose={() => {
            clear();
            setRejecting(false);
          }}
          off={off}
          onReject={(says) => decide("reject", says)}
          robotId={run.robot_id}
        />
      )}
    </div>
  );
}

export function ReviewPage({ run }) {
  const { conn } = useRuns();
  const down = conn.up === false;
  const [pane, setPane] = useState("questions");
  const [round, setRound] = useState(0);
  const [stale, setStale] = useState(false);
  const loaded = useRequest(
    async (options) => {
      const [bundle, plan] = await Promise.all([getBundle(run.run_id, options), getTestPlan(run.run_id, options)]);
      // Not from the kept packages: an answer can change the description and leave version and plan as they are.
      return { bundle, plan, pkg: await getFile(run.robot_id, bundle.version, "package.json", options) };
    },
    // An answer can change the bundle and leave the plan as it is.
    [run.run_id, run.plan_hash, run.changed_at, down],
  );
  const { bundle, plan, pkg } = loaded.data ?? {};
  // What is on screen may be old until the load has worked.
  const old = loaded.loading ? "The newest version is loading." : loaded.error ? "The newest version is not loaded." : null;

  function onStale() {
    setStale(true);
    setRound((n) => n + 1);
    loaded.reload();
  }

  return (
    <div className="space-y-4">
      <SectionHead title={`Review ${run.robot_id}${bundle ? `, version ${bundle.version}` : ""}`} />
      {stale && !old && (
        <p className="rounded-xl border border-warn/60 bg-card px-4 py-3" role="status">
          The bundle changed. Here is the new one.
        </p>
      )}
      {loaded.error && !down && (
        <div className="space-y-3">
          <ActionError error={loaded.error} />
          <Button onClick={loaded.reload}>Load again</Button>
        </div>
      )}
      {!bundle && !loaded.error && <p className="text-muted">Loading the review.</p>}
      {bundle && (
        <Desk
          bundle={bundle}
          down={down}
          key={`${bundle.bundle_hash}-${round}`}
          old={old}
          onPane={setPane}
          onSent={() => setStale(false)}
          onStale={onStale}
          pane={pane}
          pkg={pkg}
          plan={plan}
          run={run}
        />
      )}
    </div>
  );
}
