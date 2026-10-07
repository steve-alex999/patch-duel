import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  Code2,
  Database,
  FileLock2,
  History as HistoryIcon,
  Info,
  LockKeyhole,
  Play,
  RotateCcw,
  ShieldCheck,
  Terminal,
  UserRound,
  X,
  XCircle,
} from "lucide-react";
const CodeEditor = lazy(() => import("./CodeEditor"));
import { api, ApiError } from "./api";
import type {
  Challenge,
  Evaluation,
  Health,
  History,
  Round,
  Submission,
} from "./types";
import s from "./App.module.css";

const finished = (r: Round) =>
  ["completed", "unrated", "evaluation_error"].includes(r.state);
const outcome = (r: { state: string; winner: string | null }) =>
  r.state === "unrated"
    ? "Unrated — opponent unavailable"
    : r.state === "evaluation_error"
      ? "Evaluation unavailable"
      : r.winner === "draw"
        ? "A well-patched draw."
        : r.winner === "human"
          ? "You won the duel."
          : r.winner === "opponent"
            ? "The opponent takes this one."
            : "No winning patch";
const time = (value: number) =>
  `${Math.floor(value / 60)}:${String(Math.max(0, value % 60)).padStart(2, "0")}`;
const icons = { login: Database, files: FileLock2, notes: LockKeyhole };

