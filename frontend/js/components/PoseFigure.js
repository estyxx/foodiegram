// @ts-check

const SVG_NS = "http://www.w3.org/2000/svg";

/**
 * @typedef {object} Pose
 * @property {[x: number, y: number, r: number][]} c circles: the head
 * @property {string[]} d paths: the body
 * @property {string[]} [faint] paths: the furniture
 */

/** @type {Record<string, Pose>} */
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

/**
 * @param {SVGElement} parent
 * @param {"path" | "circle"} tag
 * @param {Record<string, string>} attributes
 */
function draw(parent, tag, attributes) {
  const shape = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) {
    shape.setAttribute(name, value);
  }
  parent.append(shape);
}

/**
 * A stick figure in an exercise's position, for the exercises with no photo.
 * @param {string} id
 * @returns {SVGElement | null} null for a pose nobody drew
 */
export function PoseFigure(id) {
  const pose = POSES[id];
  if (!pose) {
    return null;
  }
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 120 100");
  svg.setAttribute("class", "pose");
  svg.setAttribute("aria-hidden", "true");
  for (const d of pose.faint ?? []) {
    draw(svg, "path", { d, class: "pose__prop" });
  }
  for (const [cx, cy, r] of pose.c) {
    draw(svg, "circle", { cx: String(cx), cy: String(cy), r: String(r) });
  }
  for (const d of pose.d) {
    draw(svg, "path", { d });
  }
  return svg;
}
