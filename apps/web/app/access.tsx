import { Eye, EyeOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { editDraft, screen, supportsZone } from "./owner.mjs";

export type Profile = {
  username: string;
  display_name: string;
  theme: "dark" | "light";
  locale: "en-GB" | "en-US";
  timezone: string;
};
type State = { setup: boolean; profile: Profile | null };
type Action = "state" | "activity" | "setup" | "login" | "logout" | "profile";
export function useOwner() {
  const [state, setState] = useState<State | null | "offline">(null);
  const [light, setLight] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const generation = useRef(0),
    saving = useRef(false),
    checking = useRef(false);
  const view = screen(state);
  const request = useCallback(async (action: Action, data: object = {}) => {
    const background = action === "state" || action === "activity";
    if (saving.current) return;
    if (background && checking.current) return;
    if (background) checking.current = true;
    else {
      saving.current = true;
      setBusy(true);
      setError("");
      setNotice("");
    }
    const id = ++generation.current;
    try {
      const response = await fetch(`/api/auth/${action}`, {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
        ...(action === "state"
          ? {}
          : {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "X-HQ-Request": "1",
              },
              body: JSON.stringify(data),
            }),
      });
      const result = await response.json();
      if (id !== generation.current) return;
      if (response.status >= 500) throw new Error();
      if (!response.ok) {
        // A background activity ping must never end the session on its own.
        // The state check is authoritative and runs on focus and on the timer.
        if (background && response.status === 401) return;
        if (
          response.status === 409 ||
          (response.status === 401 && action !== "login" && action !== "setup")
        ) {
          setState({ setup: false, profile: null });
          setError(
            response.status === 409
              ? "Setup is complete. Please sign in."
              : "Your session ended. Please sign in again.",
          );
        } else if (background) throw new Error();
        else
          setError(
            response.status === 429
              ? "Too many attempts. Wait a minute and try again."
              : action === "login"
                ? "Incorrect username or password."
                : typeof result.detail === "string"
                  ? result.detail
                  : "Check the fields and try again.",
          );
        return;
      }
      if (typeof result.setup !== "boolean" || result.profile === undefined)
        throw new Error();
      setState(result);
      if (!background) setError("");
      if (action === "profile") setNotice("Changes saved.");
      if (result.profile) {
        setLight(result.profile.theme === "light");
        try {
          localStorage.setItem("theme", result.profile.theme);
        } catch {}
      }
      return true;
    } catch {
      if (id === generation.current) {
        setState("offline");
        setError("");
      }
    } finally {
      if (background) {
        checking.current = false;
      } else {
        saving.current = false;
        setBusy(false);
      }
    }
  }, []);
  useEffect(() => {
    try {
      setLight(localStorage.getItem("theme") === "light");
    } catch {}
    const check = () => void request("state");
    check();
    const timer = setInterval(check, 30000);
    window.addEventListener("pageshow", check);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(timer);
      window.removeEventListener("pageshow", check);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [request]);
  useEffect(() => {
    if (view !== "loading")
      document.querySelector<HTMLElement>("main")?.focus();
  }, [view]);
  return {
    view,
    profile: state && state !== "offline" ? state.profile : null,
    light,
    busy,
    error,
    setError,
    notice,
    request,
  };
}
export type Owner = ReturnType<typeof useOwner>;
export function Access({ owner }: { owner: Owner }) {
  const { view, light, busy, error, setError, request } = owner;
  const [showPassword, setShowPassword] = useState(false);
  const setup = view === "setup";
  const title = setup ? "Set up Personal HQ" : "Sign in";
  return (
    <div className={light ? "shell access light" : "shell access"}>
      <main tabIndex={-1}>
        <div className="brand">
          <span className="mark" aria-hidden="true">
            <span className="eq">
              <i />
              <i />
              <i />
            </span>
          </span>
          Personal HQ
        </div>
        {view === "loading" ? (
          <p role="status">Checking access…</p>
        ) : view === "offline" ? (
          <>
            <h1>Can’t reach Personal HQ</h1>
            <p>Check that the local services are running and try again.</p>
            <button
              className="primary"
              type="button"
              onClick={() => request("state")}
            >
              Try again
            </button>
          </>
        ) : (
          <>
            <div className="eyebrow">Private workspace</div>
            <h1>{title}</h1>
            {setup && (
              <p className="lede">
                Run <code>make setup-code</code> in the project terminal. The
                code works once and expires after 15 minutes.
              </p>
            )}
            <form
              key={view}
              method="post"
              onSubmit={(e) => {
                e.preventDefault();
                const fields = new FormData(e.currentTarget);
                const username = fields.get("username"),
                  password = String(fields.get("password"));
                if (setup) {
                  if (password !== fields.get("confirmation")) {
                    setError("The passwords do not match.");
                    e.currentTarget
                      .querySelector<HTMLInputElement>('[name="confirmation"]')
                      ?.focus();
                    return;
                  }
                  request("setup", {
                    username,
                    password,
                    code: fields.get("code"),
                    theme: light ? "light" : "dark",
                  });
                } else request("login", { username, password });
              }}
            >
              {setup && (
                <label>
                  Setup code
                  <input
                    name="code"
                    type="password"
                    autoComplete="one-time-code"
                    required
                  />
                </label>
              )}
              <label>
                Username
                <input
                  name="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  autoComplete="username"
                  required
                />
              </label>
              <div className="field">
                <label htmlFor="password">Password</label>
                <div className="password-field">
                  <input
                    id="password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete={setup ? "new-password" : "current-password"}
                    aria-describedby={setup ? "length" : undefined}
                    required
                  />
                  <button
                    type="button"
                    className="password-toggle"
                    aria-label={
                      showPassword ? "Hide password" : "Show password"
                    }
                    aria-pressed={showPassword}
                    aria-controls="password"
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? (
                      <EyeOff aria-hidden="true" />
                    ) : (
                      <Eye aria-hidden="true" />
                    )}
                  </button>
                </div>
              </div>
              {setup && (
                <>
                  <p id="length">
                    Any non-empty password is accepted. Spaces are allowed; a
                    password manager is recommended.
                  </p>
                  <div className="field">
                    <label htmlFor="confirmation">Confirm password</label>
                    <div className="password-field">
                      <input
                        id="confirmation"
                        name="confirmation"
                        type={showPassword ? "text" : "password"}
                        autoComplete="new-password"
                        required
                      />
                      <button
                        type="button"
                        className="password-toggle"
                        aria-label={
                          showPassword ? "Hide password" : "Show password"
                        }
                        aria-pressed={showPassword}
                        aria-controls="confirmation"
                        onClick={() => setShowPassword(!showPassword)}
                      >
                        {showPassword ? (
                          <EyeOff aria-hidden="true" />
                        ) : (
                          <Eye aria-hidden="true" />
                        )}
                      </button>
                    </div>
                  </div>
                </>
              )}
              {error && <p role="alert">{error}</p>}
              <button className="primary" type="submit" disabled={busy}>
                {setup ? "Create account" : "Sign in"}
              </button>
            </form>
          </>
        )}
      </main>
    </div>
  );
}

