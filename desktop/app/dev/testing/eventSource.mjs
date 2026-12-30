// An EventSource for tests: Node has none. It reads one event stream with fetch and never connects again on its own.
const FIELD = /^(event|data|id): ?(.*)$/;

/** fetch: takes the addresses that the app uses. */
export function createEventSource(fetch) {
  return class TestEventSource extends EventTarget {
    readyState = 0;
    #reader = null;

    constructor(url) {
      super();
      this.url = url;
      void this.#read();
    }

    async #read() {
      try {
        const response = await fetch(this.url, { headers: { accept: "text/event-stream" } });
        this.#reader = response.body?.getReader() ?? null;
        if (this.readyState === 2) return void this.#reader?.cancel();
        if (!response.ok) throw new Error(`${this.url} answered ${response.status}`);
        this.readyState = 1;
        this.dispatchEvent(new Event("open"));
        await this.#follow(new TextDecoder());
      } catch {
        // The end of a stream and a failed one look the same to the reader.
      }
      if (this.readyState === 2) return undefined;
      this.readyState = 2;
      this.dispatchEvent(new Event("error"));
      return undefined;
    }

    async #follow(decoder) {
      let text = "";
      for (;;) {
        const { done, value } = await this.#reader.read();
        if (done || this.readyState === 2) return;
        text += decoder.decode(value, { stream: true });
        const blocks = text.split("\n\n");
        text = blocks.pop();
        for (const block of blocks) this.#take(block);
      }
    }

    #take(block) {
      const found = {};
      for (const line of block.split("\n")) {
        const [, name, value] = FIELD.exec(line) ?? [];
        if (name) found[name] = name === "data" && found.data !== undefined ? `${found.data}\n${value}` : value;
      }
      if (found.data === undefined || this.readyState === 2) return;
      this.dispatchEvent(new MessageEvent(found.event ?? "message", { data: found.data, lastEventId: found.id ?? "" }));
    }

    close() {
      this.readyState = 2;
      this.#reader?.cancel().catch(() => {});
    }
  };
}
