/** The page's motion: the loader and the intro, the cursor, the scroll-driven sections. */
import { fine, gsap, lenis, must, reduce, ScrollTrigger } from './motion';

/** Set when the intro starts: the 3D scene, loaded later, starts its fly-in from it. */
export const INTRO_EVENT = 'easymusic:intro';

export function initPage(): void {
  anchors();
  intro();
  if (fine && !reduce) {
    cursor();
    magnets();
    tilt();
  }
  steps();
  heroAndNav();
  marquee();
  reveals();
  ctaGlow();
}

/** Links within the page scroll there smoothly. */
function anchors(): void {
  for (const link of document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]')) {
    link.addEventListener('click', (event) => {
      const id = link.getAttribute('href') ?? '';
      const target = id.length > 1 ? document.querySelector<HTMLElement>(id) : null;
      if (!target) return;
      event.preventDefault();
      if (lenis) lenis.scrollTo(target, { duration: 1.6 });
      else target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth' });
    });
  }
}

/** Every character of the title in a span of its own, to rise one after another. An <em> rises whole. */
function splitChars(root: HTMLElement): HTMLElement[] {
  const walk = (node: Node) => {
    for (const child of [...node.childNodes]) {
      if (child.nodeType === Node.TEXT_NODE) {
        const text = child.textContent ?? '';
        if (!text.trim()) continue;
        const fragment = document.createDocumentFragment();
        for (const char of text) {
          const span = document.createElement('span');
          span.className = 'ch';
          span.textContent = char === ' ' ? ' ' : char;
          fragment.appendChild(span);
        }
        child.replaceWith(fragment);
      } else if (child instanceof HTMLElement && child.tagName === 'EM') {
        child.classList.add('ch');
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        walk(child);
      }
    }
  };
  walk(root);
  return [...root.querySelectorAll<HTMLElement>('.ch')];
}

/** Every word in a mask of its own, to rise into view. */
function splitWords(el: HTMLElement): HTMLElement[] {
  const words = (el.textContent ?? '').trim().split(/\s+/);
  el.replaceChildren(
    ...words.flatMap((word, index) => {
      const mask = document.createElement('span');
      mask.className = 'w';
      const inner = document.createElement('span');
      inner.className = 'wi';
      inner.textContent = word;
      mask.appendChild(inner);
      return index === 0 ? [mask] : [document.createTextNode(' '), mask];
    }),
  );
  return [...el.querySelectorAll<HTMLElement>('.wi')];
}

function intro(): void {
  const timeline = gsap.timeline({ paused: true });
  timeline
    .from(splitChars(must('.hero h1')), { yPercent: 115, rotateX: -85, opacity: 0, duration: 1.2, ease: 'expo.out', stagger: 0.035 })
    .from('.hero .eyebrow', { y: 20, opacity: 0, duration: 0.9, ease: 'power3.out' }, 0.15)
    .from('.hero .lead, .hero-actions', { y: 30, opacity: 0, duration: 1, ease: 'power3.out', stagger: 0.12 }, 0.55)
    .from('.nav', { yPercent: -160, duration: 1.1, ease: 'expo.out', clearProps: 'transform' }, 0.35)
    .from('.scroll-cue', { opacity: 0, y: 10, duration: 1 }, 1.1);

  const loader = must('.loader');
  const started = () => {
    document.documentElement.dataset.intro = 'started';
    window.dispatchEvent(new Event(INTRO_EVENT));
  };
  if (reduce) {
    loader.remove();
    timeline.progress(1);
    started();
    return;
  }
  lenis?.stop();
  const counter = must('.loader-count span', loader);
  const count = { value: 0 };
  const staff = gsap.timeline();
  staff
    .to('.loader-staff i', { scaleX: 1, duration: 0.9, ease: 'expo.inOut', stagger: 0.08 })
    .to(count, { value: 100, duration: 1.3, ease: 'power2.inOut', onUpdate: () => { counter.textContent = String(Math.round(count.value)); } }, 0)
    .fromTo(
      '.loader-note',
      { x: 0, opacity: 0 },
      { x: () => must('.loader-staff', loader).offsetWidth - 30, opacity: 1, duration: 1.1, ease: 'power2.inOut', keyframes: { y: [0, -18, 0, -12, 0] } },
      0.2,
    );
  const fontsReady = Promise.race([document.fonts.ready, new Promise((resolve) => setTimeout(resolve, 2500))]);
  void Promise.all([fontsReady, staff.then()]).then(() => {
    gsap.to(loader, {
      clipPath: 'inset(0 0 100% 0)',
      duration: 1.1,
      ease: 'expo.inOut',
      onComplete: () => {
        loader.remove();
        lenis?.start();
      },
    });
    gsap.delayedCall(0.45, () => timeline.play());
    started();
  });
}

