// Shows the drone's own safety settings beside the wanted ones, as its gateway read them. Hive changes none of them.
import { flightSettings } from "../api/gateway.js";
import { useRequest } from "../api/useRequest.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { clock } from "../ui/text.js";

function Setting({ name, value, want, fits }) {
  return (
    <tr className="border-t border-line">
      <th className="break-all py-2 pr-3 text-left font-mono font-normal" scope="row">
        {name}
      </th>
      <td className="py-2 pr-3 font-mono">{value}</td>
      <td className="py-2 pr-3 font-mono">{want ?? <span className="font-sans text-faint">none given</span>}</td>
      <td className={`py-2 ${fits ? "text-live" : "text-danger"}`}>{fits ? "Fits" : "Does not fit"}</td>
    </tr>
  );
}

function Settings({ data }) {
  const wrong = data.settings.filter((setting) => !setting.fits).length;
  return (
    <>
      {wrong > 0 && (
        <p className="mb-2 text-[14px] text-danger">
          {wrong === 1 ? "1 setting does not fit." : `${wrong} settings do not fit.`} The drone does not fly.
        </p>
      )}
      <p className={`mb-3 text-[14px] ${data.fence_loaded ? "text-danger" : "text-muted"}`}>
        {data.fence_loaded ? "A fence is loaded. The drone does not fly." : "No fence is loaded."}
      </p>
      <table className="w-full text-[14px]">
        <thead>
          <tr className="text-left text-[13px] text-muted">
            <th className="pb-2 pr-3 font-medium">Setting</th>
            <th className="pb-2 pr-3 font-medium">On the drone</th>
            <th className="pb-2 pr-3 font-medium">Wanted</th>
            <th className="pb-2 font-medium">Result</th>
          </tr>
        </thead>
        <tbody>
          {data.settings.map((setting) => (
            <Setting key={setting.name} {...setting} />
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-[13px] text-faint">Read by the gateway at {clock(data.read_at)}.</p>
    </>
  );
}

export function FlightSettings() {
  const { data, error, loading, reload } = useRequest(flightSettings, []);
  return (
    <Card
      actions={
        <Button busy={loading} onClick={reload}>
          Read again
        </Button>
      }
      title="Safety settings of the drone"
    >
      {error && <div className="mb-3">{error.kind === "down" ? <ServiceDown service="drone-01" /> : <ActionError error={error} />}</div>}
      {data && (
        <div className={error ? "opacity-60" : ""}>
          <Settings data={data} />
        </div>
      )}
      {!data && loading && <p className="text-[14px] text-muted">Reading the settings.</p>}
    </Card>
  );
}
