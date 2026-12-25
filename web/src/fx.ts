// Motion layer. Animations run through Motion's vanilla API (motion.dev);
// several are ports of Magic UI components, which are React-only:
//   enter()  ~ BlurFade with a stagger, for each screen as it renders
//   ticker() ~ NumberTicker (a spring from the old number to the new one)
//   celebrate() ~ Confetti (canvas-confetti, which Magic UI's version wraps)
// Everything checks prefers-reduced-motion and then shows the final state.

import { animate, stagger } from "motion";
import confetti from "canvas-confetti";
import { accentHex } from "./theme";

export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// The two curves of the design: a gentle spring for arrivals, and an ease-out
// for things that settle.
const SPRING = { type: "spring", stiffness: 380, damping: 32 } as const;
const OUT = [0.2, 0, 0, 1] as const;

// Which side the next screen comes from: set by a tab change (fx.slideFrom),
// used once by the next enter(), then back to a plain rise.
let fromX = 0;
export function slideFrom(direction: -1 | 0 | 1) {
  fromX = direction * 28;
}

/** BlurFade: each top-level block of a new screen rises out of a light blur, one
 *  after another. After a tab change it glides in from the side of that tab. */
export function enter(blocks: Element[]) {
  const x = fromX;
  fromX = 0;
  if (reducedMotion() || !blocks.length) return;
  animate(
    blocks,
    x ? { opacity: [0, 1], x: [x, 0], filter: ["blur(6px)", "blur(0px)"] } : { opacity: [0, 1], y: [10, 0], filter: ["blur(6px)", "blur(0px)"] },
    { duration: 0.42, ease: OUT, delay: stagger(0.04) },
  );
}

/** Animate the blocks of every screen #view renders. In a session the next card
 *  slides in alone: the header above it re-renders too, but stays still. */
export function animateScreens(view: HTMLElement) {
  new MutationObserver((records) => {
    const added = records.flatMap((r) => [...r.addedNodes]).filter((n): n is HTMLElement => n instanceof HTMLElement && n.parentElement === view);
    const cards = added.filter((el) => el.matches(".stage, .stage-card"));
    if (cards.length) cards.forEach(cardIn);
    else enter(added);
  }).observe(view, { childList: true });
}

/** A new card arrives from the right and settles with a spring. */
export function cardIn(el: Element) {
  if (reducedMotion()) return;
  animate(el, { opacity: [0, 1], x: [36, 0], rotate: [2, 0], scale: [0.97, 1] }, SPRING);
}

/** NumberTicker: count from `from` up (or down) to `to`. */
export function ticker(el: HTMLElement, to: number, from = 0) {
  const show = (v: number) => (el.textContent = Math.round(v).toLocaleString());
  if (reducedMotion() || from === to) return show(to);
  show(from);
  // Magic UI's spring (stiffness 100, damping 60) takes over 2 s to settle; an
  // ease-out of 0.9 s reads the same and finishes on the exact number.
  animate(from, to, { duration: 0.9, ease: OUT, onUpdate: show, onComplete: () => show(to) });
}

/** A quick pop for feedback that appears (correct / near / wrong). */
export function pop(el: Element) {
  if (reducedMotion()) return;
  animate(el, { opacity: [0, 1], scale: [0.94, 1], y: [6, 0] }, SPRING);
}

/** Shake a wrong choice. */
export function shake(el: Element) {
  if (reducedMotion()) return;
  animate(el, { x: [0, -7, 7, -4, 4, 0] }, { duration: 0.4, ease: "easeInOut" });
}

/** Slide the tab bar's glass highlight under the active tab. On the way it
 *  stretches along the bar and flattens a little, more for a longer jump, then
 *  springs back into shape: the "liquid glass" feel. The tapped icon hops. */
let pillAt = 0;
export function moveTabPill(pill: HTMLElement, index: number, first: boolean, icon?: Element | null) {
  const x = `${index * 100}%`;
  const jump = Math.abs(index - pillAt);
  pillAt = index;
  if (first || reducedMotion()) {
    pill.style.transform = `translateX(${x})`;
    return;
  }
  if (!jump) return;
  const stretch = 1 + Math.min(jump, 3) * 0.16;
  animate(pill, { x }, { type: "spring", stiffness: 380, damping: 30 });
  animate(pill, { scaleX: [1, stretch, 0.96, 1], scaleY: [1, 0.86, 1.04, 1] }, { duration: 0.5, ease: "easeOut", times: [0, 0.35, 0.75, 1] });
  if (icon) animate(icon, { y: [0, -5, 0], scale: [1, 1.18, 1] }, { duration: 0.42, ease: OUT });
}

/** Confetti: a short burst in the brand colours, for a goal reached. */
export function celebrate() {
  if (reducedMotion()) return;
  const colors = [accentHex(), "#f59e0b", "#60a5fa", "#f472b6", "#34d399"];
  const burst = (x: number, angle: number) =>
    confetti({ particleCount: 70, spread: 70, startVelocity: 45, angle, origin: { x, y: 0.7 }, colors, disableForReducedMotion: true, zIndex: 50 });
  burst(0.1, 60);
  burst(0.9, 120);
}

/** Celebrate a reached goal once per day on this device, not on every visit. */
export function celebrateOnce(day: string) {
  const key = "deutsch.celebrated";
  if (localStorage.getItem(key) === day) return;
  localStorage.setItem(key, day);
  celebrate();
}
