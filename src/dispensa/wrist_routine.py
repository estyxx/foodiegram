from dispensa.exercise_routine import RoutineCategory, RoutineExercise

# Repetitions come from the app's guidance videos, not from a clinician's plan:
# the Move/Mobilise video says start at 5 and build up to 10, every day; the
# Activate video says 8 to 10, every other day at first. The Strengthen string has
# no video of its own, so it follows the general "Exercise prescription" video:
# 5 to 15 times, rest a minute, 2 to 4 rounds. Only one isometric video states a
# hold (45 seconds, 5 times each way); the other two keep the general count.
_GENTLE_REPS = "5 volte, poi sali fino a 10"
_STRENGTH_REPS = "5-15 volte · 1 min di pausa · 2-4 giri"
_HOLD_REPS = "5-15 spinte, tieni qualche secondo · 2-4 giri"
_ACTIVATE_REPS = "8-10 volte"

_GENTLE_NOTE = (
    "Ogni giorno se riesci. Un po' di fastidio all'inizio è normale, ma deve "
    "calmarsi ripetendo e non restare dopo o il giorno dopo."
)
_STRENGTH_NOTE = (
    "Dal più facile al più difficile: avanzi tu con «più difficile». Un fastidio "
    "leggero va bene. Dolore forte o insolito, gonfiore o meno forza dopo vuol dire "
    "troppo: la prossima volta fai meno o scegli un esercizio più facile."
)
_ACTIVATE_NOTE = (
    "Dal più facile al più difficile: avanzi tu con «più difficile». All'inizio "
    "a giorni alterni. Se il dolore dura più di 20 minuti dopo, o il giorno dopo "
    "stai peggio, fai meno ripetizioni."
)

