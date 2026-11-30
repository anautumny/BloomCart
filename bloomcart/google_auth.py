"""Small browser-only Firebase popup bridge; all authorization stays in Python."""
import os
import reflex as rx

from bloomcart import settings


class GoogleAuthButton(rx.Component):
    tag = "GoogleAuthButton"
    config: rx.Var[dict]
    label: rx.Var[str]
    disabled: rx.Var[bool]
    emulator: rx.Var[str]
    on_result: rx.EventHandler[lambda result: [result]]

    def add_imports(self):
        return {"react": ["useState", "useEffect"]}

    def add_custom_code(self):
        return [r'''
function GoogleAuthButton({config, label, disabled, emulator, onResult}) {
  const [client, setClient] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    let active = true;
    if (!config.apiKey || !config.projectId || config.apiKey === "your-web-api-key") {
      setMessage("Google sign-in is not configured yet.");
      return;
    }
    const base = "https://www.gstatic.com/firebasejs/12.19.0/";
    Promise.all([import(/* @vite-ignore */ (base + "firebase-app.js")),
                 import(/* @vite-ignore */ (base + "firebase-auth.js"))])
      .then(async ([apps, sdk]) => {
        const app = apps.getApps().find(a => a.name === "bloomcart-browser") ||
                    apps.initializeApp(config, "bloomcart-browser");
        const auth = sdk.getAuth(app);
        if (emulator && !auth.emulatorConfig) {
          sdk.connectAuthEmulator(auth, "http://" + emulator, {disableWarnings: true});
        }
        await sdk.setPersistence(auth, sdk.inMemoryPersistence);
        if (active) setClient({auth, sdk});
      }).catch(() => { if (active) setMessage("Couldn't load Google sign-in. Refresh to retry."); });
    return () => { active = false; };
  }, [config.apiKey, config.authDomain, config.projectId, emulator]);
  const signIn = async () => {
    if (!client || busy || disabled) return;
    setBusy(true); setMessage("");
    try {
      const provider = new client.sdk.GoogleAuthProvider();
      provider.setCustomParameters({prompt: "select_account"});
      // Called directly from the click, preserving popup user activation.
      const result = await client.sdk.signInWithPopup(client.auth, provider);
      const token = await result.user.getIdToken(true);
      await client.sdk.signOut(client.auth);
      onResult({id_token: token});
    } catch (error) {
      const messages = {
        "auth/popup-closed-by-user": "Google sign-in was cancelled. You can try again.",
        "auth/cancelled-popup-request": "Google sign-in was cancelled. You can try again.",
        "auth/popup-blocked": "Allow popups for this site, then try again.",
        "auth/unauthorized-domain": "This site's domain needs to be authorized in Firebase.",
        "auth/operation-not-allowed": "Enable Google sign-in in Firebase Authentication.",
        "auth/account-exists-with-different-credential": "An account already uses this email. Log in with its existing method.",
        "auth/network-request-failed": "Check your connection and try again."
      };
      setMessage(messages[error.code] || "Google sign-in couldn't finish. Please try again.");
    } finally {
      if (client.auth.currentUser) await client.sdk.signOut(client.auth).catch(() => {});
      setBusy(false);
    }
  };
  return <div className="google-auth">
    <button type="button" className="google-button" disabled={!client || busy || disabled} onClick={signIn}>
      <span aria-hidden="true" className="google-mark">G</span>
      {busy ? "Connecting to Google…" : label}
    </button>
    {message && <p role="alert" className="field-error">{message}</p>}
  </div>;
}
''']


def google_button(label, disabled=False):
    from bloomcart.state import AppState
    return GoogleAuthButton.create(
        config={"apiKey": settings.FIREBASE_API_KEY, "authDomain": settings.FIREBASE_AUTH_DOMAIN,
                "projectId": settings.FIREBASE_PROJECT_ID},
        emulator=os.environ.get("FIREBASE_AUTH_EMULATOR_HOST", ""),
        label=label, disabled=disabled,
        on_result=AppState.google_authenticated)
