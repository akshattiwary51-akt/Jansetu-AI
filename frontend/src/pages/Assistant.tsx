import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, PageTitle, SampleBadge } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { canSpeak, recognitionCtor, speak } from "../lib/speech";
import type { AssistantReply } from "../lib/types";

type Turn = { from: "you"; text: string } | { from: "bot"; data: AssistantReply; lang: string };
const LOCALE = { en: "en-IN", hi: "hi-IN" };

export default function Assistant() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<"en" | "hi">("en");
  const [context, setContext] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [listening, setListening] = useState(false);
  const stop = useRef<() => void>(() => {});
  const Recognition = recognitionCtor();

  useEffect(() => () => {
    stop.current();
    if (canSpeak()) window.speechSynthesis.cancel();
  }, []);

  async function send(message: string) {
    if (!message.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<AssistantReply>(
        "/assistant/messages", { message, language, context }, { timeout: 60000 });
      setTurns((t) => [...t, { from: "you", text: message },
        { from: "bot", data, lang: LOCALE[language] }]);
      setContext(data.context);
      setText("");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  function listen() {
    if (!Recognition) return;
    const recognition = new Recognition();
    recognition.lang = LOCALE[language];
    recognition.onresult = (e) => setText(e.results[0][0].transcript);
    recognition.onerror = () => setError("Voice input did not work. You can type instead.");
    recognition.onend = () => setListening(false);
    stop.current = () => recognition.abort();
    setError("");
    setListening(true);
    recognition.start();
  }

  return (
    <div className="max-w-3xl">
      <PageTitle title="Assistant">
        Answers come from loaded sources. It cannot approve or reject anything. Conversations are
        not saved.
      </PageTitle>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <label>Language{" "}
          <select className="rounded-md border border-slate-300 bg-white px-2 py-1"
            value={language} onChange={(e) => setLanguage(e.target.value as "en" | "hi")}>
            <option value="en">English</option>
            <option value="hi">हिन्दी</option>
          </select>
        </label>
        {turns.length > 0 && (
          <Button variant="outline" onClick={() => { setTurns([]); setContext({}); }}>
            Start over
          </Button>
        )}
      </div>
      <ul aria-live="polite" className="space-y-3">
        {turns.map((turn, i) => turn.from === "you" ? (
          <li key={i} className="ml-auto w-fit max-w-[85%] rounded-lg bg-navy-900 px-4 py-2
            text-white">{turn.text}</li>
        ) : (
          <li key={i}>
            <Card className="p-4">
              <p lang={turn.lang} className="whitespace-pre-line">{turn.data.reply}</p>
              {turn.data.mode === "model" && (
                <p className="mt-2 text-xs text-slate-600">
                  Worded by a language model from the sources below. Check them.</p>
              )}
              {turn.data.confidence && (
                <p className="mt-2 text-xs font-semibold">
                  Source match: {turn.data.confidence}</p>
              )}
              {turn.data.sources.length > 0 && (
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer font-medium">
                    Sources ({turn.data.sources.length})</summary>
                  <ol className="mt-2 space-y-2">
                    {turn.data.sources.map((s, n) => (
                      <li key={n}>
                        [{n + 1}] {s.document}, version {s.version}
                        {s.section && `, ${s.section}`}{s.page && `, page ${s.page}`}{" "}
                        {s.sample && <SampleBadge />}
                        {s.excerpt && turn.data.mode === "model" && (
                          <blockquote className="border-l-4 border-slate-300 pl-2 text-slate-600">
                            {s.excerpt}</blockquote>
                        )}
                      </li>
                    ))}
                  </ol>
                </details>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                {turn.data.service && (
                  <Link className="self-center text-sm underline"
                    to={`/services/${turn.data.service.slug}`}>
                    Open {turn.data.service.name}</Link>
                )}
                {canSpeak() && (
                  <Button variant="outline" onClick={() => speak(turn.data.reply, turn.lang)}>
                    Read aloud</Button>
                )}
                {i === turns.length - 1 && turn.data.suggestions.map((s) => (
                  <Button key={s} variant="outline" disabled={busy} onClick={() => send(s)}>
                    {s}</Button>
                ))}
              </div>
            </Card>
          </li>
        ))}
      </ul>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      <form className="mt-4 flex flex-wrap gap-2"
        onSubmit={(e) => { e.preventDefault(); void send(text); }}>
        <input aria-label="Your question" value={text} maxLength={500}
          onChange={(e) => setText(e.target.value)}
          placeholder="Which documents do I need for an income certificate?"
          className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-3 py-2" />
        {Recognition && (
          <Button type="button" variant="outline" onClick={listen} disabled={listening}>
            {listening ? "Listening…" : "Speak"}</Button>
        )}
        <Button type="submit" disabled={busy || !text.trim()}>{busy ? "Asking…" : "Ask"}</Button>
      </form>
      <p className="mt-2 text-xs text-slate-600">
        {Recognition
          ? "Voice input uses your browser's speech service, which may send audio to its vendor."
          : "Voice input is not supported by this browser."}
      </p>
    </div>
  );
}
