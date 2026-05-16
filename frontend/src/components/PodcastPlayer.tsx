import { useMemo, useRef, useState } from "react";
import { Download, Pause, Play, Radio } from "lucide-react";
import type { Podcast } from "../api/insightslm";

interface PodcastPlayerProps {
  podcast: Podcast | null;
  loading: boolean;
  onGenerate: () => Promise<void>;
}

export function PodcastPlayer({ podcast, loading, onGenerate }: PodcastPlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

  const hasAudio = Boolean(podcast?.audio_url);
  const scriptTurns = useMemo(() => podcast?.script?.split(/\n+/).filter(Boolean) ?? [], [podcast?.script]);

  const toggle = async () => {
    if (!audioRef.current) return;
    if (audioRef.current.paused) {
      await audioRef.current.play();
      setPlaying(true);
    } else {
      audioRef.current.pause();
      setPlaying(false);
    }
  };

  const changeSpeed = (value: number) => {
    setSpeed(value);
    if (audioRef.current) {
      audioRef.current.playbackRate = value;
    }
  };

  return (
    <section className="podcast-panel" aria-label="Podcast">
      <div className="section-heading">
        <h2>Podcast</h2>
        <Radio size={18} />
      </div>
      <button className="primary-action" type="button" disabled={loading} onClick={() => void onGenerate()}>
        {loading ? "Generating" : "Generate Podcast"}
      </button>
      {loading && (
        <div className="waveform" aria-hidden="true">
          <span />
          <span />
          <span />
          <span />
          <span />
        </div>
      )}
      {hasAudio && (
        <div className="audio-console">
          <audio ref={audioRef} src={podcast?.audio_url} onEnded={() => setPlaying(false)} />
          <button className="icon-button large" type="button" onClick={() => void toggle()} aria-label="Play podcast">
            {playing ? <Pause size={18} /> : <Play size={18} />}
          </button>
          <div className="speed-group" aria-label="Playback speed">
            {[1, 1.5, 2].map((value) => (
              <button
                className={speed === value ? "is-selected" : ""}
                type="button"
                key={value}
                onClick={() => changeSpeed(value)}
              >
                {value}x
              </button>
            ))}
          </div>
          <a className="icon-button large" href={podcast?.audio_url} aria-label="Download podcast">
            <Download size={18} />
          </a>
        </div>
      )}
      {scriptTurns.length > 0 && (
        <div className="transcript">
          {scriptTurns.map((turn, index) => (
            <p key={`${turn}-${index}`}>{turn}</p>
          ))}
        </div>
      )}
    </section>
  );
}

