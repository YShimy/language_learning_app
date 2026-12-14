// Minimal element builder. Text always goes through textContent, never
// innerHTML, so imported content can't inject markup.

type Props = Record<string, string | ((e: Event) => void)>;
type Child = Node | string | null | false;

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Props = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (typeof value === "function") el.addEventListener(name.replace(/^on/, ""), value);
    else el.setAttribute(name, value);
  }
  for (const child of children) {
    if (child === null || child === false) continue;
    el.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return el;
}

export function render(root: HTMLElement, ...children: Child[]) {
  root.replaceChildren();
  for (const child of children) if (child) root.append(child);
}
