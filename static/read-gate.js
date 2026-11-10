(function (root) {
  'use strict';
  // Per URL: share an unfinished request and reuse its result for five seconds.
  function createReadGate(send, {ttl = 5000, now = () => performance.now()} = {}) {
    const entries = new Map();
    let generation = 0;
    function read(key) {
      const time = now();
      for (const [url, value] of entries) {
        if (!value.pending && value.expires <= time) entries.delete(url);
      }
      const previous = entries.get(key);
      if (previous) {
        if (previous.generation === generation) return previous.promise;
        // A save happened during this read. Wait for it before re-reading.
        if (previous.pending) return previous.promise.catch(() => {}).then(() => read(key));
        entries.delete(key);
      }
      const entry = {pending: true, expires: Infinity, generation};
      entry.promise = Promise.resolve().then(() => send(key)).finally(() => {
        entry.pending = false;
        entry.expires = now() + ttl;
      });
      entries.set(key, entry);
      return entry.promise;
    }
    function invalidate() {
      generation++;
      for (const [key, entry] of entries) if (!entry.pending) entries.delete(key);
    }
    return {read, invalidate};
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = {createReadGate};
  else root.createReadGate = createReadGate;
})(globalThis);
