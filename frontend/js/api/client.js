// @ts-check

/**
 * Servings one recipe adds to one category (0.5 = half a portion).
 * @typedef {object} CategoryServing
 * @property {string} category
 * @property {number} servings
 */

/**
 * @typedef {object} RecipeSummary
 * @property {string} code
 * @property {string | null} title Absent on saves that were never extracted.
 * @property {string | null} description
 * @property {string | null} author_username
 * @property {string} cuisine_type
 * @property {string} meal_type
 * @property {string} dish_type
 * @property {string} difficulty
 * @property {string | null} total_time
 * @property {number | null} base_servings
 * @property {string[]} dietary_tags
 * @property {string[]} proteins
 * @property {string[]} mediterranean_categories
 * @property {CategoryServing[]} category_servings Weights the balance counts.
 * @property {string | null} thumbnail_url
 * @property {string | null} cloudinary_url
 * @property {boolean} is_favorite
 * @property {boolean} has_ingredients
 * @property {boolean} has_instructions
 * @property {number | null} [score] Similarity rank; only set by semantic search.
 */

/**
 * A slim recipe plus the server-derived fields Browse filters on locally (D27).
 * @typedef {RecipeSummary & {
 *   is_recipe: boolean,
 *   is_complete: boolean,
 *   facets: string[],
 *   search_text: string,
 * }} RecipeIndexEntry
 */

/**
 * @typedef {object} RecipeIndex
 * @property {RecipeIndexEntry[]} recipes Ordered by code, like GET /recipes.
 * @property {string[][]} synonyms Lowercased cross-language synonym groups.
 */

/**
 * @typedef {object} MedCategory
 * @property {string} category
 * @property {number} servings
 * @property {boolean} is_oily_fish
 */

/**
 * @typedef {object} RecipeDetail
 * @property {string} code
 * @property {"instagram" | "manual"} source
 * @property {string | null} author_username
 * @property {string} summary "" when the extractor wrote none
 * @property {string | null} title
 * @property {string[]} ingredients
 * @property {string[]} instructions
 * @property {string} cuisine_type
 * @property {string} meal_type
 * @property {string} dish_type
 * @property {string} difficulty
 * @property {string} course
 * @property {string[]} dietary_tags
 * @property {string[]} health_tags
 * @property {string[]} proteins
 * @property {string[]} vegetables
 * @property {string[]} grains_starches
 * @property {string[]} herbs_spices
 * @property {string[]} cooking_methods
 * @property {string[]} equipment
 * @property {MedCategory[]} mediterranean_categories
 * @property {string | null} prep_time
 * @property {string | null} cook_time
 * @property {string | null} total_time
 * @property {number | null} base_servings
 * @property {string | null} thumbnail_url
 * @property {string | null} cloudinary_url
 * @property {string | null} skill_level
 * @property {string} language two-letter code for the verbatim content
 * @property {boolean} archived
 * @property {string[]} edited_fields
 * @property {boolean} is_favorite
 * @property {string | null} user_notes
 */

/**
 * @typedef {object} VersionInfo
 * @property {string} version
 * @property {string} commit
 * @property {string} deployment Platform deployment id; shown when there is no commit.
 */

/**
 * @typedef {object} RecipeFilters
 * @property {string} [q]
 * @property {string} [cuisine]
 * @property {string} [meal_type]
 * @property {string} [dish_type]
 * @property {string} [difficulty]
 * @property {string} [dietary_tag]
 * @property {string} [protein]
 * @property {string[]} [protein_category] Repeatable; OR-matched by the server.
 * @property {string[]} [ingredient] Repeatable; AND-matched by the server.
 * @property {boolean} [is_recipe]
 * @property {boolean} [complete] Has both ingredients and a method.
 * @property {boolean} [is_favorite]
 */

/**
 * Segment totals, nested widest last: complete ⊆ recipes ⊆ all_saves.
 * @typedef {object} RecipeCounts
 * @property {number} complete
 * @property {number} recipes
 * @property {number} all_saves
 */

/**
 * @typedef {object} PlannedMeal
 * @property {number | null} id Null until the server assigns one.
 * @property {string} day ISO date.
 * @property {"lunch" | "dinner"} meal
 * @property {string} recipe_code
 * @property {number} portions
 */

/**
 * @typedef {object} CategoryStatus
 * @property {string} category
 * @property {number} planned
 * @property {number} min_servings
 * @property {number | null} max_servings
 * @property {"under" | "ok" | "over"} state
 */

