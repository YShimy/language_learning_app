// Thin client for the Deutsch API. The login token lives in localStorage on this
// device only; the password itself is never stored.

export type Card = { kind: "word" | "mistake"; id: number; front: string; back: string; note: string | null };
export type Word = {
  id: number;
  article: string | null;
  lemma: string;
  plural: string | null;
  translation: string;
  example: string | null;
  example_translation: string | null;
  cloze: string | null;
  pos: string | null;
  topic: string | null;
  starred: boolean;
  strength: "new" | "learning" | "strong";
  lapses: number;
  difficult: boolean;
};
export type ItemRef = { kind: "word" | "mistake" | "drill"; id: number };
export type ExerciseType =
  | "choose_de_en" | "choose_en_de" | "listen_choose" | "listen_type" | "pick_article"
  | "fill_choose" | "fill_type" | "type_german" | "reorder" | "match_pairs" | "fix_choose" | "fix_type" | "translate";
export type Exercise = {
  type: ExerciseType;
  items: ItemRef[];
  production: boolean;
  prompt: string;
  audio: string | null;
  options: string[];
  answer: string;
  accept: string[];
  pairs: { item: ItemRef; left: string; right: string }[];
  tiles: string[];
  ending: string | null;
  hint: string | null;
  explanation: string | null;
  chapter: { slug: string; title: string } | null;
};
export type SessionData = { exercises: Exercise[]; due_total: number };
export type ExerciseResult = ItemRef & {
  exercise_type: ExerciseType;
  outcome: "correct" | "near" | "wrong";
  production: boolean;
};
export type Progress = {
  today: { done: number; goal: number; met: boolean };
  streak: number;
  best_streak: number;
  freezes: number;
  week: { day: string; done: number; met: boolean; frozen: boolean }[];
  timezone: string;
  streak_reminder_hour: number;
  due_now: number;
};
export type Case = "nom" | "akk" | "dat" | "gen";
export type Block =
  | { type: "decision"; title?: string | null; steps: { ask: string; answer: string; case?: Case | null; example?: string | null }[] }
  | { type: "rule"; title?: string | null; text: string }
  | { type: "table"; title?: string | null; columns: string[]; column_cases?: (Case | null)[] | null; rows: string[][]; note?: string | null }
  | { type: "cue"; kind: "mnemonic" | "warning" | "tip"; text: string }
  | { type: "example"; de: string; en: string; highlight?: string | null };
export type ChapterSummary = { slug: string; lesson: number | null; title: string; summary: string; examples: number; mistakes: number };
export type Chapter = {
  slug: string;
  lesson: number | null;
  title: string;
  summary: string;
  when_to_use: string;
  blocks: Block[];
  mistakes: { id: number; wrong: string; correct: string; rule: string | null; times_seen: number }[];
};
export type LessonStatus = "planned" | "ready" | "learned" | "review";
export type UnitSummary = {
  id: number;
  position: number;
  title: string;
  words: number;
  chapter: string | null;
  practice: string | null; // the lesson's grammar exercises
  learned: boolean;
  learned_via: string | null;
  new_words: number; // added to a learned lesson since
  status: LessonStatus;
  level: string | null;
  unit_number: number | null;
  unit_title: string | null;
  grammar: string | null;
  goals: string | null;
  kind: "lesson" | "checkpoint" | "assessment";
  review_from: number | null;
  review_to: number | null;
};
// What a practice session covers: a vocab-book topic, a grammar chapter's mistakes,
// a course lesson, or a grammar-practice topic ("mixed" for all learned ones).
export type SessionScope = { topic?: string; chapter?: string; lesson?: number; drill?: string; limit?: number };
export type DrillTopicSummary = {
  slug: string;
  lesson: number | null;
  title: string;
  summary: string;
  total: number;
  seen: number;
  right: number;
  due: number;
  solid: boolean;
  unlocked: boolean;
};
export type DrillTopic = DrillTopicSummary & { blocks: Block[]; chapter: { slug: string; title: string } | null };
export type MissionSummary = {
  slug: string;
  lesson: number;
  title: string;
  unlocked: boolean;
  times_done: number;
  goals_reached: number | null;
  goals_total: number;
};
export type Mission = MissionSummary & {
  situation: string;
  partner: string;
  opener: string;
  goals: string[];
  phrases: { de: string; en: string }[];
  feedback: string | null;
  prompt: string;
};
export type DialogueSummary = {
  slug: string;
  lesson: number;
  title: string;
  unlocked: boolean;
  times_done: number;
  last_correct: number | null;
  questions_total: number;
};
export type Dialogue = DialogueSummary & {
  setting: string;
  speakers: { name: string; voice: "female" | "male" }[];
  lines: { speaker: 0 | 1; de: string; en: string }[];
  questions: { question: string; options: string[]; answer: string; explanation: string }[];
};
export type AloudItem = { kind: "word" | "drill"; id: number; prompt: string; answer: string; seconds: number };
export type AloudRating = "said" | "almost" | "missed";
export type AloudAnswer = { kind: AloudItem["kind"]; id: number; rating: AloudRating };
export type UnitWord = { article: string | null; lemma: string; plural: string | null; translation: string; example: string | null; example_translation: string | null };
export type Unit = UnitSummary & { topic: string; preview: UnitWord[] };
export type Stats = { due_now: number; words: number; mistakes: number };
export type ImportResult = {
  words_created: number;
  words_updated: number;
  mistakes_created: number;
  mistakes_seen_again: number;
  skipped: { line: string; reason: string }[];
};