function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: React.ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={s.modal}
      onCancel={close}
      aria-labelledby="dialog-title"
    >
      <div className={s.modalHead}>
        <h2 id="dialog-title">{title}</h2>
        <button
          className={s.iconButton}
          aria-label="Close dialog"
          onClick={close}
        >
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export default function App() {
  const [path, setPath] = useState(location.pathname);
  const [cards, setCards] = useState<Challenge[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [mode, setMode] = useState("practice");
  const [error, setError] = useState("");
  const [starting, setStarting] = useState("");
  const [rules, setRules] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [round, setRound] = useState<Round | null>(null);
  const [brief, setBrief] = useState<Challenge | null>(null);
  const [source, setSource] = useState("");
  const [saveStatus, setSaveStatus] = useState("saved");
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [page, setPage] = useState(1);
  const [clock, setClock] = useState(Date.now() / 1000);
  const [offset, setOffset] = useState(0);
  const [locking, setLocking] = useState(false);
  const [conflict, setConflict] = useState(false);
  const sourceRef = useRef("");
  const savedRef = useRef("");
  const revision = useRef(0);
  const roundRef = useRef<Round | null>(null);
  const saveQueue = useRef<Promise<void>>(Promise.resolve());
  const pendingCreate = useRef<{
    challenge: string;
    mode: string;
    key: string;
  } | null>(null);
  const finalizeKey = useRef(crypto.randomUUID());
  const navigate = useCallback((next: string) => {
    window.history.pushState({}, "", next);
    setPath(next);
    setError("");
    setRound(null);
    roundRef.current = null;
    setBrief(null);
    setEvaluation(null);
  }, []);
  useEffect(() => {
    const listener = () => {
      setPath(location.pathname);
      setRound(null);
      setError("");
    };
    window.addEventListener("popstate", listener);
    return () => window.removeEventListener("popstate", listener);
  }, []);
  useEffect(() => {
    let stopped = false;
    api<Challenge[]>("/challenges")
      .then((v) => {
        if (!stopped) setCards(v);
      })
      .catch((e) => {
        if (!stopped) setError(e.message);
      });
    const check = () =>
      api<Health>("/health")
        .then((v) => {
          if (!stopped) {
            setHealth(v);
          }
        })
        .catch(() => {
          if (!stopped) setHealth(null);
        });
    void check();
    const interval = setInterval(check, 5000);
    return () => {
      stopped = true;
      clearInterval(interval);
    };
  }, []);
  useEffect(() => {
    const interval = setInterval(() => setClock(Date.now() / 1000), 500);
    return () => clearInterval(interval);
  }, []);
  const roundId = path.match(/^\/round\/([a-f0-9]+)$/)?.[1];
  useEffect(() => {
    if (!roundId) return;
    let stopped = false;
    setSaveStatus("saved");
    setConflict(false);
    setLocking(false);
    finalizeKey.current = crypto.randomUUID();
    const apply = (value: Round) => {
      setRound(value);
      roundRef.current = value;
      setOffset(value.server_time - Date.now() / 1000);
    };
    const first = async () => {
      try {
        const value = await api<Round>(`/rounds/${roundId}`);
        const challenge = value.brief;
        if (stopped) return;
        apply(value);
        setBrief(challenge);
        setSource(value.draft);
        sourceRef.current = value.draft;
        savedRef.current = value.draft;
        revision.current = value.revision;
      } catch (e) {
        if (!stopped) setError((e as Error).message);
      }
    };
    void first();
    const poll = setInterval(async () => {
      try {
        const value = await api<Round>(`/rounds/${roundId}`);
        if (!stopped) {
          apply(value);
          if (value.human_locked) {
            setSource(value.draft);
            sourceRef.current = value.draft;
          }
        }
      } catch (e) {
        if (!stopped)
          setError(
            "Connection interrupted. Your last saved draft is retained. " +
              (e as Error).message,
          );
      }
    }, 1000);
    return () => {
      stopped = true;
      clearInterval(poll);
    };
  }, [roundId]);
  useEffect(() => {
    if (path !== "/history") return;
    let stopped = false;
    setHistory(null);
    api<History>(`/history?page=${page}`)
      .then((v) => {
        if (!stopped) setHistory(v);
      })
      .catch((e) => {
        if (!stopped) setError(e.message);
      });
    return () => {
      stopped = true;
    };
  }, [path, page]);
  const save = useCallback(() => {
    saveQueue.current = saveQueue.current.then(async () => {
      const r = roundRef.current;
      if (!r || r.human_locked || sourceRef.current === savedRef.current)
        return;
      const value = sourceRef.current;
      setSaveStatus("saving");
      try {
        const response = await api<Round>(`/rounds/${r.id}/draft`, "PATCH", {
          source: value,
          revision: revision.current,
        });
        if (roundRef.current?.id !== r.id) return;
        revision.current = response.revision;
        savedRef.current = value;
        if (sourceRef.current === value) setSaveStatus("saved");
      } catch (e) {
        if (roundRef.current?.id === r.id) {
          setSaveStatus("error");
          setConflict(e instanceof ApiError && e.status === 409);
          setError((e as Error).message);
        }
      }
    });
    return saveQueue.current;
  }, []);
  useEffect(() => {
    if (!round || round.human_locked || conflict || source === savedRef.current)
      return;
    setSaveStatus("saving");
    const timer = setTimeout(() => void save(), 650);
    return () => clearTimeout(timer);
  }, [source, round?.human_locked, conflict, save]);
  const publicId = round?.public_evaluation;
  useEffect(() => {
    if (!publicId) return;
    let stopped = false;
    const poll = async () => {
      try {
        const value = await api<Evaluation>(`/evaluations/${publicId}`);
        if (!stopped) setEvaluation(value);
      } catch (e) {
        if (!stopped) setError((e as Error).message);
      }
    };
    void poll();
    const interval = setInterval(poll, 900);
    return () => {
      stopped = true;
      clearInterval(interval);
    };
  }, [publicId]);
  async function start(challenge: string, selectedMode = mode) {
    setError("");
    setStarting(challenge);
    if (
      !pendingCreate.current ||
      pendingCreate.current.challenge !== challenge ||
      pendingCreate.current.mode !== selectedMode
    )
      pendingCreate.current = {
        challenge,
        mode: selectedMode,
        key: crypto.randomUUID(),
      };
    try {
      const value = await api<Round>("/rounds", "POST", {
        challenge,
        mode: selectedMode,
        idempotency_key: pendingCreate.current.key,
      });
      pendingCreate.current = null;
      navigate("/round/" + value.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStarting("");
    }
  }
  async function publicRun() {
    if (!round) return;
    setError("");
    try {
      const value = await api<{ id: string }>(
        `/rounds/${round.id}/public-tests`,
        "POST",
        { source: sourceRef.current },
      );
      setEvaluation({
        id: value.id,
        status: "pending",
        result: null,
        error: null,
      });
      setRound((r) => (r ? { ...r, public_evaluation: value.id } : r));
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function lock() {
    if (!round) return;
    setConfirm(false);
    setLocking(true);
    setError("");
    await saveQueue.current;
    try {
      const value = await api<Round>(`/rounds/${round.id}/finalize`, "POST", {
        source: sourceRef.current,
        revision: revision.current,
        idempotency_key: finalizeKey.current,
      });
      setRound(value);
      roundRef.current = value;
    } catch (e) {
      setError((e as Error).message);
      setLocking(false);
    }
  }
  const ready = Boolean(
    health?.worker.ready &&
      health?.docker.ready &&
      (mode === "practice" || health?.opponent.ready),
  );
  const seconds = round
    ? Math.max(0, Math.ceil(round.deadline - clock - offset))
    : 300;
  const active = round && !round.human_locked && seconds > 0 && !locking;
  const busy = evaluation && ["pending", "running"].includes(evaluation.status);
  const title =
    cards.find((c) => c.id === round?.challenge)?.title || brief?.title;
  return (
    <div className={s.app}>
      <header className={s.header}>
        <div className={s.headerInner}>
          <a
            className={s.brand}
            href="/"
            onClick={(e) => {
              e.preventDefault();
              navigate("/");
            }}
          >
            <span className={s.logo}>
              <Code2 size={23} />
            </span>
            patch<span className={s.brandAccent}>duel</span>
            <span className={s.localTag}>LOCAL LAB</span>
          </a>
          <nav aria-label="Main navigation">
            <a
              className={path === "/" ? s.navActive : ""}
              href="/"
              onClick={(e) => {
                e.preventDefault();
                navigate("/");
              }}
            >
              Play
            </a>
            <a
              className={path === "/history" ? s.navActive : ""}
              href="/history"
              onClick={(e) => {
                e.preventDefault();
                navigate("/history");
              }}
            >
              <HistoryIcon size={15} />
              History
            </a>
            <button onClick={() => setRules(true)}>
              <Info size={15} />
              Rules
            </button>
          </nav>
          <div className={s.localStatus}>
            <span className={health?.api.ready ? s.greenDot : s.redDot} />
            {health ? "Local connection" : "API disconnected"}
          </div>
        </div>
      </header>
      <main className={roundId ? s.wideMain : s.main}>
        {error && (
          <div role="alert" className={s.error}>
            <XCircle size={18} />
            <span>{error}</span>
            <button aria-label="Dismiss error" onClick={() => setError("")}>
              <X size={16} />
            </button>
          </div>
        )}
        {path === "/" && (
          <>
            <section className={s.hero}>
              <div className={s.eyebrow}>
                <span className={s.amberDot} /> A SMALL GAME WITH REAL BUGS
              </div>
              <h1>
                A bug. Two patches.
                <br />
                <span>One working app.</span>
              </h1>
              <p>
                You and an opponent fix the same vulnerable Python function.
                <br className={s.desktopBreak} /> Block the attacks. Keep the
                good stuff working.
              </p>
              <div className={s.heroMeta}>
                <span>
                  <Clock3 size={16} />5 minute rounds
                </span>
                <span>
                  <ShieldCheck size={16} />
                  20 hidden checks
                </span>
                <span>
                  <Code2 size={16} />
                  Python · standard library
                </span>
              </div>
              <div className={s.heroStamp}>
                <span className={s.stampBraces}>{"{ }"}</span>
                <span>
                  PATCH IT.
                  <br />
                  PROVE IT.
                </span>
                <small>
                  NO PERFECT SCORE
                  <br />
                  WITHOUT A WORKING APP.
                </small>
              </div>
            </section>
            <section className={s.opponentPicker} aria-label="Choose opponent">
              <div>
                <h2>Your opponent</h2>
                <p>Same challenge. Independent patches.</p>
              </div>
              <div className={s.modeButtons}>
                <button
                  aria-pressed={mode === "practice"}
                  className={mode === "practice" ? s.modeSelected : ""}
                  onClick={() => setMode("practice")}
                >
                  <Terminal size={18} />
                  <span>
                    Practice opponent<small>Scripted · no live model</small>
                  </span>
                  {mode === "practice" && <Check size={16} />}
                </button>
                <button
                  aria-pressed={mode === "live"}
                  className={mode === "live" ? s.modeSelected : ""}
                  onClick={() => setMode("live")}
                >
                  <Bot size={18} />
                  <span>
                    Live AI
                    <small>{health?.model || "Local Ollama model"}</small>
                  </span>
                  {mode === "live" && <Check size={16} />}
                </button>
              </div>
            </section>
            <div className={s.readiness} aria-live="polite">
              <span
                className={
                  health?.worker.ready && health?.docker.ready ? s.pass : s.fail
                }
              >
                {health?.docker.ready && health.worker.ready ? (
                  <CheckCircle2 size={15} />
                ) : (
                  <XCircle size={15} />
                )}
                Evaluator{" "}
                {health?.docker.ready && health.worker.ready
                  ? "ready"
                  : "unavailable"}
              </span>
              <span
                className={
                  mode === "practice" || health?.opponent.ready
                    ? s.pass
                    : s.fail
                }
              >
                {mode === "practice" || health?.opponent.ready ? (
                  <CheckCircle2 size={15} />
                ) : (
                  <XCircle size={15} />
                )}
                Opponent{" "}
                {mode === "practice" || health?.opponent.ready
                  ? "ready"
                  : "unavailable"}
              </span>
              <span className={s.readinessDetail}>
                {mode === "practice"
                  ? "Scripted opponent — no live model"
                  : health?.opponent.detail}
              </span>
            </div>
            {!health?.docker.ready && (
              <div className={s.notice}>
                Both modes require Docker isolation. Run <code>make setup</code>
                , then <code>make dev</code>.{" "}
                {health?.docker.detail || "Waiting for API and worker."}
              </div>
            )}
            <div className={s.sectionHeading}>
              <h2>Choose your challenge</h2>
              <span>01 — 03 / THE FIRST SET</span>
            </div>
            <div className={s.challengeGrid}>
              {cards.map((c, i) => {
                const Icon = icons[c.id as keyof typeof icons];
                return (
                  <article className={s.challengeCard} key={c.id}>
                    <div className={s.cardTop}>
                      <span className={s.challengeIcon}>
                        <Icon size={23} />
                      </span>
                      <span className={s.cardNumber}>0{i + 1}</span>
                    </div>
                    <div className={s.cardTags}>
                      <span>{c.topic}</span>
                      <small>{c.difficulty}</small>
                    </div>
                    <h3>{c.title}</h3>
                    <p>
                      {c.id === "login"
                        ? "A login query trusts its input a little too much. Close the door on an authentication bypass."
                        : c.id === "files"
                          ? "A document reader wanders outside its folder. Put the boundary back where it belongs."
                          : "A private note is only an ID away. Make sure its owner is the one reading it."}
                    </p>
                    <div className={s.preserve}>
                      <ShieldCheck size={15} />
                      <span>{c.preserve}</span>
                    </div>
                    <button
                      className={s.cardStart}
                      disabled={!ready || Boolean(starting)}
                      onClick={() => void start(c.id)}
                    >
                      {starting === c.id
                        ? "Starting round…"
                        : "Start challenge"}
                      <ArrowRight size={18} />
                    </button>
                  </article>
                );
              })}
            </div>
            {!cards.length && (
              <p className={s.loading}>Loading challenge catalogue…</p>
            )}
            <section className={s.howItWorks}>
              <div>
                <span className={s.eyebrow}>THE RULE OF THE DUEL</span>
                <h2>A fix has to do both.</h2>
                <p>
                  A patch wins only when it passes all security and
                  functionality checks. Timing and code size are just for
                  comparison.
                </p>
                <button className={s.textButton} onClick={() => setRules(true)}>
                  Read the round rules
                  <ArrowRight size={16} />
                </button>
              </div>
              <div className={s.weights}>
                <div>
                  <ShieldCheck size={20} />
                  <strong>
                    60<span>pts</span>
                  </strong>
                  <span>
                    Block the attacks<small>12 security cases</small>
                  </span>
                </div>
                <div>
                  <CheckCircle2 size={20} />
                  <strong>
                    40<span>pts</span>
                  </strong>
                  <span>
                    Keep it working<small>8 functional cases</small>
                  </span>
                </div>
              </div>
            </section>
          </>
        )}
        {path === "/history" && (
          <>
            <div className={s.pageHeading}>
              <div className={s.eyebrow}>YOUR LOCAL RECORD</div>
              <h1>Every patch tells a story.</h1>
              <p>
                Finished rounds stay here, with their original code and results.
              </p>
            </div>
            {!history ? (
              <p className={s.loading}>Loading history…</p>
            ) : history.items.length === 0 ? (
              <div className={s.empty}>
                <HistoryIcon size={32} />
                <h2>Your first duel is still ahead.</h2>
                <p>Finish a round to see its patch, score, and lessons here.</p>
                <button className={s.primary} onClick={() => navigate("/")}>
                  Choose a challenge
                  <ArrowRight size={16} />
                </button>
              </div>
            ) : (
              <>
                <div className={s.historyList}>
                  {history.items.map((item) => (
                    <a
                      key={item.id}
                      href={"/round/" + item.id}
                      className={s.historyRow}
                      onClick={(e) => {
                        e.preventDefault();
                        navigate("/round/" + item.id);
                      }}
                    >
                      <div>
                        <small>
                          {new Date(item.created * 1000).toLocaleString()}
                        </small>
                        <h3>
                          {cards.find((c) => c.id === item.challenge)?.title ||
                            item.challenge}
                        </h3>
                        <p>{item.opponent_label}</p>
                      </div>
                      <div className={s.historyOutcome}>
                        {outcome(item)}
                        <small>
                          You {item.human_score ?? "—"}/100 · Opponent{" "}
                          {item.opponent_score ?? "—"}/100
                        </small>
                      </div>
                      <ChevronRight size={20} />
                    </a>
                  ))}
                </div>
                <div className={s.pagination}>
                  <button
                    className={s.secondary}
                    disabled={page === 1}
                    onClick={() => setPage(page - 1)}
                  >
                    Previous
                  </button>
                  <span>
                    Page {page} · {history.total} rounds
                  </span>
                  <button
                    className={s.secondary}
                    disabled={page * 20 >= history.total}
                    onClick={() => setPage(page + 1)}
                  >
                    Next
                  </button>
                </div>
              </>
            )}
          </>
        )}
        {roundId && (!round || !brief) && !error && (
          <p className={s.loading}>Restoring your round…</p>
        )}
        {round && brief && !finished(round) && (
          <>
            <div className={s.roundHeading}>
              <div>
                <button className={s.textButton} onClick={() => navigate("/")}>
                  <ArrowLeft size={15} />
                  Challenges
                </button>
                <h1>
                  {title}
                  <span className={s.version}>v{round.version}</span>
                </h1>
                <p>{round.opponent_label}</p>
              </div>
              <div className={s.roundTimer}>
                <Clock3 size={18} />
                <strong>{time(seconds)}</strong>
                <span>{round.human_locked ? "PATCH LOCKED" : "REMAINING"}</span>
              </div>
            </div>
            <div className={s.duelStatus}>
              <div>
                <UserRound size={17} />
                <strong>You</strong>
                <span>
                  {round.human_locked
                    ? "Final patch frozen"
                    : "Editing your patch"}
                </span>
              </div>
              <span className={s.vs}>VS</span>
              <div className={s.opponentStatus}>
                <Bot size={17} />
                <strong>
                  {round.mode === "practice"
                    ? "Scripted opponent"
                    : round.model}
                </strong>
                <span>
                  {round.opponent_status === "patch_ready"
                    ? "✓ Patch ready · hidden until reveal"
                    : round.opponent_status === "error"
                      ? "× Opponent unavailable"
                      : round.mode === "practice"
                        ? "Preparing scripted patch…"
                        : "Thinking… one generation attempt"}
                </span>
              </div>
            </div>
            {round.human_locked && (
              <div className={s.notice} role="status">
                <LockKeyhole size={16} />
                {round.opponent_status === "thinking"
                  ? "Your patch is locked. The opponent keeps its original deadline. Results appear when both sides finish."
                  : "Your patch is locked. The trusted evaluator is checking both submissions."}
              </div>
            )}
            <div className={s.workspace}>
              <aside className={s.brief}>
                <details open>
                  <summary>
                    <Info size={16} />
                    Mission brief
                  </summary>
                  <div className={s.briefContent}>
                    <span className={s.topicTag}>{brief.topic}</span>
                    <p>{brief.preserve}</p>
                    <pre>{brief.contract}</pre>
                  </div>
                </details>
                <details>
                  <summary>
                    <Terminal size={16} />6 public examples
                  </summary>
                  <div className={s.briefContent}>
                    {brief.public?.cases.map((c, i) => (
                      <div className={s.publicCase} key={i}>
                        <small>{c.category}</small>
                        <strong>{c.name}</strong>
                        <pre>
                          {JSON.stringify(
                            { input: c.args, expected: c.expected },
                            null,
                            2,
                          )}
                        </pre>
                      </div>
                    ))}
                  </div>
                </details>
                <details>
                  <summary>
                    <Database size={16} />
                    Synthetic fixture
                  </summary>
                  <div className={s.briefContent}>
                    <p>
                      $db → /job/fixtures.db
                      <br />
                      $base → /job/docs
                      <br />
                      $outside → /job/canary.txt
                    </p>
                    <pre>{JSON.stringify(brief.public?.fixture, null, 2)}</pre>
                  </div>
                </details>
                <div className={s.deadlineNote}>
                  <Clock3 size={17} />
                  <p>
                    At 0:00, the server locks your last successfully saved
                    draft—even if this page is closed.
                  </p>
                </div>
              </aside>
              <section className={s.editorPanel} aria-label="Patch workspace">
                <div className={s.editorBar}>
                  <span>
                    <Code2 size={15} />
                    submission.py
                  </span>
                  <div
                    aria-live="polite"
                    className={saveStatus === "error" ? s.fail : s.muted}
                  >
                    {round.human_locked
                      ? "Read only"
                      : saveStatus === "saved"
                        ? "✓ Draft saved"
                        : saveStatus === "saving"
                          ? "Saving…"
                          : "× Save failed"}
                  </div>
                  {saveStatus === "error" &&
                    !conflict &&
                    !round.human_locked && (
                      <button
                        className={s.textButton}
                        onClick={() => void save()}
                      >
                        Retry save
                      </button>
                    )}
                  <small>PYTHON 3.12</small>
                </div>
                <div className={s.editor}>
                  <Suspense
                    fallback={
                      <p className={s.loading}>Loading local Python editor…</p>
                    }
                  >
                    <CodeEditor
                      key={round.id}
                      source={source}
                      readOnly={!active || conflict}
                      onChange={(value) => {
                        sourceRef.current = value;
                        setSource(value);
                      }}
                    />
                  </Suspense>
                </div>
                <div className={s.editorActions}>
                  <span>
                    <ShieldCheck size={14} />
                    Standard library only · 32 KiB max
                  </span>
                  <div>
                    <button
                      className={s.secondary}
                      onClick={() => void publicRun()}
                      disabled={!active || Boolean(busy)}
                    >
                      <Play size={15} />
                      {busy ? "Running…" : "Run public tests"}
                    </button>
                    <button
                      className={s.primary}
                      disabled={!active || conflict}
                      onClick={() => setConfirm(true)}
                    >
                      <LockKeyhole size={15} />
                      Lock my patch
                    </button>
                  </div>
                </div>
                <div className={s.testPanel}>
                  <div className={s.testHeading}>
                    <Terminal size={15} />
                    <h2>Public test results</h2>
                    <span>NOT SCORED</span>
                  </div>
                  {!evaluation ? (
                    <p className={s.testEmpty}>
                      Try a patch, then run the six public checks. Your opponent
                      sees none of your code or feedback.
                    </p>
                  ) : !evaluation.result ? (
                    <p
                      role="status"
                      className={evaluation.error ? s.fail : s.testEmpty}
                    >
                      {evaluation.error || "Queued for the isolated evaluator…"}
                    </p>
                  ) : (
                    <>
                      <div className={s.testSummary}>
                        <strong>
                          {
                            evaluation.result.cases.filter((c) => c.passed)
                              .length
                          }
                          /6 passed
                        </strong>
                        <span>
                          Security {evaluation.result.security_passed}/3 ·
                          Functionality {evaluation.result.functional_passed}/3
                        </span>
                      </div>
                      <div className={s.testCases}>
                        {evaluation.result.cases.map((c, i) => (
                          <details key={i} className={s.testCase}>
                            <summary>
                              <span className={c.passed ? s.pass : s.fail}>
                                {c.passed ? (
                                  <CheckCircle2 size={15} />
                                ) : (
                                  <XCircle size={15} />
                                )}
                              </span>
                              <span>{c.name}</span>
                              <small>{c.category}</small>
                            </summary>
                            <pre>
                              {JSON.stringify(
                                {
                                  input: c.input,
                                  expected: c.expected,
                                  observed: c.actual,
                                  reason: c.reason,
                                },
                                null,
                                2,
                              )}
                            </pre>
                          </details>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              </section>
            </div>
          </>
        )}
        {round && brief && finished(round) && (
          <>
            <div className={s.resultHeading}>
              <span className={s.eyebrow}>
                ROUND COMPLETE · {title?.toUpperCase()}
              </span>
              <h1>{outcome(round)}</h1>
              <p>
                {round.state === "completed"
                  ? "A winning patch passes every check. Here’s how both attempts held up."
                  : round.state === "unrated"
                    ? `Opponent status: ${round.opponent_error}. Your personal evaluation is shown when available.`
                    : "An infrastructure failure interrupted grading. This is not a contestant loss."}
              </p>
              <div className={s.resultActions}>
                <button
                  className={s.primary}
                  disabled={Boolean(starting) || !health?.docker.ready}
                  onClick={() => void start(round.challenge, round.mode)}
                >
                  <RotateCcw size={16} />
                  Replay challenge
                </button>
                <button
                  className={s.secondary}
                  onClick={() => navigate("/history")}
                >
                  <HistoryIcon size={16} />
                  View history
                </button>
              </div>
            </div>
            <div className={s.resultGrid}>
              <PatchResult name="Your patch" submission={round.human} human />
              <PatchResult
                name={round.opponent_label}
                submission={round.opponent}
              />
            </div>
            <div className={s.scoringNote}>
              <ShieldCheck size={17} />
              <p>
                Each graded case is worth 5 points. All 20 must pass to qualify.
                Submission time and changed lines do not break ties. These
                results apply to this challenge’s checks.
              </p>
            </div>
          </>
        )}
      </main>
      <footer className={s.footer}>
        <span>
          <Code2 size={16} />
          patchduel
        </span>
        <span>A local lab. Synthetic data. Real feedback.</span>
        <small>FIX THE BUG. KEEP THE APP WORKING.</small>
      </footer>
      {rules && (
        <Modal title="The round rules" close={() => setRules(false)}>
          <div className={s.rules}>
            <p>
              You and the opponent receive the same starter, contract, and
              public tests. Patches stay independent until reveal.
            </p>
            <ol>
              <li>
                <strong>Five minutes, one final patch.</strong> You can edit and
                rerun public tests. The opponent gets one generation attempt.
              </li>
              <li>
                <strong>Autosave is your safety net.</strong> Refresh restores
                your draft and original deadline. At expiry the server freezes
                the last successfully saved draft.
              </li>
              <li>
                <strong>Lock means final.</strong> Locking saves the editor’s
                current contents and ends editing. An early lock keeps the
                opponent’s original deadline.
              </li>
              <li>
                <strong>A win requires 20/20.</strong> Twelve security cases
                earn 60 points; eight functional cases earn 40. Both qualify:
                draw. Neither qualifies: no winning patch.
              </li>
            </ol>
            <p>
              Practice uses fixed source files with a 0.8-second display delay:{" "}
              <strong>Scripted opponent — no live model.</strong> Live mode uses
              your selected local Ollama model. This attempt policy is a game,
              not a controlled intelligence comparison.
            </p>
            <p>
              Docker is required for both modes. All records and files are
              invented. No public hosting or real targets.
            </p>
          </div>
          <button className={s.primary} onClick={() => setRules(false)}>
            Got it
            <Check size={16} />
          </button>
        </Modal>
      )}
      {confirm && (
        <Modal title="Lock your final patch?" close={() => setConfirm(false)}>
          <p className={s.confirmText}>
            This saves the current editor contents and ends editing for this
            round. Your opponent keeps its original deadline. The server will
            grade both frozen patches against the same 20 private cases.
          </p>
          <div className={s.modalActions}>
            <button className={s.secondary} onClick={() => setConfirm(false)}>
              Keep editing
            </button>
            <button className={s.primary} onClick={() => void lock()}>
              <LockKeyhole size={16} />
              Confirm lock
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function PatchResult({
  name,
  submission,
  human = false,
}: {
  name: string;
  submission: Submission | null;
  human?: boolean;
}) {
  const [tab, setTab] = useState("diff");
  const grade = submission?.evaluation?.result;
  return (
    <section
      className={`${s.patchResult} ${human ? s.humanResult : s.opponentResult}`}
    >
      <div className={s.patchName}>
        {human ? <UserRound size={20} /> : <Bot size={20} />}
        <h2>{name}</h2>
      </div>
      {!submission ? (
        <div className={s.resultUnavailable}>
          <XCircle size={24} />
          <p>No valid opponent patch received.</p>
        </div>
      ) : (
        <>
          <div className={s.scoreLine}>
            <strong>
              {grade?.total ?? "—"}
              <small>/100</small>
            </strong>
            <span className={grade?.qualifies ? s.pass : s.muted}>
              {grade?.qualifies ? (
                <>
                  <CheckCircle2 size={16} />
                  Passed this challenge's checks
                </>
              ) : (
                submission.evaluation?.error ||
                (grade ? "Did not pass every check" : "Evaluation pending")
              )}
            </span>
          </div>
          {grade && (
            <div className={s.gradeBars}>
              <div>
                <label>
                  Security{" "}
                  <span>
                    {grade.security_passed}/12 · {grade.security_points}/60 pts
                  </span>
                </label>
                <div>
                  <i
                    style={{ width: `${(grade.security_passed / 12) * 100}%` }}
                  />
                </div>
              </div>
              <div>
                <label>
                  Functionality{" "}
                  <span>
                    {grade.functional_passed}/8 · {grade.functionality_points}
                    /40 pts
                  </span>
                </label>
                <div>
                  <i
                    style={{ width: `${(grade.functional_passed / 8) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          )}
          <div className={s.patchMeta}>
            <span>
              <Clock3 size={14} />
              {submission.elapsed.toFixed(1)}s to submit
            </span>
            <span>
              <Code2 size={14} />
              {submission.changed_lines} changed lines
            </span>
          </div>
          <div className={s.diffTabs}>
            <button
              className={tab === "diff" ? s.tabActive : ""}
              onClick={() => setTab("diff")}
            >
              Patch diff
            </button>
            <button
              className={tab === "source" ? s.tabActive : ""}
              onClick={() => setTab("source")}
            >
              Final source
            </button>
          </div>
          <pre className={s.diff}>
            {tab === "source"
              ? submission.source
              : submission.diff
                ? submission.diff.split("\n").map((line, i) => (
                    <span
                      key={i}
                      className={
                        line.startsWith("+")
                          ? s.added
                          : line.startsWith("-")
                            ? s.removed
                            : line.startsWith("@@")
                              ? s.hunk
                              : ""
                      }
                    >
                      {line}
                      {"\n"}
                    </span>
                  ))
                : "No changes from the starter."}
          </pre>
          {submission.explanation && (
            <div className={s.explanation}>
              <h3>AI explanation</h3>
              <p>{submission.explanation}</p>
            </div>
          )}
          {grade && (
            <details className={s.privateResults} open={!grade.qualifies}>
              <summary>
                {grade.cases.filter((c) => c.passed).length}/20 checks passed ·{" "}
                {grade.cases.filter((c) => !c.passed).length} failed
              </summary>
              <div>
                {grade.cases.map((c, i) => (
                  <details className={s.testCase} key={i}>
                    <summary>
                      <span className={c.passed ? s.pass : s.fail}>
                        {c.passed ? (
                          <CheckCircle2 size={15} />
                        ) : (
                          <XCircle size={15} />
                        )}
                      </span>
                      <span>{c.name}</span>
                      <small>{c.category}</small>
                    </summary>
                    <pre>
                      {JSON.stringify(
                        {
                          input: c.input,
                          expected: c.expected,
                          observed: c.actual,
                          reason: c.reason,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </details>
                ))}
              </div>
            </details>
          )}
        </>
      )}
    </section>
  );
}