/**
 * @typedef {object} GapSuggestion
 * @property {string} category
 * @property {RecipeSummary[]} recipes
 */

/**
 * Plan + balance + suggestions in one payload; the FE does no balance math.
 * @typedef {object} PlanResponse
 * @property {string} week_start ISO date (a Monday).
 * @property {PlannedMeal[]} meals
 * @property {CategoryStatus[]} balance
 * @property {number} oily_fish
 * @property {GapSuggestion[]} suggestions
 */

const API_BASE = "/api";

/**
 * @param {string} path
 * @param {RequestInit} [options]
 * @returns {Promise<unknown>}
 */
async function apiFetch(path, options) {
  const res = await fetch(API_BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 401) {
    await redirectToLogin(res);
    throw new Error("You are signed out. Sign in to continue.");
  }
  if (!res.ok) {
    throw new ApiError(res.status, path);
  }
  return res.json();
}

/** A request the server answered with an error status. */
export class ApiError extends Error {
  /**
   * @param {number} status
   * @param {string} path
   */
  constructor(status, path) {
    super(`Request failed (${status}): ${path}`);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Where the page was when the session ran out, restored after signing in. */
export const RETURN_HASH_KEY = "dispensa.returnHash";
/** When this tab last left for the login, to stop a redirect loop. */
const LOGIN_ATTEMPT_KEY = "dispensa.loginAttempt";
/** A second 401 this soon after a login means the session did not stick. */
const LOGIN_RETRY_MS = 60000;

let leavingForLogin = false;

/**
 * True when this tab came back from the login less than a minute ago.
 * @returns {boolean}
 */
function justTriedLogin() {
  try {
    const last = Number(window.sessionStorage.getItem(LOGIN_ATTEMPT_KEY));
    return last > 0 && Date.now() - last < LOGIN_RETRY_MS;
  } catch {
    return false;
  }
}

/**
 * Send a signed-out owner to the web login, once. A shared recipe page stays
 * put (a friend with the link is not asked to sign in), and so does a tab that
 * has just come back from the login: redirecting again would loop forever.
 * Resolves only when the page is staying; while leaving it never resolves, so
 * the caller shows no error on a page that is about to be replaced.
 * @param {Response} res
 * @returns {Promise<void>}
 */
async function redirectToLogin(res) {
  if (leavingForLogin) {
    return new Promise(() => {});
  }
  if (window.location.hash.startsWith("#recipe/") || justTriedLogin()) {
    return;
  }
  /** @type {{ login_url?: unknown }} */
  let body;
  try {
    body = await res.clone().json();
  } catch {
    return;
  }
  if (typeof body.login_url !== "string" || !body.login_url.startsWith("/")) {
    return;
  }
  try {
    window.sessionStorage.setItem(RETURN_HASH_KEY, window.location.hash);
    window.sessionStorage.setItem(LOGIN_ATTEMPT_KEY, String(Date.now()));
  } catch {
    // Private mode: sign-in still works, it just lands on the home page.
  }
  leavingForLogin = true;
  window.location.assign(body.login_url);
  return new Promise(() => {});
}

/** @typedef {import("../lib/shellState.js").SessionInfo} SessionInfo */

/**
 * Whether this browser holds a web-login session; null when the web login is
 * not enabled on this server.
 * @returns {Promise<SessionInfo | null>}
 */
export async function getSession() {
  const res = await fetch("/auth/session");
  if (!res.ok) {
    return null;
  }
  return /** @type {SessionInfo} */ (await res.json());
}

/**
 * Sign out of this browser.
 * @returns {Promise<void>}
 */
export async function signOut() {
  await fetch("/auth/logout", { method: "POST" });
}

/**
 * Serialise filters into query parameters, dropping empty values.
 * Array values repeat the key, which is how the API reads multi-value facets.
 * @param {RecipeFilters} [filters]
 * @returns {URLSearchParams}
 */
function toParams(filters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters ?? {})) {
    if (Array.isArray(value)) {
      for (const item of value) {
        params.append(key, item);
      }
    } else if (value !== "" && value !== undefined && value !== null) {
      params.set(key, String(value));
    }
  }
  return params;
}

/**
 * List recipes matching the given filters, optionally paginated.
 * @param {RecipeFilters} [filters]
 * @param {{ limit?: number, offset?: number }} [page]
 * @returns {Promise<RecipeSummary[]>}
 */
