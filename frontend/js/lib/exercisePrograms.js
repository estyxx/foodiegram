// @ts-check

/** @typedef {import("../api/client.js").ExerciseProgram} ExerciseProgram */
/** @typedef {import("./exerciseRounds.js").RoundKind} RoundKind */

/**
 * What differs between the exercise pages. The storage names are the ones the
 * pages had before they moved into the app, so nothing saved on a phone is lost.
 * @typedef {object} ProgramPage
 * @property {string} title
 * @property {string} lede
 * @property {string | null} warning
 * @property {{ label: string, href: string }} other the other exercise page
 * @property {RoundKind[]} positions
 * @property {{ routine: string, rotation: string, pending: string }} storage
 */

/** @type {Record<ExerciseProgram, ProgramPage>} */
export const PROGRAM_PAGES = {
  back: {
    title: "Esercizi schiena",
    lede:
      "Il giro breve tocca tutte e 4 le categorie in poche mosse: fallo a ogni pausa. " +
      "Strengthen e Activate non avanzano da soli: dici tu «più difficile». " +
      "Ogni giorno si riparte dal primo esercizio di ogni categoria.",
    warning: null,
    other: { label: "Esercizi polso", href: "#wrist" },
    positions: ["standing", "lying"],
    storage: {
      routine: "schiena-routine",
      rotation: "esercizi-schiena-rotation",
      pending: "esercizi-schiena-pending",
    },
  },
  wrist: {
    title: "Esercizi polso",
    lede:
      "Un esercizio per categoria a ogni giro. Strengthen e Activate avanzano " +
      "solo quando dici tu «più difficile». Se un esercizio dà dolore forte, " +
      "gonfiore o ti blocca, fermati e chiedi a chi ti segue.",
    warning:
      "Non fare questi esercizi se negli ultimi 6 mesi hai avuto un'operazione " +
      "a polso, braccio o mano: chiedi prima a chi ti segue.",
    other: { label: "Esercizi schiena", href: "#back" },
    positions: [],
    storage: {
      routine: "polso-routine",
      rotation: "esercizi-polso-rotation",
      pending: "esercizi-polso-pending",
    },
  },
};

/** @type {Record<RoundKind, string>} */
export const ROUND_LABELS = {
  short: "Giro breve",
  surprise: "Giro a sorpresa",
  full: "Sessione completa",
  standing: "In piedi",
  lying: "Sdraiata",
};