function cursor(): void {
  document.body.classList.add('has-cursor');
  const dot = must('.cursor-dot');
  const ring = must('.cursor-ring');
  let mx = innerWidth / 2;
  let my = innerHeight / 2;
  let rx = mx;
  let ry = my;
  addEventListener('pointermove', (event) => {
    mx = event.clientX;
    my = event.clientY;
    dot.style.transform = `translate3d(${mx}px,${my}px,0)`;
  });
  gsap.ticker.add(() => {
    rx += (mx - rx) * 0.18;
    ry += (my - ry) * 0.18;
    ring.style.transform = `translate3d(${rx}px,${ry}px,0)`;
  });
  const interactive = 'a, button, .card, [data-magnetic]';
  document.addEventListener('pointerover', (event) => {
    ring.classList.toggle('hover', event.target instanceof Element && event.target.closest(interactive) !== null);
  });
  addEventListener('pointerdown', () => ring.classList.add('down'));
  addEventListener('pointerup', () => ring.classList.remove('down'));
}

/** Buttons lean towards the pointer. */
function magnets(): void {
  for (const el of document.querySelectorAll<HTMLElement>('[data-magnetic]')) {
    const xTo = gsap.quickTo(el, 'x', { duration: 0.7, ease: 'elastic.out(1, .4)' });
    const yTo = gsap.quickTo(el, 'y', { duration: 0.7, ease: 'elastic.out(1, .4)' });
    el.addEventListener('pointermove', (event) => {
      const r = el.getBoundingClientRect();
      xTo((event.clientX - (r.left + r.width / 2)) * 0.35);
      yTo((event.clientY - (r.top + r.height / 2)) * 0.35);
    });
    el.addEventListener('pointerleave', () => {
      xTo(0);
      yTo(0);
    });
  }
}

/** The steps of a lesson go by sideways while their section is pinned (created first, so that later triggers count the pin). */
function steps(): void {
  gsap.matchMedia().add('(min-width: 900px) and (prefers-reduced-motion: no-preference)', () => {
    const track = must('.steps-track');
    const distance = () => track.scrollWidth - innerWidth;
    const tween = gsap.to(track, {
      x: () => -distance(),
      ease: 'none',
      scrollTrigger: {
        trigger: '.steps-pin',
        pin: true,
        start: 'top top',
        end: () => `+=${distance()}`,
        scrub: 1,
        invalidateOnRefresh: true,
        anticipatePin: 1,
        onUpdate: (self) => gsap.set('.steps-progress .bar', { scaleX: self.progress }),
      },
    });
    for (const panel of gsap.utils.toArray<HTMLElement>('.panel')) {
      gsap.fromTo(must('.num', panel), { x: 140 }, {
        x: -80,
        ease: 'none',
        scrollTrigger: { trigger: panel, containerAnimation: tween, start: 'left right', end: 'right left', scrub: true },
      });
      gsap.from(panel, {
        rotateY: -35,
        opacity: 0.2,
        scale: 0.9,
        ease: 'none',
        scrollTrigger: { trigger: panel, containerAnimation: tween, start: 'left right', end: 'left 55%', scrub: true },
      });
    }
  });
}

function heroAndNav(): void {
  if (!reduce) {
    gsap.to('.hero-inner', {
      yPercent: -25,
      opacity: 0,
      scale: 0.92,
      filter: 'blur(10px)',
      ease: 'none',
      scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom top', scrub: true },
    });
  }
  const nav = must('.nav');
  ScrollTrigger.create({
    start: 0,
    end: 'max',
    onUpdate: (self) => {
      gsap.set('.progress', { scaleX: self.progress });
      nav.classList.toggle('is-hidden', self.direction === 1 && self.scroll() > 240);
    },
  });
}