export async function getRecipes(filters, page) {
  const params = toParams(filters);
  if (page?.limit !== undefined) {
    params.set("limit", String(page.limit));
  }
  if (page?.offset !== undefined) {
    params.set("offset", String(page.offset));
  }
  const query = params.toString();
  const result = await apiFetch(query ? `/recipes?${query}` : "/recipes");
  return /** @type {RecipeSummary[]} */ (result);
}

/**
 * Rank recipes by meaning against `filters.q`, under the same facets as getRecipes.
 * Returns [] for an empty query without making a request.
 * @param {RecipeFilters} [filters]
 * @param {number} [limit]
 * @returns {Promise<RecipeSummary[]>}
 */
export async function searchRecipesSemantic(filters, limit) {
  if (!filters?.q || filters.q.trim() === "") {
    return [];
  }
  const params = toParams(filters);
  if (limit !== undefined) {
    params.set("limit", String(limit));
  }
  const result = await apiFetch(`/recipes/semantic?${params.toString()}`);
  return /** @type {RecipeSummary[]} */ (result);
}

/**
 * Fetch every recipe's slim index entry and the synonym groups in one call.
 * Callers should go through lib/recipeIndex.js, which fetches once per session.
 * @returns {Promise<RecipeIndex>}
 */
export async function getRecipeIndex() {
  const result = await apiFetch("/recipes/index");
  return /** @type {RecipeIndex} */ (result);
}

/**
 * Fetch a single recipe by shortcode.
 * @param {string} code
 * @returns {Promise<RecipeDetail>}
 */
export async function getRecipe(code) {
  const result = await apiFetch(`/recipes/${encodeURIComponent(code)}`);
  return /** @type {RecipeDetail} */ (result);
}

/**
 * Fetch the deployed application version and source commit.
 * @returns {Promise<VersionInfo>}
 */
export async function getVersion() {
  // Always ask the server: this is how a stale page notices a new deployment.
  const result = await apiFetch("/version", { cache: "no-store" });
  return /** @type {VersionInfo} */ (result);
}

/**
 * Fetch a week's plan, balance, and gap suggestions in one payload.
 * @param {string} weekStart ISO date (must be a Monday).
 * @returns {Promise<PlanResponse>}
 */
export async function getPlan(weekStart) {
  const result = await apiFetch(`/plans/${weekStart}`);
  return /** @type {PlanResponse} */ (result);
}

/**
 * One needed ingredient under its canonical name, keeping the raw recipe lines.
 * @typedef {object} ShoppingItem
 * @property {string} name
 * @property {string[]} raw_lines
 * @property {boolean} running_low Marked running low in the pantry.
 */

/**
 * Shopping items grouped by the supermarket aisle they belong to.
 * @typedef {object} AisleGroup
 * @property {string} aisle
 * @property {ShoppingItem[]} items
 */

/**
 * The week's not-in-pantry ingredients, grouped by aisle.
 * @param {string} weekStart
 * @returns {Promise<AisleGroup[]>}
 */
export async function getShoppingList(weekStart) {
  const result = await apiFetch(`/plans/${weekStart}/shopping-list`);
  return /** @type {AisleGroup[]} */ (result);
}

/**
 * One thing the kitchen has.
 * @typedef {object} PantryItem
 * @property {number | null} id
 * @property {string} name
 * @property {"staple" | "fresh"} kind
 * @property {string} location fridge | freezer | pantry | unknown
 * @property {string} food_group spices | pasta | grains | … | unknown (D59)
 * @property {string} quantity Free text, may be "".
 * @property {string | null} expires ISO date, or null.
 * @property {boolean} running_low Nearly gone: on the shopping list.
 */

/**
 * One kitchen's pantry: where you are now, unless a kitchen is named.
 * @param {number | null} [kitchenId]
 * @returns {Promise<PantryItem[]>}
 */
export async function getPantry(kitchenId) {
  const query = kitchenId == null ? "" : `?kitchen_id=${kitchenId}`;
  return /** @type {PantryItem[]} */ (await apiFetch(`/pantry${query}`));
}

/**
 * The group and place a name suggests, to prefill the add form.
 * @param {string} name
 * @returns {Promise<{ food_group: string, location: string }>}
 */
