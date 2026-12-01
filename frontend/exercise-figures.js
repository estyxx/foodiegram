"use strict";

// Shared by the exercise pages (schiena.html, polso.html): loaded as a classic
// script before schiena.js, so these top-level names are visible to it.

// --- Stick-figure poses (inline SVG, no assets) ------------------------
const SVGNS = "http://www.w3.org/2000/svg";
const POSES = {
  supineBent: {
    c: [[18, 55, 7]],
    d: [
      "M25 55 H55",
      "M55 55 L70 40 L70 75",
      "M55 55 L75 55 L88 40 L88 75",
      "M30 50 L35 40",
    ],
  },
  supineTabletop: {
    c: [[18, 60, 7]],
    d: [
      "M25 60 H60",
      "M60 60 L68 35 L85 30",
      "M60 60 L70 40 L60 25",
      "M30 55 L15 40",
    ],
  },
  seatedForward: {
    c: [[55, 45, 7]],
    faint: ["M40 80 H90 M40 80 V50 M90 80 V50"],
    d: ["M55 52 L70 65", "M70 65 L55 85", "M70 65 L90 85", "M62 58 L45 85"],
  },
  standingLegBack: {
    c: [[55, 20, 7]],
    d: [
      "M55 27 V55",
      "M55 35 L35 45",
      "M55 35 L75 25",
      "M55 55 L45 85",
      "M55 55 L75 70 L90 60",
    ],
  },
  standingForwardFold: {
    c: [[70, 30, 7]],
    d: [
      "M67 36 Q50 55 40 75",
      "M40 75 L38 90",
      "M60 55 L35 65",
      "M55 90 V60 M70 90 V60",
    ],
  },
  proneExtend: {
    c: [[85, 45, 7]],
    d: [
      "M78 48 Q55 55 30 50",
      "M85 52 L95 65",
      "M78 45 L95 35",
      "M35 52 L20 45",
      "M35 52 L20 60",
    ],
  },
  quadruped: {
    c: [[90, 40, 7]],
    d: [
      "M83 42 Q55 40 30 60",
      "M83 48 L83 75",
      "M45 55 L38 78",
      "M30 60 L25 75",
    ],
  },
  childPose: {
    c: [[22, 35, 7]],
    d: ["M85 70 Q60 75 45 65 Q35 60 25 40", "M85 70 L85 55", "M45 65 L45 55"],
  },
  sideLying: {
    c: [[20, 45, 7]],
    d: ["M27 47 H65", "M65 47 L90 40", "M65 50 L88 60"],
  },
  standingKneeUp: {
    c: [[60, 20, 7]],
    d: [
      "M60 27 V55",
      "M60 55 L45 60 L48 40",
      "M60 55 L70 85",
      "M60 35 L45 30",
      "M60 35 L75 45",
    ],
  },
  standingSqueeze: {
    c: [[60, 20, 7]],
    d: [
      "M60 27 V70",
      "M60 35 L40 25",
      "M60 35 L80 25",
      "M60 70 L48 95 M60 70 L72 95",
    ],
  },
  lungeSquat: {
    c: [[55, 18, 7]],
    d: [
      "M55 25 V50",
      "M55 30 L35 40 M55 30 L75 40",
      "M55 50 L35 65 L30 90",
      "M55 50 L78 60 L85 40",
    ],
  },
  plank: {
    c: [[95, 50, 7]],
    d: ["M88 52 L25 62", "M90 58 L90 75 M78 60 L78 75", "M25 62 L20 50"],
  },
};

function strokeAttrs(node, faint) {
  node.setAttribute("fill", "none");
  node.setAttribute("stroke", "#44403c");
  node.setAttribute("stroke-width", "3.2");
  node.setAttribute("stroke-linecap", "round");
  node.setAttribute("stroke-linejoin", "round");
  if (faint) node.setAttribute("stroke-opacity", "0.35");
}

function poseSvg(id) {
  const svg = document.createElementNS(SVGNS, "svg");
  svg.setAttribute("viewBox", "0 0 120 100");
  svg.setAttribute("class", "pose");
  svg.setAttribute("aria-hidden", "true");
  const spec = POSES[id];
  if (!spec) return svg;
  for (const d of spec.faint || []) {
    const p = document.createElementNS(SVGNS, "path");
    p.setAttribute("d", d);
    strokeAttrs(p, true);
    svg.appendChild(p);
  }
  for (const circle of spec.c || []) {
    const el = document.createElementNS(SVGNS, "circle");
    el.setAttribute("cx", String(circle[0]));
    el.setAttribute("cy", String(circle[1]));
    el.setAttribute("r", String(circle[2]));
    strokeAttrs(el, false);
    svg.appendChild(el);
  }
  for (const d of spec.d || []) {
    const p = document.createElementNS(SVGNS, "path");
    p.setAttribute("d", d);
    strokeAttrs(p, false);
    svg.appendChild(p);
  }
  return svg;
}

// --- DOM helper --------------------------------------------------------
function el(tag, opts, children) {
  const node = document.createElement(tag);
  opts = opts || {};
  if (opts.class) node.className = opts.class;
  if (opts.text != null) node.textContent = opts.text;
  if (opts.onClick) node.addEventListener("click", opts.onClick);
  if (opts.style) Object.assign(node.style, opts.style);
  if (opts.attrs) {
    for (const key of Object.keys(opts.attrs)) {
      node.setAttribute(key, opts.attrs[key]);
    }
  }
  for (const child of children || []) {
    if (child) node.appendChild(child);
  }
  return node;
}
