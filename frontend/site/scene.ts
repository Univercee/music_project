/**
 * The 3D scene behind the page: a staff of five glowing lines waving through space,
 * notes floating around it and riding along it, and dust. Loaded after the page is
 * shown (main.ts), as a chunk of its own: three.js is most of the page's weight.
 *
 * Performance, on the GPU a laptop has:
 * - the glow is drawn by the lines themselves (a thin anti-aliased core and a gaussian
 *   halo), and a soft sprite on each note head stands in for bloom: no post-processing,
 *   so the renderer's own multisampling keeps edges clean;
 * - each note is one merged mesh, one draw call; no transmission (a second render);
 * - the resolution starts at 1.5 at most and steps down while frames run late.
 */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

import { INTRO_EVENT } from './page';
import { NOTE_EVENT } from './piano';

type NoteKind = 'quarter' | 'eighth' | 'beamed' | 'whole';

interface Floater {
  mesh: THREE.Mesh;
  kind: NoteKind;
  base: THREE.Vector3;
  scale: number;
  phase: number;
  speed: number;
  spin: THREE.Vector3;
  kick: number;
}

interface Rider {
  mesh: THREE.Mesh;
  offset: number;
  step: number;
}

export function startScene(canvas: HTMLCanvasElement, reduce: boolean): void {
  const small = innerWidth < 760;
  let renderer: THREE.WebGLRenderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  } catch {
    canvas.remove(); // no WebGL: the gradient under it stays as the background
    return;
  }
  const maxDpr = Math.min(devicePixelRatio, small ? 1.25 : 1.5);
  let dpr = maxDpr;
  renderer.setPixelRatio(dpr);
  renderer.setSize(innerWidth, innerHeight);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.35;

  const scene = new THREE.Scene();
  const background = new THREE.Color('#0c0920');
  scene.background = background;
  scene.fog = new THREE.FogExp2(background, 0.034);

  const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.1, 120);
  camera.position.set(0, 2, 38); // flies in once the intro starts

  const environment = new THREE.PMREMGenerator(renderer);
  scene.environment = environment.fromScene(new RoomEnvironment(), 0.04).texture;

  scene.add(new THREE.HemisphereLight('#e6deff', '#1c1248', 0.6));
  const key = new THREE.PointLight('#cbe9af', 90, 60);
  key.position.set(7, 5, 8);
  scene.add(key);
  const rim = new THREE.PointLight('#8f84d6', 140, 60);
  rim.position.set(-9, -4, 5);
  scene.add(rim);

  // A little light of their own makes up for the bloom the notes do not get.
  const materials = [
    new THREE.MeshPhysicalMaterial({ color: '#e6deff', emissive: '#8f84d6', emissiveIntensity: 0.35, metalness: 0.2, roughness: 0.15, clearcoat: 1, clearcoatRoughness: 0.1, iridescence: 0.9, iridescenceIOR: 1.5 }),
    new THREE.MeshPhysicalMaterial({ color: '#cbe9af', emissive: '#7a9663', emissiveIntensity: 0.4, metalness: 0.45, roughness: 0.25, clearcoat: 1 }),
    new THREE.MeshPhysicalMaterial({ color: '#5d548d', emissive: '#5d548d', emissiveIntensity: 0.3, metalness: 0.65, roughness: 0.2, clearcoat: 1, iridescence: 0.5 }),
  ];
  // A glossy see-through note. Real transmission would render the scene twice a frame.
  if (!small) {
    materials.push(new THREE.MeshPhysicalMaterial({ color: '#ffffff', emissive: '#b9aef5', emissiveIntensity: 0.25, metalness: 0.1, roughness: 0.05, clearcoat: 1, iridescence: 1, transparent: true, opacity: 0.6 }));
  }
  const material = (i: number) => materials[i % materials.length] as THREE.MeshPhysicalMaterial;

  // ---- notes: each kind merged into one geometry
  const headGeo = new THREE.SphereGeometry(0.5, 24, 16).scale(1.3, 0.95, 0.75);
  const stemGeo = new THREE.CylinderGeometry(0.055, 0.055, 2.6, 8);
  const flagGeo = new THREE.TubeGeometry(
    new THREE.CatmullRomCurve3([new THREE.Vector3(0, 0, 0), new THREE.Vector3(0.35, -0.35, 0), new THREE.Vector3(0.62, -0.9, 0), new THREE.Vector3(0.45, -1.45, 0)]),
    20,
    0.065,
    6,
  );
  const wholeGeo = new THREE.TorusGeometry(0.42, 0.17, 16, 36).scale(1.35, 1, 1);
  const beamGeo = new THREE.BoxGeometry(1.78, 0.22, 0.14);
  const noteGeometries = new Map<string, THREE.BufferGeometry>();
  const noteGeometry = (kind: NoteKind, centered: boolean) => {
    const key = `${kind}${centered}`;
    const known = noteGeometries.get(key);
    if (known) return known;
    const dy = centered && kind !== 'whole' ? -1.1 : 0;
    const parts: THREE.BufferGeometry[] = [];
    const add = (geo: THREE.BufferGeometry, x: number, y: number, rz = 0) =>
      parts.push(geo.clone().applyMatrix4(new THREE.Matrix4().makeRotationZ(rz).setPosition(x, y + dy, 0)));
    const head = (x: number, y: number) => {
      add(headGeo, x, y, 0.35);
      add(stemGeo, x + 0.6, y + 1.3);
    };
    if (kind === 'whole') add(wholeGeo, 0, 0, 0.4);
    else if (kind === 'beamed') {
      head(-0.85, 0);
      head(0.85, 0.3);
      add(beamGeo, 0.6, 2.75, Math.atan2(0.3, 1.7));
    } else {
      head(0, 0);
      if (kind === 'eighth') add(flagGeo, 0.6, 2.6);
    }
    const geo = mergeGeometries(parts);
    noteGeometries.set(key, geo);
    return geo;
  };

  // ---- floating notes
  const floatGroup = new THREE.Group();
  scene.add(floatGroup);
  const kinds: NoteKind[] = ['quarter', 'eighth', 'beamed', 'whole', 'quarter', 'eighth', 'beamed'];
  const floaters: Floater[] = [];
  for (let i = 0; i < (small ? 16 : 34); i++) {
    const kind = kinds[i % kinds.length] ?? 'quarter';
    const mesh = new THREE.Mesh(noteGeometry(kind, true), material(i));
    let x = (Math.random() - 0.5) * 34;
    const y = (Math.random() - 0.5) * 18;
    const z = -20 + Math.random() * 22;
    // Not in the middle, right in front of the camera.
    if (Math.abs(x) < 5 && Math.abs(y) < 3.5 && z > -6) x += Math.sign(x || 1) * 6;
    mesh.position.set(x, y, z);
    mesh.rotation.set(Math.random() * 6, Math.random() * 6, Math.random() * 6);
    const scale = 0.55 + Math.random() * 0.75;
    mesh.scale.setScalar(scale);
    floatGroup.add(mesh);
    floaters.push({
      mesh,
      kind,
      base: mesh.position.clone(),
      scale,
      phase: Math.random() * 10,
      speed: 0.3 + Math.random() * 0.5,
      spin: new THREE.Vector3((Math.random() - 0.5) * 0.4, (Math.random() - 0.5) * 0.6, (Math.random() - 0.5) * 0.3),
      kick: 0,
    });
  }

  // ---- the waving staff: five additive ribbons that draw their own glow
  const uniforms = { uTime: { value: 0 }, uPulse: { value: 0 } };
  const vertexShader = /* glsl */ `
    uniform float uTime; uniform float uPulse; uniform float uIndex;
    varying float vX; varying float vAcross;
    float wave(float x) { return sin(x * .22 + uTime * .7 + uIndex * .12) * 1.3 + sin(x * .07 - uTime * .3) * 1.6; }
    void main() {
      vec3 p = position;
      p.y += wave(p.x) + sin(p.x * 1.2 - uTime * 6.) * .18 * uPulse;
      p.z += cos(p.x * .15 + uTime * .4) * 2.;
      vX = p.x;
      vAcross = uv.y * 2. - 1.;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.);
    }`;
  const fragmentShader = /* glsl */ `
    uniform vec3 uColor; uniform float uPulse;
    varying float vX; varying float vAcross;
    void main() {
      float d = abs(vAcross);                       // 0 on the line, 1 at the ribbon's edge
      float aa = fwidth(d);
      float core = 1. - smoothstep(.045 - aa, .045 + aa, d);
      float halo = exp(-d * d * 90.) * .7 + exp(-d * d * 14.) * .3 + exp(-d * d * 3.5) * .12;
      float fade = smoothstep(34., 6., abs(vX));
      vec3 col = uColor * (core * 1.6 + halo * (1. + uPulse * 1.6));
      gl_FragColor = vec4(col, fade);
    }`;
  const staff = new THREE.Group();
  const ribbon = new THREE.PlaneGeometry(70, 1.1, 280, 1);
  for (let i = 0; i < 5; i++) {
    const line = new THREE.Mesh(
      ribbon,
      new THREE.ShaderMaterial({
        uniforms: { uTime: uniforms.uTime, uPulse: uniforms.uPulse, uIndex: { value: i }, uColor: { value: new THREE.Color(i === 2 ? '#cbe9af' : '#e6deff') } },
        vertexShader,
        fragmentShader,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      }),
    );
    line.position.y = (i - 2) * 0.55;
    staff.add(line);
  }
  staff.rotation.set(0.15, -0.25, -0.12);
  staff.position.set(0, -0.6, -3);
  scene.add(staff);

  // The same wave on the CPU, for the notes that ride along the staff.
  const wave = (x: number, t: number, index: number) => Math.sin(x * 0.22 + t * 0.7 + index * 0.12) * 1.3 + Math.sin(x * 0.07 - t * 0.3) * 1.6;
  const riders: Rider[] = [];
  const riderCount = small ? 6 : 11;
  for (let i = 0; i < riderCount; i++) {
    const mesh = new THREE.Mesh(noteGeometry(i % 3 === 0 ? 'eighth' : 'quarter', false), material(i % 2 ? 1 : 0));
    mesh.scale.setScalar(0.36);
    staff.add(mesh);
    riders.push({ mesh, offset: i * (56 / riderCount), step: Math.floor(Math.random() * 9) });
  }

  // ---- dust
  const dot = (() => {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const g = c.getContext('2d');
    if (g) {
      const gradient = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      gradient.addColorStop(0, 'rgba(255,255,255,1)');
      gradient.addColorStop(0.4, 'rgba(255,255,255,.35)');
      gradient.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = gradient;
      g.fillRect(0, 0, 64, 64);
    }
    return new THREE.CanvasTexture(c);
  })();
  const dustCount = small ? 600 : 1600;
  const dustPositions = new Float32Array(dustCount * 3);
  for (let i = 0; i < dustCount; i++) {
    dustPositions[i * 3] = (Math.random() - 0.5) * 70;
    dustPositions[i * 3 + 1] = (Math.random() - 0.5) * 40;
    dustPositions[i * 3 + 2] = -35 + Math.random() * 45;
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPositions, 3));
  const dust = new THREE.Points(
    dustGeo,
    new THREE.PointsMaterial({ size: 0.12, map: dot, color: '#e6deff', transparent: true, opacity: 0.8, depthWrite: false, blending: THREE.AdditiveBlending }),
  );
  scene.add(dust);

  // ---- a soft glow on every note head: one Points object, one draw call. Head centres in
  // a note's own space, as noteGeometry() builds it centred.
  const HEADS: Record<NoteKind, [number, number][]> = {
    quarter: [[0, -1.1]],
    eighth: [[0, -1.1]],
    beamed: [[-0.85, -1.1], [0.85, -0.8]],
    whole: [[0, 0]],
  };
  const HALO_TINT: Record<string, string> = { e6deff: '#b9aef5', cbe9af: '#cbe9af', '5d548d': '#6f64b8', ffffff: '#d9d2ff' };
  const heads = floaters.flatMap((floater) => HEADS[floater.kind].map(([x, y]) => ({ floater, local: new THREE.Vector3(x, y, 0) })));
  const haloPositions = new Float32Array(heads.length * 3);
  const haloColors = new Float32Array(heads.length * 3);
  heads.forEach(({ floater }, i) => {
    const tint = HALO_TINT[(floater.mesh.material as THREE.MeshPhysicalMaterial).color.getHexString()] ?? '#b9aef5';
    new THREE.Color(tint).toArray(haloColors, i * 3);
  });
  const haloGeo = new THREE.BufferGeometry();
  haloGeo.setAttribute('position', new THREE.BufferAttribute(haloPositions, 3));
  haloGeo.setAttribute('color', new THREE.BufferAttribute(haloColors, 3));
  const halos = new THREE.Points(
    haloGeo,
    new THREE.PointsMaterial({ size: 3.6, map: dot, vertexColors: true, transparent: true, opacity: 0.42, depthWrite: false, blending: THREE.AdditiveBlending }),
  );
  halos.renderOrder = -1;
  floatGroup.add(halos);
  const headAt = new THREE.Vector3();

  // ---- input
  const mouse = { x: 0, y: 0 };
  if (!reduce) {
    addEventListener('pointermove', (event) => {
      mouse.x = (event.clientX / innerWidth) * 2 - 1;
      mouse.y = (event.clientY / innerHeight) * 2 - 1;
    });
  }
  addEventListener(NOTE_EVENT, (event) => {
    uniforms.uPulse.value = 1;
    const midi = (event as CustomEvent<{ midi: number }>).detail.midi;
    const floater = floaters[(midi * 7) % floaters.length];
    if (floater) floater.kick = 1;
  });
  addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });

  // ---- the loop
  let started = reduce || document.documentElement.dataset.intro === 'started';
  addEventListener(INTRO_EVENT, () => {
    started = true;
  });
  const target = new THREE.Vector3();
  const look = new THREE.Vector3();
  let last = performance.now();
  let t = 0;
  let perfTime = 0;
  let perfFrames = 0;

  // Every second: if frames averaged under ~50 fps, render at a lower resolution (not below 1).
  const adaptResolution = (raw: number) => {
    perfTime += raw;
    perfFrames++;
    if (perfTime < 1) return;
    if (started && perfTime / perfFrames > 1 / 50 && dpr > 1) {
      dpr = Math.max(1, dpr - 0.25);
      renderer.setPixelRatio(dpr);
    }
    perfTime = perfFrames = 0;
  };

  const frame = (now: number) => {
    const raw = (now - last) / 1000;
    last = now;
    if (!document.hidden) adaptResolution(raw);
    const dt = Math.min(raw, 0.05);
    t += dt * (reduce ? 0.15 : 1);
    uniforms.uTime.value = t;
    uniforms.uPulse.value *= 0.93;

    const scrolled = scrollY / innerHeight;
    const hero = Math.min(scrolled, 1.6);

    // The camera flies in, follows the mouse, and dives through the notes as the page scrolls.
    const ease = 1 - Math.exp(-dt * (started ? 2.2 : 0));
    target.set(mouse.x * 1.8, -mouse.y * 1.1 - hero * 1.4, 16 - hero * 5.5);
    camera.position.lerp(target, ease);
    look.set(0, -hero * 1.2, -4);
    camera.lookAt(look);

    // Everything stays in front of the camera however far the page scrolls: turned in its plane, never around Y.
    staff.rotation.y = -0.25 + Math.sin(scrolled * 0.4) * 0.18;
    staff.rotation.z = -0.12 + Math.sin(t * 0.2) * 0.04 + Math.sin(scrolled * 0.3) * 0.1;
    floatGroup.rotation.z = scrolled * 0.12 + t * 0.01;
    dust.rotation.z = t * 0.005 + scrolled * 0.05;
    canvas.style.opacity = String(1 - 0.35 * Math.min(Math.max(scrolled - 0.9, 0), 1));

    for (const floater of floaters) {
      const { mesh } = floater;
      mesh.position.y = floater.base.y + Math.sin(t * floater.speed + floater.phase) * 0.7;
      mesh.position.x = floater.base.x + Math.cos(t * floater.speed * 0.7 + floater.phase) * 0.4;
      mesh.rotation.x += floater.spin.x * dt * (1 + floater.kick * 12);
      mesh.rotation.y += floater.spin.y * dt * (1 + floater.kick * 12);
      mesh.rotation.z += floater.spin.z * dt;
      mesh.scale.setScalar(floater.scale * (1 + floater.kick * 0.6));
      floater.kick *= 0.93;
      mesh.updateMatrix();
    }
    // The glow follows the head as the note turns.
    heads.forEach(({ floater, local }, i) => headAt.copy(local).applyMatrix4(floater.mesh.matrix).toArray(haloPositions, i * 3));
    haloGeo.attributes.position!.needsUpdate = true;

    for (const rider of riders) {
      const x = (((rider.offset - t * 2.2) % 56) + 56) % 56 - 28;
      const slope = (wave(x + 0.05, t, 2) - wave(x - 0.05, t, 2)) / 0.1;
      rider.mesh.position.set(x, -1.1 + rider.step * 0.275 + wave(x, t, 2), Math.cos(x * 0.15 + t * 0.4) * 2);
      rider.mesh.rotation.z = Math.atan(slope) * 0.8;
      rider.mesh.visible = Math.abs(x) < 24;
    }

    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