export async function guessPantryItem(name) {
  return /** @type {{ food_group: string, location: string }} */ (
    await apiFetch(`/pantry/guess?name=${encodeURIComponent(name)}`)
  );
}

/**
 * Add a pantry item to a kitchen (where you are now, unless one is named).
 * A group or place left out is guessed by the server from the name.
 * @param {{ name: string, kind: string, location?: string, food_group?: string, quantity: string, expires: string | null }} item
 * @param {number | null} [kitchenId]
 * @returns {Promise<PantryItem>}
 */
export async function addPantryItem(item, kitchenId) {
  const query = kitchenId == null ? "" : `?kitchen_id=${kitchenId}`;
  return /** @type {PantryItem} */ (
    await apiFetch(`/pantry${query}`, { method: "POST", body: JSON.stringify(item) })
  );
}

/**
 * @typedef {object} Kitchen
 * @property {number} id
 * @property {string} name
 * @property {boolean} is_home
 * @property {boolean} is_current Whether you are in it now.
 */

/**
 * @typedef {object} Settings
 * @property {number} current_kitchen_id
 * @property {Kitchen[]} kitchens Home first, then by name.
 */

/**
 * Where you are now and every kitchen you can switch to.
 * @returns {Promise<Settings>}
 */
export async function getSettings() {
  return /** @type {Settings} */ (await apiFetch("/settings"));
}

/**
 * Say which kitchen you are in; it stays until you switch back.
 * @param {number} kitchenId
 * @returns {Promise<Settings>}
 */
export async function setCurrentKitchen(kitchenId) {
  return /** @type {Settings} */ (
    await apiFetch("/settings", {
      method: "PATCH",
      body: JSON.stringify({ current_kitchen_id: kitchenId }),
    })
  );
}

/**
 * @param {string} name
 * @returns {Promise<Settings>}
 */
export async function addKitchen(name) {
  return /** @type {Settings} */ (
    await apiFetch("/kitchens", { method: "POST", body: JSON.stringify({ name }) })
  );
}

/**
 * @param {number} id
 * @param {string} name
 * @returns {Promise<Settings>}
 */
export async function renameKitchen(id, name) {
  return /** @type {Settings} */ (
    await apiFetch(`/kitchens/${id}`, { method: "PATCH", body: JSON.stringify({ name }) })
  );
}

/**
 * Remove a kitchen; whatever it held moves to Home.
 * @param {number} id
 * @returns {Promise<Settings>}
 */
export async function removeKitchen(id) {
  return /** @type {Settings} */ (await apiFetch(`/kitchens/${id}`, { method: "DELETE" }));
}

/**
 * Edit a pantry item; only the provided fields change. Changing location moves
 * it to another section.
 * @param {number} id
 * @param {{ name?: string, location?: string, food_group?: string, quantity?: string, expires?: string | null, running_low?: boolean }} patch
 * @returns {Promise<PantryItem>}
 */
export async function updatePantryItem(id, patch) {
  return /** @type {PantryItem} */ (
    await apiFetch(`/pantry/${id}`, { method: "PATCH", body: JSON.stringify(patch) })
  );
}

/**
 * Remove a pantry item by id (204, no body).
 * @param {number} id
 * @returns {Promise<void>}
 */
export async function deletePantryItem(id) {
  const res = await fetch(`${API_BASE}/pantry/${id}`, { method: "DELETE" });
  if (!res.ok) {
    throw new Error(`Request failed (${res.status}): /pantry/${id}`);
  }
}

/**
 * A shared link in the capture queue.
 * @typedef {object} PendingLink
 * @property {string} code
 * @property {string} url
 * @property {string | null} caption
 * @property {string | null} thumbnail_url
 * @property {string} status new | ready | extracting | imported | failed
 * @property {string} created_at
 * @property {string | null} [imported_at] when it last became a recipe
 * @property {string | null} [caption_lookup] what reading the caption from
 *   Instagram found, on the response that tried: found | no_caption |
 *   login_wall | rate_limited | not_found | failed
 */

/**
 * @returns {Promise<PendingLink[]>}
 */
export async function getQueue() {
  return /** @type {PendingLink[]} */ (await apiFetch("/instagram/queue"));
}

/**
 * Queue a shared Instagram URL; the server reads its caption unless told not to.
 * Rejects with an ApiError of status 409 when the post is already a recipe.
 * @param {string} url
 * @param {{ readCaption?: boolean }} [options]
 * @returns {Promise<PendingLink>}
 */