export type AccountUser = { username: string; is_admin: boolean; needs_password: boolean };
export type UserRow = {
  id: number;
  username: string;
  is_admin: boolean;
  created_at: string;
  last_seen_at: string | null;
  streak: number;
  lessons: number;
};
export type AdminOverview = { signup_open: boolean; max_users: number; users: UserRow[] };
export type LoggedIn = { token: string; user: AccountUser };

const TOKEN_STORAGE = "deutsch.token";
const USER_STORAGE = "deutsch.user"; // the last username, to prefill the login
const ADMIN_STORAGE = "deutsch.admin";
const KEY_STORAGE = "deutsch.apiKey"; // from before accounts: the owner's phone may still have it
const URL_STORAGE = "deutsch.apiUrl";
// The build can override this (VITE_API_URL); the fallback is the live API,
// so a fresh install only needs a login. Local dev: set VITE_API_URL in .env.local.
// "same-origin" = the web host passes /api on to the API itself (web/vercel.json).
const BUILD_URL = import.meta.env.VITE_API_URL || "https://deutsch-api-gcpv.onrender.com";
const DEFAULT_URL = BUILD_URL === "same-origin" ? "" : BUILD_URL;

// A free host can take about a minute to wake up; give it longer than that.
const TIMEOUT_MS = 90_000;

export const config = {
  get apiUrl(): string {
    return localStorage.getItem(URL_STORAGE) || DEFAULT_URL;
  },
};

