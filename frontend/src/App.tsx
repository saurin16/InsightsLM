import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { initializeApp } from "firebase/app";
import { getApps } from "firebase/app";
import {
  GoogleAuthProvider,
  User,
  getAuth,
  onAuthStateChanged,
  signInWithPopup,
  signOut
} from "firebase/auth";
import { Globe2, Link2, LogOut, Sparkles, Youtube } from "lucide-react";
import { configureTokenProvider, insightsApi } from "./api/insightslm";
import { ChatInterface } from "./components/ChatInterface";
import { CitationPanel } from "./components/CitationPanel";
import { DocumentUploader } from "./components/DocumentUploader";
import { PodcastPlayer } from "./components/PodcastPlayer";
import { SourceLibrary } from "./components/SourceLibrary";
import { useInsightsStore } from "./store/useInsightsStore";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID
};

function hasFirebaseConfig() {
  return Boolean(firebaseConfig.apiKey && firebaseConfig.authDomain && firebaseConfig.projectId && firebaseConfig.appId);
}

function AuthLanding({
  onSignIn,
  devMode,
  error
}: {
  onSignIn: () => Promise<void>;
  devMode: boolean;
  error: string | null;
}) {
  return (
    <main className="auth-view">
      <section className="auth-hero">
        <div className="brand-mark">
          <Sparkles size={20} />
          <span>InsightsLM</span>
        </div>
        <h1>InsightsLM</h1>
        <p>Privacy-first, multimodal knowledge assistant powered by Google Cloud.</p>
        {error && <p className="auth-error">{error}</p>}
        {devMode ? (
          <a className="primary-action" href="/workspace">
            Continue
          </a>
        ) : (
          <button className="primary-action" type="button" onClick={() => void onSignIn()}>
            Sign in with Google
          </button>
        )}
      </section>
    </main>
  );
}