export async function queueLink(url, { readCaption = true } = {}) {
  return /** @type {PendingLink} */ (
    await apiFetch("/instagram/queue", {
      method: "POST",
      body: JSON.stringify({ url, read_caption: readCaption }),
    })
  );
}

/**
 * Try reading a queued link's caption from Instagram again.
 * @param {string} code
 * @returns {Promise<PendingLink>}
 */
export async function lookUpCaption(code) {
  return /** @type {PendingLink} */ (
    await apiFetch(`/instagram/queue/${code}/caption-lookup`, { method: "POST" })
  );
}

/**
 * Extract a queued link's recipe now from the given text (its caption or your
 * notes). Rejects with an ApiError of status 502 when the AI call fails.
 * @param {string} code
 * @param {string} caption
 * @returns {Promise<PendingLink>}
 */
export async function reextractQueued(code, caption) {
  return /** @type {PendingLink} */ (
    await apiFetch(`/instagram/queue/${code}/reextract`, {
      method: "POST",
      body: JSON.stringify({ caption }),
    })
  );
}

/**
 * Paste the full caption onto a queued link.
 * @param {string} code
 * @param {string} caption
 * @returns {Promise<PendingLink>}
 */
export async function pasteCaption(code, caption) {
  return /** @type {PendingLink} */ (
    await apiFetch(`/instagram/queue/${code}`, {
      method: "PATCH",
      body: JSON.stringify({ caption }),
    })
  );
}

/**
 * Remove a link from the queue (204, no body).
 * @param {string} code
 * @returns {Promise<void>}
 */
export async function deleteQueued(code) {
  const res = await fetch(`${API_BASE}/instagram/queue/${code}`, { method: "DELETE" });
  if (!res.ok) {
    throw new Error(`Request failed (${res.status}): /instagram/queue/${code}`);
  }
}

/**
 * Submit an OpenAI batch for the ready queue items. Returns how many were sent.
 * @returns {Promise<number>}
 */
export async function extractQueue() {
  const result = /** @type {{ count: number }} */ (
    await apiFetch("/instagram/queue/extract", { method: "POST" })
  );
  return result.count;
}

/**
 * Import a finished batch into recipes. Returns how many were imported.
 * @returns {Promise<number>}
 */
export async function importQueue() {
  const result = /** @type {{ count: number }} */ (
    await apiFetch("/instagram/queue/import", { method: "POST" })
  );
  return result.count;
}

/**
 * @typedef {object} MealCreateBody
 * @property {string} day ISO date.
 * @property {"lunch" | "dinner"} meal
 * @property {string} recipe_code
 * @property {number} [portions]
 */

/**
 * Add a dish to a (day, meal) slot beside any already there (D34). Adding a
 * recipe the slot already holds only updates its portions.
 * @param {string} weekStart
 * @param {MealCreateBody} meal
 * @returns {Promise<PlanResponse>}
 */
export async function addMeal(weekStart, meal) {
  const result = await apiFetch(`/plans/${weekStart}/meals`, {
    method: "POST",
    body: JSON.stringify(meal),
  });
  return /** @type {PlanResponse} */ (result);
}

/**
 * @typedef {object} MealUpdateBody
 * @property {string} recipe_code
 * @property {number} [portions]
 */

/**
 * Swap the recipe or portions of one planned dish, by its id.
 * @param {string} weekStart
 * @param {number} mealId
 * @param {MealUpdateBody} meal
 * @returns {Promise<PlanResponse>}
 */
export async function updateMeal(weekStart, mealId, meal) {
  const result = await apiFetch(`/plans/${weekStart}/meals/${mealId}`, {
    method: "PUT",
    body: JSON.stringify(meal),
  });
  return /** @type {PlanResponse} */ (result);
}

/**
 * @typedef {object} MealMoveBody
 * @property {string} day ISO date, inside the same week.
 * @property {"lunch" | "dinner"} meal
 */

/**
 * Move one planned dish to another (day, meal) of its week, keeping its
 * recipe and portions. 422 when that slot already holds the same recipe.
 * @param {string} weekStart
 * @param {number} mealId
 * @param {MealMoveBody} target
 * @returns {Promise<PlanResponse>}
 */
export async function moveMeal(weekStart, mealId, target) {
  const result = await apiFetch(`/plans/${weekStart}/meals/${mealId}/move`, {
    method: "POST",
    body: JSON.stringify(target),
  });
  return /** @type {PlanResponse} */ (result);
}

