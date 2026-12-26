// The 3D viewer Lichtblick inside the Map tab. It first asks whether the front door really has the viewer.
import { request } from "../api/request.js";
import { useRequest } from "../api/useRequest.js";
import { Empty } from "../ui/Section.jsx";

export const VIEWER = "/lichtblick/";

/** The address of the viewer, connected to the live map feed and with Hive's layout. Lichtblick 1.32.1 reads these names in appURLState.ts. */
export function viewerUrl({ protocol, host, origin } = window.location) {
  const query = new URLSearchParams({
    ds: "foxglove-websocket",
    "ds.url": `${protocol === "https:" ? "wss" : "ws"}://${host}/ws/door2`,
    layoutUrl: `${origin}/lichtblick-layout.json`,
  });
  return `${VIEWER}?${query}`;
}

/* A front door without the viewer may answer with the app's own page. */
const isViewer = (page) => /<html/i.test(page) && page.includes("Lichtblick");

export function LichtblickFrame({ src }) {
  const { data: page, error, loading } = useRequest(({ signal }) => request("GET", VIEWER, { as: "text", signal }), []);

  if (loading) {
    return (
      <p className="py-8 text-center text-[14px] text-muted" role="status">
        Looking for the 3D viewer
      </p>
    );
  }
  if (error?.kind === "down") {
    return (
      <Empty title="The 3D viewer does not answer">
        Open the Map tab again to try once more. The object list and the small map below work without it.
      </Empty>
    );
  }
  if (!page || !isViewer(page)) {
    return (
      <Empty title="The 3D viewer is not installed on this computer">
        Put Lichtblick into the folder lichtblick/ of the front door. The object list and the small map below work without it.
      </Empty>
    );
  }
  return (
    <div>
      <iframe className="h-[56vh] min-h-[360px] w-full rounded-2xl border border-line" src={src} title="Live 3D map" />
      <a className="mt-2 inline-block text-[14px] text-muted underline hover:text-ink" href={src} rel="noreferrer" target="_blank">
        Open in a new window
      </a>
    </div>
  );
}
