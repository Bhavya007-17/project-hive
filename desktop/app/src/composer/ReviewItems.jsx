// The questions only a person can settle, each with its possible answers, and the warnings beside them.
import { label, means } from "../api/words.js";
import { Card, Empty } from "../ui/Section.jsx";
import { SourceLink } from "./SourceLink.jsx";
import { answersFor } from "./reviewModel.js";

function Pick({ on, title, name, onClick, children }) {
  return (
    <button aria-label={name} aria-pressed={on} className="chip border border-line-strong" onClick={onClick} title={title} type="button">
      {children}
    </button>
  );
}

function Item({ item, given, onAnswer, onShow, inputs }) {
  const plain = answersFor(item).filter((answer) => answer !== "choose");
  /* A second press on the same answer takes it back. */
  const set = (answer, choice) => {
    const same = given?.answer === answer && given?.choice === choice;
    onAnswer(item.item_id, same ? null : { answer, ...(choice && { choice }) });
  };
  return (
    <li className="rounded-2xl border border-line bg-card p-4">
      <p className="text-[13px] text-faint" title={means("onboarding:review_item_kind", item.kind)}>
        {label("onboarding:review_item_kind", item.kind)}
      </p>
      <h4 className="mt-1 text-[16px] font-semibold">{item.asks}</h4>
      {item.about && <p className="mt-1 break-words font-mono text-[13px] text-muted">{item.about}</p>}
      {item.skills.length > 0 && (
        <p className="mt-1 text-[14px] text-muted">
          Without a yes these stay blocked: {item.skills.map((skill) => label("package:skill", skill)).join(", ")}.
        </p>
      )}
      <div aria-label={item.asks} className="mt-3 space-y-3" role="group">
        {item.choices?.map(({ choice, says, source }) => (
          <div className="rounded-xl border border-line px-3 py-2" key={choice}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="min-w-0 break-words">{says}</span>
              <Pick
                name={`Choose ${says}`}
                on={given?.answer === "choose" && given.choice === choice}
                onClick={() => set("choose", choice)}
                title={means("onboarding:item_answer", "choose")}
              >
                {label("onboarding:item_answer", "choose")}
              </Pick>
            </div>
            <SourceLink inputs={inputs} source={source} />
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-2">
          {plain.map((answer) => (
            <Pick key={answer} on={given?.answer === answer} onClick={() => set(answer)} title={means("onboarding:item_answer", answer)}>
              {label("onboarding:item_answer", answer)}
            </Pick>
          ))}
          {onShow?.(item) && (
            <button className="btn text-muted hover:text-ink" onClick={onShow(item)} type="button">
              Show what it is about
            </button>
          )}
        </div>
      </div>
      {given && <p className="mt-2 text-[13px] text-muted">{means("onboarding:item_answer", given.answer)}</p>}
    </li>
  );
}

/** answers: { [item_id]: { answer, choice? } }. onAnswer(item_id, answer or null). onShow(item) gives a click handler, or null. */
export function ReviewItems({ items, answers, onAnswer, onShow, inputs }) {
  if (items.length === 0) return <Empty title="No open questions" />;
  return (
    <>
      <p className="mb-3 text-[14px] text-muted">If a value is wrong, fix it in the robot&apos;s code or state a margin, then read it again.</p>
      <ul className="space-y-3">
        {items.map((item) => (
          <Item given={answers[item.item_id]} inputs={inputs} item={item} key={item.item_id} onAnswer={onAnswer} onShow={onShow} />
        ))}
      </ul>
    </>
  );
}

/** What a person must read besides the questions: warnings of the readers, and changed starting values. */
export function Warnings({ bundle, inputs = [] }) {
  const changed = bundle.constants_changed ?? [];
  if (bundle.warnings.length + changed.length === 0) return <Empty title="No warnings" />;
  const nameOf = (id) => inputs.find((input) => input.id === id)?.path ?? id;
  return (
    <div className="space-y-4">
      {bundle.warnings.length > 0 && (
        <Card title="In the robot's files" tone="warn">
          <ul className="space-y-2">
            {bundle.warnings.map(({ input_id, line, says }) => (
              <li key={`${input_id}:${line}:${says}`}>
                <p>{says}</p>
                <p className="break-words font-mono text-[13px] text-muted">
                  {nameOf(input_id)}, line {line}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {changed.length > 0 && (
        <Card title="Changed starting values of Hive" tone="warn">
          <ul className="list-disc space-y-1 pl-5">
            {changed.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
