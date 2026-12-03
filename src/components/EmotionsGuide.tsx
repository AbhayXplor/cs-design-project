import { 
  Smile, 
  Sparkles, 
  Frown, 
  Flame, 
  ShieldAlert, 
  Heart, 
  Info, 
  Speech, 
  Quote, 
  Eye, 
  Compass,
  CheckCircle2
} from "lucide-react";

interface GuideItemProps {
  icon: any;
  title: string;
  advice: string;
  acousticCues: string;
  examplePhrase: string;
  colorClasses: string;
  vadQuadrant: string;
  onSelectPrompt?: (phrase: string) => void;
}

function GuideItem({ icon: Icon, title, advice, acousticCues, examplePhrase, colorClasses, vadQuadrant, onSelectPrompt }: GuideItemProps) {
  return (
    <div className="p-4 rounded-xl border border-slate-100 dark:border-slate-800/80 bg-slate-50/50 dark:bg-slate-800/40 hover:bg-slate-50 dark:hover:bg-slate-800/70 transition-colors duration-200 flex flex-col justify-between gap-3">
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className={`p-1.5 rounded-lg border ${colorClasses}`}>
              <Icon className="w-4 h-4" />
            </div>
            <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">{title}</h4>
          </div>
          <span className="text-[9px] font-mono font-bold text-slate-400 dark:text-slate-500 bg-white dark:bg-slate-900 border border-slate-200/60 dark:border-slate-800 px-1.5 py-0.5 rounded">
            {vadQuadrant}
          </span>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
          <strong className="text-slate-800 dark:text-slate-100">Acoustic Cue:</strong> {advice}
        </p>
        <div className="flex flex-wrap gap-1">
          {acousticCues.split(", ").map((cue, i) => (
            <span key={`cue-${i}-${cue}`} className="text-[9px] bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 text-slate-500 dark:text-slate-400 font-semibold px-2 py-0.5 rounded-md uppercase">
              {cue}
            </span>
          ))}
        </div>
      </div>

      {/* Clickable example phrase */}
      {onSelectPrompt && (
        <button
          type="button"
          onClick={() => onSelectPrompt(examplePhrase)}
          className="mt-1 text-left p-2 rounded-lg bg-white dark:bg-slate-900 border border-slate-200/70 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-700 hover:bg-indigo-50/40 dark:hover:bg-indigo-950/30 text-[11px] text-slate-600 dark:text-slate-300 hover:text-indigo-700 dark:hover:text-indigo-400 transition-all flex items-start gap-1.5 group cursor-pointer"
          title="Click to send or practice saying this phrase"
        >
          <Quote className="w-3 h-3 text-slate-400 dark:text-slate-500 group-hover:text-indigo-500 shrink-0 mt-0.5" />
          <span className="italic">"{examplePhrase}"</span>
        </button>
      )}
    </div>
  );
}

interface EmotionsGuideProps {
  onSelectPrompt?: (phrase: string) => void;
}

