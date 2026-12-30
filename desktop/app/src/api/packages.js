// Loads the package of a robot once and keeps it: the drive panel, the Fleet tab and the Composer tab read the same one.
import { useMemo } from "react";
import { getFile } from "./composer.js";
import { useRobots, useRuns } from "./hooks.js";
import { useRequest } from "./useRequest.js";

const kept = new Map();
const loading = new Map();

export function clearPackages() {
  kept.clear();
  loading.clear();
}

function load(key, robotId, version) {
  if (kept.has(key)) return kept.get(key);
  if (!loading.has(key)) {
    const job = getFile(robotId, version, "package.json")
      .then((pkg) => {
        if (pkg && loading.get(key) === job) kept.set(key, pkg);
        return pkg;
      })
      .finally(() => {
        if (loading.get(key) === job) loading.delete(key);
      });
    loading.set(key, job);
  }
  return loading.get(key);
}

export function usePackage(robotId, version) {
  const { robots, conn } = useRobots();
  const { runs } = useRuns();
  const record = robots?.find((robot) => robot.robot_id === robotId) ?? null;
  const wanted = version ?? record?.version ?? null;

  // A version under review is built again after each answer, with the same number and another plan hash.
  const stamp = useMemo(() => {
    if (record && record.version === wanted) return record.package_hash ?? "";
    return runs?.find((run) => run.robot_id === robotId)?.plan_hash ?? "";
  }, [record, runs, robotId, wanted]);

  const key = robotId && wanted !== null ? `${robotId}@${wanted}#${stamp}` : null;
  // The connection is an input too: a load that failed while the Composer was down runs again when it is back.
  const request = useRequest(async () => {
    if (key) await load(key, robotId, wanted);
    return key;
  }, [key, conn.up === false]);

  if (key && kept.has(key)) return { data: kept.get(key), error: null, loading: false };
  const waitsForRecord = Boolean(robotId) && robots === null && conn.up !== false;
  return { data: null, error: request.error, loading: key ? !request.error && request.data !== key : waitsForRecord };
}