function UrlCapture({ onSubmit }: { onSubmit: (kind: "youtube" | "webpage", url: string) => Promise<void> }) {
  const [url, setUrl] = useState("");
  const [kind, setKind] = useState<"youtube" | "webpage">("webpage");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const value = url.trim();
    if (!value) return;
    setUrl("");
    void onSubmit(kind, value);
  };

  return (
    <form className="url-capture" onSubmit={submit}>
      <div className="segmented">
        <button type="button" className={kind === "webpage" ? "is-selected" : ""} onClick={() => setKind("webpage")}>
          <Globe2 size={15} />
          <span>Web</span>
        </button>
        <button type="button" className={kind === "youtube" ? "is-selected" : ""} onClick={() => setKind("youtube")}>
          <Youtube size={15} />
          <span>YouTube</span>
        </button>
      </div>
      <label>
        <Link2 size={15} />
        <input value={url} onChange={(event) => setUrl(event.target.value)} placeholder="Paste URL" type="url" />
      </label>
    </form>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [podcastLoading, setPodcastLoading] = useState(false);
  const devMode = import.meta.env.VITE_ALLOW_DEV_AUTH === "true" && !hasFirebaseConfig();

  const {
    sources,
    messages,
    selectedCitation,
    podcast,
    busy,
    error,
    setSources,
    addSource,
    updateSource,
    removeSource,
    setMessages,
    addMessage,
    setSelectedCitation,
    setPodcast,
    setBusy,
    setError
  } = useInsightsStore();

  const auth = useMemo(() => {
    if (!hasFirebaseConfig()) return null;
    const app = getApps().length ? getApps()[0] : initializeApp(firebaseConfig);
    return getAuth(app);
  }, []);

  useEffect(() => {
    if (devMode) {
      configureTokenProvider(async () => "dev");
      setAuthReady(true);
      return;
    }
    if (!auth) {
      setAuthReady(true);
      return;
    }
    const unsubscribe = onAuthStateChanged(auth, (currentUser) => {
      setUser(currentUser);
      configureTokenProvider(async () => {
        if (!currentUser) throw new Error("Not signed in.");
        return currentUser.getIdToken();
      });
      setAuthReady(true);
    });
    return unsubscribe;
  }, [auth, devMode]);

  useEffect(() => {
    if (!authReady || (!user && !devMode)) return;
    void Promise.all([insightsApi.listSources(), insightsApi.history(), insightsApi.getLatestPodcast()])
      .then(async ([sourceRows, historyRows, latestPodcast]) => {
        setSources(sourceRows);
        setMessages(historyRows);
        if (latestPodcast?.podcast_id && latestPodcast.status === "ready") {
          try {
            const blobUrl = await insightsApi.getPodcastAudioUrl(latestPodcast.podcast_id);
            setPodcast({ ...latestPodcast, audio_url: blobUrl });
          } catch {
            setPodcast(latestPodcast);
          }
        }
      })
      .catch((err: Error) => setError(err.message));
  }, [authReady, devMode, setError, setMessages, setPodcast, setSources, user]);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollSources = useCallback(() => {
    const processing = sources.filter((s) => s.status === "processing");
    if (processing.length === 0) {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
      return;
    }
    processing.forEach((s) => {
      insightsApi
        .getSource(s.source_id)
        .then((updated) => {
          if (updated.status !== "processing") updateSource(updated);
        })
        .catch(() => {});
    });
  }, [sources, updateSource]);

  useEffect(() => {
    const hasProcessing = sources.some((s) => s.status === "processing");
    if (hasProcessing && !pollRef.current) {
      pollRef.current = setInterval(pollSources, 5000);
    }
    if (!hasProcessing && pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    return () => {};
  }, [sources, pollSources]);

  const signIn = async () => {
    if (!auth) {
      setError(
        "Firebase web config is missing. Add FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN, FIREBASE_PROJECT_ID, and FIREBASE_APP_ID to .env, then restart the dev server."
      );
      return;
    }
    setError(null);
    try {
      await signInWithPopup(auth, new GoogleAuthProvider());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google sign-in failed");
    }
  };

  const upload = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      addSource(await insightsApi.uploadSource(file));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const addUrl = async (kind: "youtube" | "webpage", url: string) => {
    setBusy(true);
    setError(null);
    try {
      addSource(kind === "youtube" ? await insightsApi.addYouTube(url) : await insightsApi.addWebpage(url));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Source import failed");
    } finally {
      setBusy(false);
    }
  };

  const deleteSource = async (sourceId: string) => {
    setError(null);
    try {
      await insightsApi.deleteSource(sourceId);
      removeSource(sourceId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const sendMessage = async (message: string) => {
    addMessage({ role: "user", content: message, citations: [] });
    setBusy(true);
    setError(null);
    try {
      const response = await insightsApi.sendMessage(message);
      addMessage({ role: "assistant", content: response.answer, citations: response.citations });
      if (response.citations[0]) setSelectedCitation(response.citations[0]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat failed");
    } finally {
      setBusy(false);
    }
  };

  const generate = async () => {
    setPodcastLoading(true);
    setError(null);
    try {
      const pod = await insightsApi.generatePodcast();
      const blobUrl = await insightsApi.getPodcastAudioUrl(pod.podcast_id);
      setPodcast({ ...pod, audio_url: blobUrl });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Podcast generation failed");
    } finally {
      setPodcastLoading(false);
    }
  };

  if (!authReady) {
    return <div className="boot">InsightsLM</div>;
  }

  if (!user && !devMode) {
    return <AuthLanding onSignIn={signIn} devMode={devMode} error={error} />;
  }

  return (
    <div className="workspace">
      <aside className="left-rail">
        <header className="workspace-brand">
          <div className="brand-mark">
            <Sparkles size={18} />
            <span>InsightsLM</span>
          </div>
          {!devMode && auth && (
            <button className="icon-button" type="button" onClick={() => void signOut(auth)} aria-label="Sign out">
              <LogOut size={16} />
            </button>
          )}
        </header>
        <DocumentUploader onUpload={upload} />
        <UrlCapture onSubmit={addUrl} />
        <SourceLibrary sources={sources} onDelete={deleteSource} />
        <PodcastPlayer podcast={podcast} loading={podcastLoading} onGenerate={generate} />
      </aside>
      <ChatInterface messages={messages} busy={busy} onSend={sendMessage} onCitationSelect={setSelectedCitation} />
      <CitationPanel citation={selectedCitation} />
      {error && (
        <button className="toast" type="button" onClick={() => setError(null)}>
          {error}
        </button>
      )}
    </div>
  );
}
