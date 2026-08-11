import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, MessageSquareText, Mic, Pause, Play, Send, Square, StopCircle, Type, Video } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { abandonGeneralInterview, getGeneralInterview, submitGeneralInterviewAnswer, transcribeGeneralInterviewMedia } from '../../lib/generalInterviewsApi';

function label(value) {
  return (value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function ScoreLine({ labelText, value }) {
  if (value === null || value === undefined) return null;
  return <div className="flex items-center justify-between rounded-lg bg-zinc-900 px-3 py-2 text-sm"><span className="text-zinc-400">{labelText}</span><span className="font-medium text-zinc-100">{Math.round(value)}%</span></div>;
}

function Report({ report }) {
  if (!report) return null;
  const delivery = report.delivery_observations;
  return (
    <section className="glass-card p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold text-white">Final Report</h2>
        <StatusBadge status={label(report.interview_mode || 'TEXT')} />
      </div>
      <p className="mt-2 text-sm text-zinc-400">{report.preparation_feedback_notice}</p>
      <p className="mt-3 text-zinc-300">{report.summary}</p>
      <div className="mt-5 grid gap-3 md:grid-cols-2">
        <ScoreLine labelText="Overall" value={report.overall_score} />
        <ScoreLine labelText="Communication" value={report.score_breakdown.communication_score} />
        <ScoreLine labelText="Clarity" value={report.score_breakdown.clarity_score} />
        <ScoreLine labelText="Technical" value={report.score_breakdown.technical_score} />
        <ScoreLine labelText="STAR" value={report.score_breakdown.behavioural_star_score} />
        <ScoreLine labelText="HR Quality" value={report.score_breakdown.hr_response_quality_score} />
      </div>
      {delivery && (
        <div className="mt-5 rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-sm text-zinc-400">
          <h3 className="font-medium text-white">Delivery Observations</h3>
          <div className="mt-3 grid gap-2 md:grid-cols-2">
            <p>Duration: {delivery.answer_duration_seconds ? `${Math.round(delivery.answer_duration_seconds)}s` : 'Not available'}</p>
            <p>Pace: {delivery.estimated_words_per_minute ? `${Math.round(delivery.estimated_words_per_minute)} wpm` : 'Not available'}</p>
            <p>Filler words: {Object.values(delivery.filler_words || {}).reduce((total, item) => total + item, 0)}</p>
            <p>{delivery.video_framing_note || delivery.audio_quality_note}</p>
          </div>
        </div>
      )}
      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <div><h3 className="font-medium text-white">Strengths</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{report.strongest_areas.map((item) => <li key={item}>{item}</li>)}</ul></div>
        <div><h3 className="font-medium text-white">Weak Areas</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{report.weak_areas.map((item) => <li key={item}>{item}</li>)}</ul></div>
      </div>
    </section>
  );
}

function AnswerComposer({ session, answer, setAnswer, submitting, onSubmit }) {
  const mode = session?.config?.interview_mode || 'TEXT';
  const questionText = session?.current_question?.question_text || '';
  const [mediaBlob, setMediaBlob] = useState(null);
  const [mediaUrl, setMediaUrl] = useState('');
  const [recordingState, setRecordingState] = useState('idle');
  const [mediaError, setMediaError] = useState('');
  const [transcribing, setTranscribing] = useState(false);
  const [transcription, setTranscription] = useState(null);
  const [startedAt, setStartedAt] = useState(null);
  const [speechState, setSpeechState] = useState('idle');
  const [speechAvailable, setSpeechAvailable] = useState(() => Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance));
  const [speechUnlocked, setSpeechUnlocked] = useState(false);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const videoRef = useRef(null);
  const utteranceRef = useRef(null);

  useEffect(() => () => {
    if (mediaUrl) URL.revokeObjectURL(mediaUrl);
    streamRef.current?.getTracks().forEach((track) => track.stop());
    window.speechSynthesis?.cancel();
  }, [mediaUrl]);

  useEffect(() => {
    setAnswer('');
    setMediaBlob(null);
    setTranscription(null);
    setRecordingState('idle');
    setMediaError('');
    window.speechSynthesis?.cancel();
    setSpeechState('idle');
  }, [session?.current_question?.id, setAnswer]);

  useEffect(() => () => {
    window.speechSynthesis?.cancel();
  }, []);

  const buildUtterance = useCallback(() => {
    if (!questionText || !window.SpeechSynthesisUtterance) return null;
    const utterance = new SpeechSynthesisUtterance(questionText);
    utterance.lang = session.config.transcript_language || 'en-US';
    utterance.rate = Number(session.config.speech_rate || localStorage.getItem('candidate_mock_speech_rate') || 1);
    utterance.pitch = Number(session.config.speech_pitch || localStorage.getItem('candidate_mock_speech_pitch') || 1);
    utterance.volume = Number(session.config.speech_volume ?? localStorage.getItem('candidate_mock_speech_volume') ?? 1);
    const preferredVoice = session.config.voice_name || localStorage.getItem('candidate_mock_voice_name') || '';
    const voices = window.speechSynthesis?.getVoices?.() || [];
    const match = voices.find((voice) => voice.name === preferredVoice) || voices.find((voice) => voice.lang === utterance.lang);
    if (match) utterance.voice = match;
    utterance.onstart = () => setSpeechState('speaking');
    utterance.onpause = () => setSpeechState('paused');
    utterance.onresume = () => setSpeechState('speaking');
    utterance.onend = () => setSpeechState('idle');
    utterance.onerror = () => setSpeechState('idle');
    return utterance;
  }, [questionText, session?.config?.speech_rate, session?.config?.speech_pitch, session?.config?.speech_volume, session?.config?.transcript_language, session?.config?.voice_name]);

  const playQuestion = useCallback((unlock = true) => {
    if (!questionText || !window.speechSynthesis || !window.SpeechSynthesisUtterance) {
      setSpeechAvailable(false);
      return;
    }
    if (unlock) setSpeechUnlocked(true);
    window.speechSynthesis.cancel();
    const utterance = buildUtterance();
    if (!utterance) return;
    utteranceRef.current = utterance;
    window.speechSynthesis.speak(utterance);
  }, [buildUtterance, questionText]);

  const pauseSpeech = () => window.speechSynthesis?.pause();
  const resumeSpeech = () => window.speechSynthesis?.resume();
  const stopSpeech = () => {
    window.speechSynthesis?.cancel();
    setSpeechState('idle');
  };

  useEffect(() => {
    if (mode !== 'TEXT' && session?.config?.auto_read_questions && speechUnlocked && questionText) {
      playQuestion(false);
    }
  }, [questionText, mode, session?.config?.auto_read_questions, speechUnlocked, playQuestion]);

  const startRecording = async () => {
    setSpeechUnlocked(true);
    stopSpeech();
    setMediaError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: mode === 'VIDEO' });
      streamRef.current = stream;
      if (videoRef.current) videoRef.current.srcObject = stream;
      const mimeType = mode === 'VIDEO' ? 'video/webm' : 'audio/webm';
      const recorder = new MediaRecorder(stream, { mimeType });
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data?.size) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: mimeType });
        setMediaBlob(blob);
        setMediaUrl((current) => {
          if (current) URL.revokeObjectURL(current);
          return URL.createObjectURL(blob);
        });
        stream.getTracks().forEach((track) => track.stop());
        setRecordingState('stopped');
      };
      recorderRef.current = recorder;
      setStartedAt(Date.now());
      recorder.start();
      setRecordingState('recording');
    } catch {
      setMediaError('Camera or microphone permission was denied, or no compatible device was found.');
    }
  };

  const pauseRecording = () => {
    if (recorderRef.current?.state === 'recording') {
      recorderRef.current.pause();
      setRecordingState('paused');
    }
  };

  const resumeRecording = () => {
    if (recorderRef.current?.state === 'paused') {
      recorderRef.current.resume();
      setRecordingState('recording');
    }
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') recorderRef.current.stop();
  };

  const requestTranscription = async () => {
    if (!mediaBlob || transcribing) return;
    setTranscribing(true);
    setMediaError('');
    try {
      const formData = new FormData();
      formData.append('file', mediaBlob, mode === 'VIDEO' ? 'answer.webm' : 'answer.webm');
      formData.append('media_kind', mode === 'VIDEO' ? 'VIDEO' : 'AUDIO');
      formData.append('duration_seconds', startedAt ? String((Date.now() - startedAt) / 1000) : '');
      formData.append('recording_saved', String(Boolean(session?.config?.save_recording)));
      const response = await transcribeGeneralInterviewMedia(session.id, formData);
      setTranscription(response);
      if (response.transcript) setAnswer(response.transcript);
      if (response.message) setMediaError(response.message);
    } catch (requestError) {
      setMediaError(requestError.message);
    } finally {
      setTranscribing(false);
    }
  };

  if (mode === 'TEXT') {
    return (
      <>
        <textarea rows={8} value={answer} onChange={(e) => setAnswer(e.target.value)} className="mt-5 w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500" placeholder="Type your answer..." />
        <div className="mt-2 flex items-center justify-between text-xs text-zinc-500"><span>{answer.length}/8000</span><span>Follow-ups do not count toward primary progress</span></div>
        <button type="button" onClick={() => onSubmit({ answer })} disabled={submitting || !answer.trim()} className="mt-4 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{submitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}Submit Answer</button>
      </>
    );
  }

  const Icon = mode === 'VIDEO' ? Video : Mic;
  return (
    <div className="mt-5 space-y-4">
      <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-zinc-100">Interviewer voice</p>
            <p className="mt-1 text-xs text-zinc-500">{speechAvailable ? (speechState === 'speaking' ? 'Interviewer is speaking' : recordingState === 'recording' ? 'Listening to your answer' : submitting ? 'Processing response' : 'Ready') : 'Speech synthesis is unavailable in this browser'}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => playQuestion(true)} disabled={!speechAvailable} className="inline-flex items-center rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-brand-500 disabled:opacity-50"><Play className="mr-2 h-4 w-4" />Play</button>
            <button type="button" onClick={pauseSpeech} disabled={speechState !== 'speaking'} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-50">Pause</button>
            <button type="button" onClick={resumeSpeech} disabled={speechState !== 'paused'} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-50">Resume</button>
            <button type="button" onClick={stopSpeech} disabled={speechState === 'idle'} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-50">Stop</button>
            <button type="button" onClick={() => playQuestion(true)} disabled={!speechAvailable} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 disabled:opacity-50">Replay</button>
          </div>
        </div>
      </div>
      <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <Icon className="h-5 w-5 text-brand-300" />
          <StatusBadge status={label(mode)} />
          <StatusBadge status={label(recordingState)} />
        </div>
        {mode === 'VIDEO' && <video ref={videoRef} className="mt-4 aspect-video w-full max-h-80 rounded-lg bg-black object-contain" muted autoPlay playsInline />}
        <div className="mt-4 flex flex-wrap gap-2">
          {recordingState === 'idle' || recordingState === 'stopped' ? <button type="button" onClick={startRecording} className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white">Start Recording</button> : null}
          {recordingState === 'recording' && <button type="button" onClick={pauseRecording} className="inline-flex items-center rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200"><Pause className="mr-2 h-4 w-4" />Pause</button>}
          {recordingState === 'paused' && <button type="button" onClick={resumeRecording} className="inline-flex items-center rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200"><Play className="mr-2 h-4 w-4" />Resume</button>}
          {['recording', 'paused'].includes(recordingState) && <button type="button" onClick={stopRecording} className="inline-flex items-center rounded-lg border border-red-500/40 px-4 py-2 text-sm text-red-300"><Square className="mr-2 h-4 w-4" />Stop</button>}
          {mediaBlob && <button type="button" onClick={requestTranscription} disabled={transcribing} className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200 disabled:opacity-50">{transcribing ? 'Checking transcription...' : 'Transcribe if Available'}</button>}
        </div>
        {mediaUrl && (mode === 'VIDEO' ? <video src={mediaUrl} controls className="mt-4 aspect-video w-full max-h-80 rounded-lg bg-black object-contain" /> : <audio src={mediaUrl} controls className="mt-4 w-full" />)}
        {mediaError && <p className="mt-3 text-sm text-amber-300">{mediaError}</p>}
      </div>
      <label className="block text-sm text-zinc-300">Corrected transcript<textarea rows={8} value={answer} onChange={(e) => setAnswer(e.target.value)} className="mt-2 w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3 text-sm text-zinc-100 outline-none focus:border-brand-500" placeholder="Enter or correct your spoken answer transcript before submitting." /></label>
      <p className="text-xs leading-5 text-zinc-500">The evaluation uses this transcript. Recordings are not submitted as answers, and video observations exclude identity, emotion, protected traits, personality, and hiring verdicts.</p>
      <button type="button" onClick={() => onSubmit({ answer, transcript: answer, media_metadata: transcription?.media_metadata || null })} disabled={submitting || recordingState === 'recording' || recordingState === 'paused' || !answer.trim()} className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{submitting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}Submit Transcript</button>
    </div>
  );
}