export default function EmotionsGuide({ onSelectPrompt }: EmotionsGuideProps) {
  return (
    <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800/80 p-6 shadow-sm flex flex-col gap-5 transition-colors" id="vocal-acoustics-guide">
      <div className="flex items-start gap-3">
        <div className="p-2 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-100 dark:border-indigo-900 text-indigo-600 dark:text-indigo-400">
          <Speech className="w-5 h-5" />
        </div>
        <div>
          <h2 className="text-base font-bold text-slate-800 dark:text-slate-100 tracking-tight">Affective Science Voice Lab</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 leading-relaxed">
            Multimodal detection combines client-side DSP audio physics (autocorrelation pitch, RMS energy, spectral centroid) with Gemini 3.1 Live's prosodic & semantic perception.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <GuideItem
          icon={Sparkles}
          title="Joy / Exuberance"
          advice="Elevate your pitch (250Hz+), add high energy, and speak with a fast, bouncy cadence."
          acousticCues="high F0, fast tempo, bright timbre"
          examplePhrase="I just received incredible news and I'm overjoyed!"
          colorClasses="text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40 border-amber-100 dark:border-amber-900"
          vadQuadrant="+V, +A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Smile}
          title="Serenity / Peace"
          advice="Maintain steady respiration, lower voice intensity, and pace words with relaxed intervals."
          acousticCues="low intensity, stable pitch, warm timbre"
          examplePhrase="I spent the early morning watching sunrise on the patio and feel completely at peace."
          colorClasses="text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 border-emerald-100 dark:border-emerald-900"
          vadQuadrant="+V, -A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Eye}
          title="Curiosity / Inquisitive"
          advice="Use upward terminal pitch contours (question inflections) and an active, attentive rhythm."
          acousticCues="rising pitch, focused tempo, moderate loudness"
          examplePhrase="Wait, how exactly does quantum entanglement transmit state information?"
          colorClasses="text-cyan-600 dark:text-cyan-400 bg-cyan-50 dark:bg-cyan-950/40 border-cyan-100 dark:border-cyan-900"
          vadQuadrant="+V, ~A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Sparkles}
          title="Awe & Inspiration"
          advice="Elongate vowels, draw a deep audible breath, and express breathless admiration."
          acousticCues="wide pitch excursion, breathy resonance, dynamic pauses"
          examplePhrase="Standing under the Milky Way in the silent desert was breathtakingly sublime."
          colorClasses="text-fuchsia-600 dark:text-fuchsia-400 bg-fuchsia-50 dark:bg-fuchsia-950/40 border-fuchsia-100 dark:border-fuchsia-900"
          vadQuadrant="+V, +A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Flame}
          title="Frustration / Anger"
          advice="Sharpen syllabic attacks, increase decibel loudness, and elevate spectral brightness."
          acousticCues="harsh timbre, loud RMS dB, fast onset"
          examplePhrase="This is driving me crazy! Why does it fail every single time?!"
          colorClasses="text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 border-rose-100 dark:border-rose-900"
          vadQuadrant="-V, +A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={ShieldAlert}
          title="Tension / Anxiety"
          advice="Introduce micro-tremors in pitch (jitter), shallow pacing, and frequent hesitant pauses."
          acousticCues="pitch jitter, breathiness, rapid onset"
          examplePhrase="I'm terrified I won't finish this presentation in time, my heart is racing."
          colorClasses="text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-950/40 border-purple-100 dark:border-purple-900"
          vadQuadrant="-V, +A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Frown}
          title="Melancholy / Sorrow"
          advice="Drop fundamental pitch, lower voice intensity below -30dB, and stretch vowels slowly."
          acousticCues="subdued volume, flat contour, long pauses"
          examplePhrase="I'm feeling really down and exhausted today, nothing seems to be working."
          colorClasses="text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/40 border-blue-100 dark:border-blue-900"
          vadQuadrant="-V, -A"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Heart}
          title="Objective Neutral"
          advice="Flat declarative inflection, nominal pitch, consistent cadence without modulation."
          acousticCues="standard inflection, steady cadence, balanced timbre"
          examplePhrase="The meeting is scheduled for Thursday at two o'clock in room B."
          colorClasses="text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-800/50 border-slate-100 dark:border-slate-800"
          vadQuadrant="0, 0"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={Frown}
          title="DAIC Flat Affect (Masked Fatigue)"
          advice="Speak with minimal pitch inflection (<2.5 semitones), subdued vocal energy, and monotone cadence despite positive words."
          acousticCues="flat F0 (<2.5 st), subdued dB, monotone cadence"
          examplePhrase="Yeah, I'm completely fine and ready to drive, don't worry about me."
          colorClasses="text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-800"
          vadQuadrant="Masking Flag"
          onSelectPrompt={onSelectPrompt}
        />
        <GuideItem
          icon={ShieldAlert}
          title="DAIC Hesitation (Cognitive Delay)"
          advice="Insert long hesitation pauses (>0.45 pause ratio) between words with vowel elongation and delayed response latency."
          acousticCues="high pause ratio, delayed latency, trailing F0"
          examplePhrase="I think... uh... my vehicle is at depot bay 4... feeling a bit sluggish."
          colorClasses="text-rose-700 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-800"
          vadQuadrant="Delay Flag"
          onSelectPrompt={onSelectPrompt}
        />
      </div>

      <div className="p-4 rounded-xl bg-indigo-50/60 dark:bg-indigo-950/30 border border-indigo-100/50 dark:border-indigo-900/40 flex gap-3 items-start">
        <Compass className="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <h5 className="text-xs font-bold text-indigo-950 dark:text-indigo-200">Real-Time Prosody & Multimodal Bimodal Fusion</h5>
          <p className="text-[11px] text-indigo-700 dark:text-indigo-300 leading-normal">
            As you speak, watch the <strong>Physical Vocal DSP Biomarkers</strong> compute your fundamental frequency ($F_0$), micro-jitter, and spectral brightness at 30 FPS. The <strong>Russell Circumplex Radar</strong> tracks your Valence $\times$ Arousal coordinates in real time.
          </p>
        </div>
      </div>
    </div>
  );
}
