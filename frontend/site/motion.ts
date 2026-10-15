/** Motion shared by the parts of the page: GSAP with ScrollTrigger, and smooth scrolling. */
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';

gsap.registerPlugin(ScrollTrigger);

export { gsap, ScrollTrigger };

/** Whoever asked their system for less motion gets the page without its animations. */
export const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
/** A mouse or a trackpad: what the custom cursor, the magnets and the tilt are for. */
export const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;

/** Smooth scrolling, driven by GSAP's clock so that scroll-linked animations stay in step. */
export const lenis: Lenis | null = reduce ? null : new Lenis({ lerp: 0.09, smoothWheel: true });
if (lenis) {
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add((time) => lenis.raf(time * 1000));
  gsap.ticker.lagSmoothing(0);
}

/** An element of the page that must be there: a missing one is a broken template. */
export function must<T extends Element = HTMLElement>(selector: string, root: ParentNode = document): T {
  const found = root.querySelector<T>(selector);
  if (!found) throw new Error(`the page has no ${selector}`);
  return found;
}
