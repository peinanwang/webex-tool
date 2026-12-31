import { useEffect, useState } from "react";

// Tiny hash router: #/summaries?id=3 → { page: "summaries", params: { id: "3" } }.
// Hash URLs work with the Python app's static file server and inside the desktop window.
export type Page = "chat" | "summaries" | "rules" | "docs";
const PAGES: Page[] = ["chat", "summaries", "rules", "docs"];

function parse() {
  const [path, query = ""] = window.location.hash.replace(/^#\/?/, "").split("?");
  const page = (PAGES.includes(path as Page) ? path : "chat") as Page;
  return { page, params: Object.fromEntries(new URLSearchParams(query)) as Record<string, string> };
}

export function useRoute() {
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const onChange = () => setRoute(parse());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const go = (page: Page, params: Record<string, string> = {}) => {
  const q = new URLSearchParams(params).toString();
  window.location.hash = `/${page}${q ? `?${q}` : ""}`;
};