export default function GeneralInterviewSession() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [session, setSession] = useState(null);
  const [answer, setAnswer] = useState('');
  const [lastEvaluation, setLastEvaluation] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const loaded = await getGeneralInterview(sessionId);
        if (active) setSession(loaded);
      } catch (requestError) {
        if (active) setError(requestError.message);
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, [sessionId]);

  const submit = async (payload) => {
    if (!session?.current_question || submitting) return;
    setSubmitting(true);
    setError('');
    try {
      const response = await submitGeneralInterviewAnswer(sessionId, { question_id: session.current_question.id, ...payload });
      setSession(response.session);
      setLastEvaluation(response.evaluation);
      setAnswer('');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const abandon = async () => {
    setSubmitting(true);
    try { setSession(await abandonGeneralInterview(sessionId)); } catch (requestError) { setError(requestError.message); } finally { setSubmitting(false); }
  };

  if (loading) return <div className="mx-auto max-w-7xl p-6"><CandidateNavigation /><div className="glass-card flex h-64 items-center justify-center"><Loader2 className="h-8 w-8 animate-spin text-brand-400" /></div></div>;
  const progress = session ? Math.round((session.answered_primary_questions / session.primary_question_count) * 100) : 0;

  return (
    <div className="mx-auto max-w-7xl p-6">
      <CandidateNavigation />
      <div className="mb-6 flex flex-wrap gap-3">
        <Link to="/candidate/interviews/mock/history" className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Interview History</Link>
        <Link to="/candidate/interviews/mock" className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />New Interview</Link>
      </div>
      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}
      <div className="grid gap-6 lg:grid-cols-[280px_1fr_280px]">
        <aside className="glass-card p-5">
          <MessageSquareText className="mb-3 h-6 w-6 text-brand-400" />
          <h1 className="text-xl font-semibold text-white">Mock Interview</h1>
          <div className="mt-3 flex flex-wrap gap-2"><StatusBadge status={label(session?.config?.interview_type)} /><StatusBadge status={label(session?.config?.interview_mode)} /><StatusBadge status={session?.status} /></div>
          <p className="mt-4 text-sm text-zinc-400">Progress: {session?.answered_primary_questions || 0}/{session?.primary_question_count || 0}</p>
          <div className="mt-3 h-2 rounded-full bg-zinc-800"><div className="h-2 rounded-full bg-brand-500" style={{ width: `${progress}%` }} /></div>
          <div className="mt-4 space-y-2 text-sm text-zinc-400"><p>Role: {label(session?.config?.role)}</p><p>Difficulty: {label(session?.current_difficulty)}</p><p>Style: {label(session?.config?.style)}</p></div>
          {session?.status === 'IN_PROGRESS' && <button type="button" onClick={abandon} disabled={submitting} className="mt-5 inline-flex w-full items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-300"><StopCircle className="mr-2 h-4 w-4" />Abandon</button>}
        </aside>

        <main className="space-y-5">
          {session?.status === 'COMPLETED' ? <Report report={session.final_report} /> : (
            <section className="glass-card p-6">
              <div className="mb-3 flex flex-wrap gap-2"><StatusBadge status={label(session?.current_question?.category)} /><StatusBadge status={label(session?.current_question?.topic)} /><StatusBadge status={label(session?.current_question?.difficulty)} /></div>
              <h2 className="text-2xl font-semibold text-white">{session?.current_question?.question_text}</h2>
              {session?.current_question?.context && <p className="mt-3 text-sm text-zinc-500">{session.current_question.context}</p>}
              <AnswerComposer session={session} answer={answer} setAnswer={setAnswer} submitting={submitting} onSubmit={submit} />
            </section>
          )}

          {lastEvaluation && (
            <section className="glass-card p-6">
              <h2 className="text-xl font-semibold text-white">Evaluation</h2>
              <p className="mt-2 text-2xl font-bold text-brand-300">{Math.round(lastEvaluation.overall_score)}%</p>
              <p className="mt-3 text-sm leading-6 text-zinc-300">{lastEvaluation.improved_answer_guidance}</p>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div><h3 className="font-medium text-white">Strengths</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{lastEvaluation.strengths.map((item) => <li key={item}>{item}</li>)}</ul></div>
                <div><h3 className="font-medium text-white">Missing</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-400">{lastEvaluation.missing_points.map((item) => <li key={item}>{item}</li>)}</ul></div>
              </div>
            </section>
          )}

          <section className="glass-card p-6">
            <h2 className="mb-4 text-xl font-semibold text-white">Answer Review</h2>
            <div className="space-y-3">{(session?.turns || []).filter((turn) => turn.answer).map((turn) => <details key={turn.question.id} className="rounded-lg bg-zinc-900 p-4"><summary className="cursor-pointer text-sm font-medium text-zinc-100">{turn.question.question_text} - {Math.round(turn.evaluation?.overall_score || 0)}%</summary><p className="mt-3 whitespace-pre-line break-words text-sm text-zinc-400">{turn.answer.answer}</p><p className="mt-3 text-sm text-zinc-300">{turn.evaluation?.improved_answer_guidance}</p></details>)}</div>
          </section>
        </main>

        <aside className="glass-card p-5">
          <h2 className="font-semibold text-white">Interview Tips</h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-zinc-400">
            <li>Answer the question directly before adding detail.</li>
            <li>Review playback before submitting voice or video transcripts.</li>
            <li>For behavioural questions, cover situation, action, and result.</li>
          </ul>
          <button type="button" onClick={() => navigate('/candidate/interviews/mock')} className="mt-5 w-full rounded-lg bg-brand-500/10 px-4 py-2 text-sm text-brand-300">Start Another</button>
        </aside>
      </div>
    </div>
  );
}