/**
 * Remove one planned dish from the plan.
 * @param {string} weekStart
 * @param {number} mealId
 * @returns {Promise<PlanResponse>}
 */
export async function deleteMeal(weekStart, mealId) {
  const result = await apiFetch(`/plans/${weekStart}/meals/${mealId}`, {
    method: "DELETE",
  });
  return /** @type {PlanResponse} */ (result);
}

/**
 * A hand-written recipe (D23), saved as source=manual. `inspired_by` lists the
 * codes of the saves it is a version of.
 * @typedef {object} RecipeDraft
 * @property {string} title
 * @property {string[]} ingredients
 * @property {string[]} instructions
 * @property {MedCategory[]} mediterranean_categories
 * @property {string[]} inspired_by
 */

/**
 * Save a hand-written recipe and return it as stored, with its new code.
 * @param {RecipeDraft} draft
 * @returns {Promise<RecipeDetail>}
 */
export async function createRecipe(draft) {
  const result = await apiFetch("/recipes", {
    method: "POST",
    body: JSON.stringify(draft),
  });
  return /** @type {RecipeDetail} */ (result);
}

/**
 * Apply a partial update (favourite, notes, servings) to a recipe.
 * @param {string} code
 * @param {Partial<Pick<RecipeDetail, "is_favorite" | "user_notes" | "base_servings">>} patch
 * @returns {Promise<RecipeDetail>}
 */
export async function updateRecipe(code, patch) {
  const result = await apiFetch(`/recipes/${encodeURIComponent(code)}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
  return /** @type {RecipeDetail} */ (result);
}

/**
 * The VAPID public key for Web Push, or null when the server has push off.
 * @returns {Promise<string | null>}
 */
export async function getPushKey() {
  const res = await fetch(`${API_BASE}/push/key`);
  if (res.status === 404) {
    return null;
  }
  if (!res.ok) {
    throw new ApiError(res.status, "/push/key");
  }
  const body = /** @type {{ public_key: string }} */ (await res.json());
  return body.public_key;
}

/**
 * Ask the server to push "time's up" to this browser in `seconds`.
 * @param {string} id
 * @param {PushSubscriptionJSON} subscription
 * @param {string} label
 * @param {number} seconds
 * @returns {Promise<void>}
 */
export async function putTimerAlert(id, subscription, label, seconds) {
  const res = await fetch(`${API_BASE}/push/alerts/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subscription, label, seconds }),
  });
  if (!res.ok) {
    throw new ApiError(res.status, "/push/alerts");
  }
}

/**
 * Cancel a timer's push.
 * @param {string} id
 * @returns {Promise<void>}
 */
