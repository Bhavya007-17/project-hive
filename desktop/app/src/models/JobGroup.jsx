// The jobs of one group. A robot's brain can also have a setting of its own for one robot.
import { useState } from "react";
import { GATEWAYS } from "../api/gateway.js";
import { label } from "../api/words.js";
import { Button } from "../ui/Button.jsx";
import { Card, SectionHead } from "../ui/Section.jsx";
import { SlotCard } from "./SlotCard.jsx";
import { SlotForm } from "./SlotForm.jsx";

function AddForRobot({ job, common, robots, locked, onChanged }) {
  const [open, setOpen] = useState(false);
  const [robotId, setRobotId] = useState(null);

  function close() {
    setOpen(false);
    setRobotId(null);
  }

  if (robotId) {
    return (
      <Card title={`${label("executive:model_job", job)} for ${robotId}`}>
        <SlotForm
          job={job}
          onClose={close}
          onSaved={(answer) => {
            close();
            onChanged(answer);
          }}
          robotId={robotId}
          slot={common}
        />
      </Card>
    );
  }
  if (!open) {
    return (
      <div>
        <Button disabled={Boolean(locked)} onClick={() => setOpen(true)} title={locked ?? undefined}>
          Add a setting for one robot
        </Button>
      </div>
    );
  }
  return (
    <div aria-label="Which robot?" className="flex flex-wrap items-center gap-3" role="group">
      <span className="text-[14px] text-muted">Which robot?</span>
      {robots.map((id) => (
        <Button disabled={Boolean(locked)} key={id} onClick={() => setRobotId(id)} title={locked ?? undefined}>
          {id}
        </Button>
      ))}
      <Button kind="quiet" onClick={close}>
        Cancel
      </Button>
    </div>
  );
}

export function JobGroup({ title, jobs, slots, locked, onChanged }) {
  return (
    <section aria-label={title}>
      <SectionHead title={title} />
      <div className="grid gap-4">
        {jobs.map((job) => {
          const mine = slots.filter((slot) => slot.job === job);
          const common = mine.find((slot) => !slot.robot_id);
          const own = mine.filter((slot) => slot.robot_id);
          const robots = GATEWAYS.filter((id) => !own.some((slot) => slot.robot_id === id));
          return (
            <div className="grid gap-4" key={job}>
              <SlotCard job={job} locked={locked} onChanged={onChanged} slot={common} />
              {own.map((slot) => (
                <SlotCard job={job} key={slot.robot_id} locked={locked} onChanged={onChanged} robotId={slot.robot_id} slot={slot} />
              ))}
              {job === "decide" && robots.length > 0 && (
                <AddForRobot common={common} job={job} locked={locked} onChanged={onChanged} robots={robots} />
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
