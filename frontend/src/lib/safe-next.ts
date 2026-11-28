const FALLBACK = "/chat";
// Any origin works here: it only serves to resolve the value the way a browser would.
const BASE = "http://local.invalid";
// Browsers treat "\" as "/" and silently drop tab / CR / LF inside URLs, so "/\evil.com" and "/<TAB>/evil.com"
// both navigate to //evil.com. Control characters and backslashes never appear in this app's own paths.
const FORBIDDEN = /[\\\u0000-\u001f\u007f]/;

function decodedForms(value: string): string[] | null {
  const forms = [value];
  for (let i = 0; i < 3; i++) {
    let decoded: string;
    try {
      decoded = decodeURIComponent(forms[forms.length - 1]);
    } catch {
      return null;
    }
    if (decoded === forms[forms.length - 1]) break;
    forms.push(decoded);
  }
  return forms;
}

const isLocalPath = (path: string) => path.startsWith("/") && !path.startsWith("//") && !FORBIDDEN.test(path);

/**
 * Return URL after choosing an identity. Only a path on this site is accepted: it must start with a single "/",
 * contain no backslash or control character (also after percent-decoding, up to three levels), and still resolve
 * to this origin and to a single-slash path once the browser has normalised it. Anything else becomes "/chat".
 */
export const safeNext = (next: string | undefined | null): string => {
  if (!next) return FALLBACK;
  const forms = decodedForms(next);
  if (!forms || !forms.every(isLocalPath)) return FALLBACK;
  let url: URL;
  try {
    url = new URL(next, BASE);
  } catch {
    return FALLBACK;
  }
  const path = url.pathname + url.search + url.hash;
  return url.origin === BASE && isLocalPath(url.pathname) ? path : FALLBACK;
};