export async function deleteTimerAlert(id) {
  const res = await fetch(`${API_BASE}/push/alerts/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new ApiError(res.status, "/push/alerts");
  }
}

/**
 * @typedef {object} FoodEntry
 * @property {number | null} id
 * @property {string} meal "breakfast", "lunch", "dinner" or "snack"
 * @property {string} name
 * @property {number} portions
 * @property {number} kcal for all the portions
 * @property {boolean} is_estimate
 * @property {string | null} recipe_code
 */

/**
 * A planned dish: what was eaten of it, or one portion while it is to come.
 * @typedef {object} DishCalories
 * @property {number | null} meal_id The planned meal's id.
 * @property {number} kcal
 * @property {boolean} is_estimate
 * @property {boolean} is_eaten
 */

/**
 * One day of the plan in calories; the server does the sums.
 * @typedef {object} FoodDay
 * @property {string} day ISO date
 * @property {number} eaten_kcal
 * @property {number} planned_kcal one portion of each dish still to come
 * @property {number | null} target_kcal null until one is chosen
 * @property {number | null} left_kcal after eating the plan; below zero when over
 * @property {number} uncounted_dishes dishes to come with no calories yet
 * @property {DishCalories[]} dishes only those with calories
 * @property {FoodEntry[]} extras food that was not on the plan
 */

/**
 * The calories of a plan week, Monday to Sunday.
 * @param {string} weekStart ISO date of its Monday
 * @param {string} today ISO date, the person's own day
 * @returns {Promise<FoodDay[]>}
 */
export async function getFoodWeek(weekStart, today) {
  return /** @type {FoodDay[]} */ (await apiFetch(`/food-log/${weekStart}?today=${today}`));
}

/**
 * @typedef {object} ExerciseCard
 * @property {string} key "program:exercise-id", as used in nudge links
 * @property {string} program
 * @property {string} category
 * @property {string} exercise_id
 * @property {string} exercise
 * @property {string} reps
 * @property {string} tip
 * @property {string | null} image_url
 * @property {string[]} active_days this week's ISO dates with an exercise logged
 */

/**
 * @typedef {object} Nudges
 * @property {boolean} on
 * @property {number} first_hour
 * @property {number} last_hour
 * @property {number} per_day
 */

/**
 * One exercise to do now: the one a nudge named, or a random gentle one.
 * @param {string} day today, ISO date
 * @param {{ show?: string, skip?: string[] }} choice
 * @returns {Promise<ExerciseCard>}
 */
export async function getExerciseCard(day, { show, skip = [] }) {
  const query = new URLSearchParams({ day });
  if (show) {
    query.set("show", show);
  }
  for (const key of skip) {
    query.append("skip", key);
  }
  const card = await apiFetch(`/exercise-nudges/card?${query}`);
  return /** @type {ExerciseCard} */ (card);
}

/**
 * @typedef {"back" | "wrist"} ExerciseProgram
 */

/**
 * @typedef {object} RoutineExercise
 * @property {string} id
 * @property {string} name
 * @property {string} pose the stick figure to draw, or ""
 * @property {string | null} image_url
 * @property {string} reps
 * @property {string} tip
 */

/**
 * @typedef {object} RoutineCategory
 * @property {string} name
 * @property {string} color
 * @property {string} tint
 * @property {string | null} note
 * @property {RoutineExercise[]} exercises easiest first
 */

/**
 * @typedef {object} LoggedExercise
 * @property {string} client_id
 * @property {string} exercise_id
 * @property {string} exercise
 * @property {string} program
 * @property {string} category
 * @property {string} done_on ISO date, the day the person lived
 * @property {string} completed_at ISO moment
 */

/**
 * @param {ExerciseProgram} program
 * @returns {Promise<RoutineCategory[]>}
 */
export async function getExerciseRoutine(program) {
  const routine = await apiFetch(`/exercise-log/routine?program=${program}`);
  return /** @type {RoutineCategory[]} */ (routine);
}

/**
 * What was logged from start to end, both included, oldest first.
 * @param {ExerciseProgram} program
 * @param {{ start: string, end: string }} days ISO dates
 * @returns {Promise<LoggedExercise[]>}
 */
export async function getLoggedExercises(program, { start, end }) {
  const query = new URLSearchParams({ program, start, end });
  const rows = await apiFetch(`/exercise-log/range?${query}`);
  return /** @type {LoggedExercise[]} */ (rows);
}

/**
 * Log a done exercise; sending the same client_id again is harmless.
 * @param {LoggedExercise} body
 * @returns {Promise<LoggedExercise>}
 */
export async function logExercise(body) {
  const saved = await apiFetch("/exercise-log", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return /** @type {LoggedExercise} */ (saved);
}

/** @returns {Promise<Nudges>} */
export async function getNudges() {
  return /** @type {Nudges} */ (await apiFetch("/exercise-nudges"));
}

/**
 * Send exercise nudges to this browser.
 * @param {PushSubscriptionJSON} subscription
 * @param {string} timeZone IANA name
 * @returns {Promise<Nudges>}
 */
export async function turnOnNudges(subscription, timeZone) {
  const nudges = await apiFetch("/exercise-nudges", {
    method: "PUT",
    body: JSON.stringify({ subscription, time_zone: timeZone }),
  });
  return /** @type {Nudges} */ (nudges);
}

/**
 * @param {number} firstHour
 * @param {number} lastHour
 * @returns {Promise<Nudges>}
 */
export async function changeNudgeHours(firstHour, lastHour) {
  const nudges = await apiFetch("/exercise-nudges/hours", {
    method: "PUT",
    body: JSON.stringify({ hours: { first_hour: firstHour, last_hour: lastHour } }),
  });
  return /** @type {Nudges} */ (nudges);
}

/** @returns {Promise<void>} */
export async function turnOffNudges() {
  const res = await fetch(`${API_BASE}/exercise-nudges`, { method: "DELETE" });
  if (!res.ok) {
    throw new ApiError(res.status, "/exercise-nudges");
  }
}