# Each exercise's image is the id of its getUBetter video: the still frame is
# uploaded to Cloudinary under that id (`dispensa exercises upload-images`), never
# committed here.
WRIST_ROUTINE: tuple[RoutineCategory, ...] = (
    RoutineCategory(
        name="Mobilize",
        color="#7C9885",
        tint="#f2f6f3",
        note=_GENTLE_NOTE,
        exercises=(
            RoutineExercise(
                id="tendon-glides",
                name="Tendon Glides",
                image="836921740",
                reps=_GENTLE_REPS,
                tip=(
                    "Gomito sul tavolo: piega alle nocche (tavolino), raddrizza, "
                    "piega le articolazioni centrali (uncino), chiudi le punte "
                    "piatte sul palmo, poi pugno pieno. Guarda il video per le forme."
                ),
            ),
            RoutineExercise(
                id="finger-spread",
                name="Finger Spread and Close",
                image="836921782",
                reps=_GENTLE_REPS,
                tip="Mano davanti a te: apri bene le dita, poi richiudile.",
            ),
            RoutineExercise(
                id="thumb-opposition",
                name="Thumb Opposition",
                image="836921811",
                reps=_GENTLE_REPS,
                tip=(
                    "Tocca con il pollice la punta di ogni dito, dall'indice al "
                    "mignolo. Poi, se va bene, il centro e la base di ogni dito."
                ),
            ),
            RoutineExercise(
                id="thumb-movements",
                name="Thumb Movements",
                image="836918174",
                reps=_GENTLE_REPS,
                tip=(
                    "Gomito sul tavolo: allontana il pollice dalle dita a «L» e "
                    "torna. Il video mostra anche avanti-indietro, sollevarlo con "
                    "la mano piatta e i cerchi."
                ),
            ),
            RoutineExercise(
                id="wrist-flexion-extension",
                name="Wrist Flexion and Extension",
                image="794917760",
                reps=_GENTLE_REPS,
                tip=(
                    "Sostieni l'avambraccio con l'altra mano. Polso indietro (dita "
                    "in su), poi avanti (dita in giù). Resta in un'ampiezza comoda."
                ),
            ),
            RoutineExercise(
                id="wrist-side-to-side",
                name="Side-to-Side Wrist",
                image="836921841",
                reps=_GENTLE_REPS,
                tip=(
                    "Palmo in su, l'altra mano tiene il polso. Piega verso il "
                    "pollice e torna al centro, poi verso il mignolo."
                ),
            ),
            RoutineExercise(
                id="forearm-rotation",
                name="Forearm Rotation",
                image="794929160",
                reps=_GENTLE_REPS,
                tip=(
                    "Sostieni l'avambraccio. Gira il palmo verso il soffitto, poi "
                    "verso il pavimento, in un'ampiezza comoda."
                ),
            ),
            RoutineExercise(
                id="elbow-extension-supported",
                name="Elbow Extension, Hands Supported",
                image="818322856",
                reps=_GENTLE_REPS,
                tip=(
                    "Mani piatte su tavolo o piano, gomiti più dritti che puoi. "
                    "Carica piano il peso spingendo via il piano. Carica il polso: "
                    "se dà fastidio, guarda le alternative nel video."
                ),
            ),
        ),
    ),
    RoutineCategory(
        name="Move",
        color="#6B8CAE",
        tint="#f0f4f8",
        note=_GENTLE_NOTE,
        exercises=(
            RoutineExercise(
                id="neck-movements",
                name="Neck Movements",
                image="795251833",
                reps=_GENTLE_REPS,
                tip=(
                    "Seduta, spalle rilassate. Mento verso il petto, poi guarda in "
                    "su. Al centro, gira la testa da un lato, pausa, poi dall'altro."
                ),
            ),
            RoutineExercise(
                id="seated-rotation",
                name="Seated Upper-Body Rotation",
                image="795252085",
                reps=_GENTLE_REPS,
                tip=(
                    "Seduta, braccia incrociate sul petto. Ruota il busto da un "
                    "lato fin dove ti senti, pausa, centro, poi l'altro lato."
                ),
            ),
            RoutineExercise(
                id="shoulder-shrug",
                name="Shoulder Shrug",
                image="795251772",
                reps=_GENTLE_REPS,
                tip="Seduta: alza le spalle verso le orecchie, poi riabbassale.",
            ),
            RoutineExercise(
                id="shoulder-blade-squeeze",
                name="Shoulder Blade Squeeze",
                image="795251692",
                reps=_GENTLE_REPS,
                tip=(
                    "Seduta: avvicina le scapole senza alzarle verso le orecchie. "
                    "Tieni un attimo, poi rilassa."
                ),
            ),
            RoutineExercise(
                id="shoulder-movements",
                name="Shoulder Movements",
                image="836920176",
                reps=_GENTLE_REPS,
                tip=(
                    "In piedi, braccia lungo i fianchi, gomiti dritti: aprile di "
                    "lato e giù, poi in avanti, infine dietro di te."
                ),
            ),
            RoutineExercise(
                id="elbow-bend",
                name="Elbow Bend and Straighten",
                image="795162649",
                reps=_GENTLE_REPS,
                tip=(
                    "Piega il gomito portando la mano verso la spalla, tieni un "
                    "attimo, poi distendi. Ampiezza comoda."
                ),
            ),
        ),
    ),
    RoutineCategory(
        name="Strengthen",
        color="#B08968",
        tint="#f9f3ee",
        note=_STRENGTH_NOTE,
        exercises=(
            RoutineExercise(
                id="isometric-wrist-flexion",
                name="Isometric Wrist Flexion",
                image="795242827",
                reps=_HOLD_REPS,
                tip=(
                    "Lato dolente: gomito piegato, mano dritta, palmo in giù. "
                    "L'altra mano sotto: spingi in giù e resisti. Nessun movimento."
                ),
            ),
            RoutineExercise(
                id="isometric-wrist-extension",
                name="Isometric Wrist Extension",
                image="795165280",
                reps=_HOLD_REPS,
                tip=(
                    "Lato dolente: gomito piegato, mano dritta. L'altra mano sopra: "
                    "spingi in su contro di lei e resisti. Nessun movimento."
                ),
            ),
            RoutineExercise(
                id="isometric-side-to-side",
                name="Isometric Side-to-Side",
                image="836920094",
                reps="tieni 45 sec · 5 volte per lato",
                tip=(
                    "Braccio avanti. Palmo dell'altra mano sul lato del mignolo: "
                    "spingi contro. Poi sul lato del pollice, spingi dall'altra "
                    "parte."
                ),
            ),
            RoutineExercise(
                id="wrist-flexion-weight",
                name="Wrist Flexion with a Weight",
                image="795242433",
                reps=_STRENGTH_REPS,
                tip=(
                    "Peso in mano, gomito piegato, avambraccio sostenuto, palmo "
                    "verso di te. Porta su la mano, pausa, riabbassa piano."
                ),
            ),
            RoutineExercise(
                id="wrist-extension-weight",
                name="Wrist Extension with a Weight",
                image="795252139",
                reps=_STRENGTH_REPS,
                tip=(
                    "Avambraccio sul tavolo, polso oltre il bordo, peso piccolo, "
                    "palmo in giù. Solleva la mano, poi riabbassa piano."
                ),
            ),
            RoutineExercise(
                id="side-to-side-weight",
                name="Side-to-Side with a Weight",
                image="836920133",
                reps=_STRENGTH_REPS,
                tip=(
                    "Braccio sul tavolo, peso in mano. Lentamente polso giù verso "
                    "il pavimento, poi su verso il soffitto."
                ),
            ),
            RoutineExercise(
                id="band-rotation-palm-up",
                name="Band Rotation: Palm Up",
                image="795176903",
                reps=_STRENGTH_REPS,
                tip=(
                    "Elastico nella mano dolente, fissato sotto con l'altra mano. "
                    "Gira piano fino a palmo in su, poi torna controllando."
                ),
            ),
            RoutineExercise(
                id="band-rotation-palm-down",
                name="Band Rotation: Palm Down",
                image="795242580",
                reps=_STRENGTH_REPS,
                tip=(
                    "Elastico nelle due mani, pollici in su. Lato dolente fermo, "
                    "l'altra mano incrocia sopra l'avambraccio. Gira palmo in giù, "
                    "pausa, torna. Guarda il video per la presa."
                ),
            ),
        ),
    ),
    RoutineCategory(
        name="Activate",
        color="#A0616A",
        tint="#faf1f1",
        note=_ACTIVATE_NOTE,
        exercises=(
            RoutineExercise(
                id="wall-press",
                name="Wall Press",
                image="816483100",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Davanti al muro, mani all'altezza delle spalle. Scendi verso "
                    "il muro inspirando, spingi via espirando."
                ),
            ),
            RoutineExercise(
                id="overhead-press",
                name="Overhead Press",
                image="680868846",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Bastone o scopa un po' più larga delle spalle: spingi sopra la "
                    "testa a braccia tese, busto dritto. Variante: un braccio con "
                    "una bottiglietta."
                ),
            ),
            RoutineExercise(
                id="bicep-curl",
                name="Bicep Curl",
                image="813331431",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Bottiglia o lattina in mano, gomito vicino al fianco, pollice "
                    "in su. Porta verso la spalla, riabbassa lentamente."
                ),
            ),
            RoutineExercise(
                id="tricep-dip",
                name="Tricep Dip",
                image="816483044",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Mani sul bordo di sedia o gradino dietro di te: piega i gomiti "
                    "e risali. Tutto il peso va sui polsi: saltalo se ti fa male."
                ),
            ),
            RoutineExercise(
                id="supported-row",
                name="Supported Bent-Over Row",
                image="560463689",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Appoggiati a sedia o tavolo. Peso nell'altra mano: tira verso "
                    "il petto portando indietro la scapola, poi riabbassa."
                ),
            ),
            RoutineExercise(
                id="face-pull",
                name="Face Pull",
                image="680869462",
                reps=_ACTIVATE_REPS,
                tip=(
                    "Elastico: tira verso i lati del viso, gomiti alti. Controlla "
                    "prima che l'elastico sia integro e l'ancoraggio sicuro."
                ),
            ),
        ),
    ),
)
