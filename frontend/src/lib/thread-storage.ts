// The thread id of the current conversation is kept per identity in sessionStorage
// (and in the URL as ?thread=). It is dropped when the customer is switched.
const PREFIX = "lb:thread:";

const safe = <T,>(fn: () => T, fallback: T): T => {
  try {
    return fn();
  } catch {
    return fallback;
  }
};

const identityKey = (customerId: string | null) => `${PREFIX}${customerId ?? "guest"}`;

export const readStoredThread = (customerId: string | null) =>
  safe(() => sessionStorage.getItem(identityKey(customerId)), null);

export const storeThread = (customerId: string | null, threadId: string | null) =>
  safe(() => {
    if (threadId) sessionStorage.setItem(identityKey(customerId), threadId);
    else sessionStorage.removeItem(identityKey(customerId));
  }, undefined);

export const clearStoredThreads = () =>
  safe(() => {
    Object.keys(sessionStorage)
      .filter((k) => k.startsWith(PREFIX))
      .forEach((k) => sessionStorage.removeItem(k));
  }, undefined);