export function Preferences({
  owner,
  profile,
}: {
  owner: Owner;
  profile: Profile;
}) {
  const { busy, request, notice } = owner;
  const zoneInput = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  function field(name: Exclude<keyof Profile, "username">) {
    return {
      name,
      value: draft[name] ?? profile[name],
      disabled: busy,
      onChange: (
        event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>,
      ) => {
        const value = event.currentTarget.value;
        setDraft((previous) => editDraft(previous, profile, name, value));
      },
    };
  }
  return (
    <>
      <h2>Profile</h2>
      <p>Signed in as {profile.username}</p>
      <form
        className="preferences"
        method="post"
        onSubmit={async (event) => {
          event.preventDefault();
          const zone = zoneInput.current;
          if (!zone) return;
          const timezone = zone.value.trim();
          if (!supportsZone(timezone)) {
            zone.setCustomValidity(
              "Choose a time zone this browser supports, such as Europe/London or UTC.",
            );
            zone.reportValidity();
            return;
          }
          const saved = await request("profile", {
            ...Object.fromEntries(new FormData(event.currentTarget)),
            timezone,
          });
          if (saved) setDraft({});
        }}
      >
        <label>
          Display name
          <input {...field("display_name")} required />
        </label>
        <label>
          Theme
          <select {...field("theme")}>
            <option value="dark">Dark</option>
            <option value="light">Light</option>
          </select>
        </label>
        <label>
          Locale
          <select {...field("locale")}>
            <option value="en-GB">English (United Kingdom)</option>
            <option value="en-US">English (United States)</option>
          </select>
        </label>
        <label>
          Time zone
          <input
            ref={zoneInput}
            onInput={(e) => e.currentTarget.setCustomValidity("")}
            {...field("timezone")}
            list="zones"
            required
            spellCheck={false}
            aria-describedby="zone-help"
          />
        </label>
        <datalist id="zones">
          <option value="UTC" />
          {(Intl.supportedValuesOf?.("timeZone") ?? []).map((zone) => (
            <option key={zone} value={zone} />
          ))}
        </datalist>
        <p id="zone-help">Use an IANA time zone such as Europe/London.</p>
        <div className="actions">
          <button className="primary" type="submit" disabled={busy}>
            Save changes
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => request("logout")}
          >
            Sign out
          </button>
        </div>
        <p role="status">{notice}</p>
      </form>
    </>
  );
}