/** The tilted marquee runs faster while the page is scrolled. */
function marquee(): void {
  const rows = gsap.utils.toArray<HTMLElement>('.mq-inner').map((inner, i) =>
    gsap.fromTo(inner, { xPercent: i % 2 ? -50 : 0 }, { xPercent: i % 2 ? 0 : -50, duration: i % 2 ? 36 : 28, ease: 'none', repeat: -1 }),
  );
  if (reduce) {
    for (const row of rows) row.pause();
    return;
  }
  ScrollTrigger.create({
    onUpdate: (self) => {
      const boost = 1 + Math.min(Math.abs(self.getVelocity()) / 250, 10);
      for (const row of rows) {
        gsap.to(row, { timeScale: boost, duration: 0.15, overwrite: true, onComplete: () => void gsap.to(row, { timeScale: 1, duration: 1.2 }) });
      }
    },
  });
  gsap.fromTo('.marquee-wrap', { rotate: 2 }, {
    rotate: -5,
    ease: 'none',
    scrollTrigger: { trigger: '.marquee-wrap', start: 'top bottom', end: 'bottom top', scrub: true },
  });
}

function reveals(): void {
  for (const el of document.querySelectorAll<HTMLElement>('[data-split]')) {
    const words = splitWords(el);
    if (!reduce) {
      gsap.from(words, { yPercent: 115, rotate: 4, duration: 1.1, ease: 'expo.out', stagger: 0.06, scrollTrigger: { trigger: el, start: 'top 85%' } });
    }
  }
  if (reduce) return;
  for (const el of document.querySelectorAll<HTMLElement>('[data-reveal]')) {
    gsap.from(el, { y: 40, opacity: 0, duration: 1.1, ease: 'power3.out', scrollTrigger: { trigger: el, start: 'top 88%' } });
  }
  // The perspective is set once, not tweened: in from() it would run 1000px -> 0 with the
  // reveal, and the shrinking perspective turns the tilt that is left into a jump.
  gsap.set('.card', { transformPerspective: 1000, transformOrigin: '50% 100%' });
  gsap.from('.card', {
    y: 70,
    opacity: 0,
    rotateX: -12,
    duration: 1.1,
    ease: 'expo.out',
    stagger: 0.1,
    clearProps: 'transform,opacity',
    scrollTrigger: { trigger: '.features-grid', start: 'top 80%' },
  });
  gsap.from('.piano', {
    rotateX: 70,
    y: 80,
    opacity: 0,
    duration: 1.6,
    ease: 'expo.out',
    clearProps: 'transform,opacity',
    scrollTrigger: { trigger: '.piano-wrap', start: 'top 85%' },
  });
  gsap.from('.cube-wrap', { scale: 0.4, opacity: 0, rotate: -30, duration: 1.4, ease: 'expo.out', scrollTrigger: { trigger: '.cube-wrap', start: 'top 85%' } });
  gsap.from('.cta-inner > *', { y: 60, opacity: 0, duration: 1.1, ease: 'expo.out', stagger: 0.1, scrollTrigger: { trigger: '.cta', start: 'top 75%' } });
}

/** The cards lean towards the pointer, and their parts come up off them while they do. */
function tilt(): void {
  for (const card of document.querySelectorAll<HTMLElement>('.card')) {
    card.addEventListener('pointermove', (event) => {
      const r = card.getBoundingClientRect();
      const px = (event.clientX - r.left) / r.width;
      const py = (event.clientY - r.top) / r.height;
      card.classList.add('tilting');
      card.style.transform = `perspective(1000px) rotateX(${(0.5 - py) * 14}deg) rotateY(${(px - 0.5) * 16}deg) translateZ(12px)`;
      card.style.setProperty('--gx', `${px * 100}%`);
      card.style.setProperty('--gy', `${py * 100}%`);
    });
    // Back to rest with a transition that exists only for the way back.
    card.addEventListener('pointerleave', () => {
      card.classList.remove('tilting');
      card.classList.add('settling');
      card.style.transform = '';
    });
    card.addEventListener('transitionend', (event) => {
      if (event.target === card && event.propertyName === 'transform') card.classList.remove('settling');
    });
    card.addEventListener('pointerenter', () => card.classList.remove('settling'));
  }
}

function ctaGlow(): void {
  const cta = must('.cta');
  cta.addEventListener('pointermove', (event) => {
    const r = cta.getBoundingClientRect();
    cta.style.setProperty('--mx', `${event.clientX - r.left}px`);
    cta.style.setProperty('--my', `${event.clientY - r.top}px`);
  });
}