export const auth = {
  /** What proves who we are: a login token, or the owner's old API key. */
  get credential(): string {
    return localStorage.getItem(TOKEN_STORAGE) ?? localStorage.getItem(KEY_STORAGE) ?? "";
  },
  get usesApiKey(): boolean {
    return !localStorage.getItem(TOKEN_STORAGE) && !!localStorage.getItem(KEY_STORAGE);
  },
  get lastUser(): string {
    return localStorage.getItem(USER_STORAGE) ?? "";
  },
  /** Decides only what is shown; the server checks every request itself. */
  get isAdmin(): boolean {
    return localStorage.getItem(ADMIN_STORAGE) === "1";
  },
  remember(user: AccountUser) {
    localStorage.setItem(USER_STORAGE, user.username);
    localStorage.setItem(ADMIN_STORAGE, user.is_admin ? "1" : "0");
  },
  logIn(token: string, user: AccountUser) {
    localStorage.setItem(TOKEN_STORAGE, token);
    this.remember(user);
    localStorage.removeItem(KEY_STORAGE);
  },
  clear() {
    localStorage.removeItem(TOKEN_STORAGE);
    localStorage.removeItem(ADMIN_STORAGE);
    localStorage.removeItem(KEY_STORAGE);
  },
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

// Called when a request is still pending after a few seconds, so the UI can
// say "waking the server" instead of looking frozen.
let onSlow: (slow: boolean) => void = () => {};
export function setSlowHandler(fn: (slow: boolean) => void) {
  onSlow = fn;
}

// Called when the server no longer accepts this device's login.
let onLoggedOut: () => void = () => {};
export function setLoggedOutHandler(fn: () => void) {
  onLoggedOut = fn;
}

/** The server's own words for what went wrong, where it has some. */
async function errorText(res: Response): Promise<string> {
  const detail = await res.json().then((b: { detail?: unknown }) => b.detail, () => null);
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const { loc, msg } = detail[0] as { loc: unknown[]; msg: string };
    return `${String(loc.at(-1))}: ${msg.replace(/^Value error, /, "")}`;
  }
  return `Server error ${res.status}.`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const sent = auth.credential;
  const slowTimer = setTimeout(() => onSlow(true), 3000);
  try {
    const res = await fetch(config.apiUrl + path, {
      ...init,
      headers: { ...(sent ? { authorization: `Bearer ${sent}` } : {}), ...init.headers },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!res.ok) {
      const err = new ApiError(await errorText(res), res.status);
      // Logging in is itself answered with 401 for a wrong password; any other 401
      // means the login ended, unless a newer one was made while this was on its way.
      if (res.status === 401 && !path.startsWith("/api/auth/") && sent === auth.credential) onLoggedOut();
      throw err;
    }
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "TimeoutError")
      throw new ApiError("The server didn't answer in 90 seconds.", 0);
    throw new ApiError("Can't reach the server. Check your internet connection.", 0);
  } finally {
    clearTimeout(slowTimer);
    onSlow(false);
  }
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  authStatus: () => request<{ signup_open: boolean; signup_note: string | null }>("/api/auth/status"),
  logIn: (who: { username: string; password: string; remember: boolean }) => request<LoggedIn>("/api/auth/login", json(who)),
  signUp: (who: { username: string; password: string; remember: boolean; timezone: string }) =>
    request<LoggedIn>("/api/auth/signup", json(who)),
  claim: (who: { username: string; password: string }, apiKey: string) => {
    const init = json({ ...who, remember: true });
    return request<LoggedIn>("/api/auth/claim", { ...init, headers: { ...init.headers, authorization: `Bearer ${apiKey}` } });
  },
  me: () => request<AccountUser>("/api/auth/me"),
  logOut: () => request<void>("/api/auth/logout", { method: "POST" }),
  changePassword: (current: string, next: string) => request<LoggedIn>("/api/auth/password", json({ current, new: next })),
  deleteAccount: (password: string) => request<void>("/api/auth/delete-account", json({ password })),
  adminUsers: () => request<AdminOverview>("/api/admin/users"),
  adminSignup: (open: boolean) => request<void>("/api/admin/settings", { ...json({ signup_open: open }), method: "PUT" }),
  adminResetPassword: (id: number) => request<{ username: string; password: string }>(`/api/admin/users/${id}/reset-password`, { method: "POST" }),
  adminDeleteUser: (id: number) => request<void>(`/api/admin/users/${id}`, { method: "DELETE" }),
  stats: () => request<Stats>("/api/stats"),
  due: (limit = 20) => request<Card[]>(`/api/reviews/due?limit=${limit}`),
  session: (extra = false, limit = 20, scope: SessionScope = {}) => {
    const q = new URLSearchParams({ limit: String(limit), extra: String(extra) });
    if (scope.topic) q.set("topic", scope.topic);
    if (scope.chapter) q.set("chapter", scope.chapter);
    if (scope.lesson) q.set("lesson", String(scope.lesson));
    if (scope.drill) q.set("drill", scope.drill);
    return request<SessionData>(`/api/session?${q}`);
  },
  units: () => request<UnitSummary[]>("/api/units"),
  unit: (id: number) => request<Unit>(`/api/units/${id}`),
  learnUnit: (id: number) => request<{ topic: string; words_added: number; words_already_known: number }>(`/api/units/${id}/learn`, { method: "POST" }),
  grammar: () => request<ChapterSummary[]>("/api/grammar"),
  chapter: (slug: string) => request<Chapter>(`/api/grammar/${encodeURIComponent(slug)}`),
  drillTopics: () => request<DrillTopicSummary[]>("/api/drills"),
  drillTopic: (slug: string) => request<DrillTopic>(`/api/drills/${encodeURIComponent(slug)}`),
  missions: () => request<MissionSummary[]>("/api/missions"),
  mission: (slug: string) => request<Mission>(`/api/missions/${encodeURIComponent(slug)}`),
  missionDone: (slug: string) => request<{ times_done: number }>(`/api/missions/${encodeURIComponent(slug)}/done`, { method: "POST" }),
  dialogues: () => request<DialogueSummary[]>("/api/dialogues"),
  dialogue: (slug: string) => request<Dialogue>(`/api/dialogues/${encodeURIComponent(slug)}`),
  dialogueResult: (slug: string, correct: number) =>
    request<DialogueSummary>(`/api/dialogues/${encodeURIComponent(slug)}/result`, json({ correct })),
  aloud: (limit = 10) => request<AloudItem[]>(`/api/aloud?limit=${limit}`),
  aloudAnswers: (answers: AloudAnswer[]) => request<void>("/api/aloud/answers", json({ answers })),
  results: (results: ExerciseResult[]) =>
    request<{ graded: number; missing: number; progress: Progress }>("/api/session/results", json({ results })),
  progress: () => request<Progress>("/api/progress"),
  setSettings: (s: { daily_goal?: number; timezone?: string; streak_reminder_hour?: number }) =>
    request<Progress>("/api/settings", { ...json(s), method: "PUT" }),
  grade: (card: Card, grade: number) => request(`/api/reviews/${card.kind}/${card.id}`, json({ grade })),
  importText: (text: string) =>
    request<ImportResult>("/api/import/text", {
      method: "POST",
      headers: { "content-type": "text/plain" },
      body: text,
    }),
  pushPublicKey: () => request<{ public_key: string }>("/api/push/public-key"),
  pushSubscribe: (sub: PushSubscriptionJSON, timezone: string, reminderHour: number) =>
    request<void>("/api/push/subscribe", json({ ...sub, timezone, reminder_hour: reminderHour })),
  pushUnsubscribe: (endpoint: string) => request<void>("/api/push/unsubscribe", json({ endpoint })),
  words: () => request<Word[]>("/api/words?limit=1000"),
  starWord: (id: number, starred: boolean) => request<void>(`/api/words/${id}/star`, { ...json({ starred }), method: "PUT" }),
};
