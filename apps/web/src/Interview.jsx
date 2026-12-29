import { useState, useEffect, useRef } from 'react'
import { useAuthStore } from './store/authStore'
import { apiRequest } from './apiClient'

export default function Interview() {
  const { session } = useAuthStore()
  const token = session?.access_token

  // Session configuration state
  const [roundType, setRoundType] = useState('technical')
  const [targetRole, setTargetRole] = useState('Software Engineer')
  const [totalQuestions, setTotalQuestions] = useState(3)

  // History & active interview state
  const [pastSessions, setPastSessions] = useState([])
  const [loadingHistory, setLoadingHistory] = useState(false)
  const [activeSession, setActiveSession] = useState(null)
  const [currentTurn, setCurrentTurn] = useState(null)
  const [userAnswer, setUserAnswer] = useState('')
  const [isRecording, setIsRecording] = useState(false)
  const [starting, setStarting] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [completing, setCompleting] = useState(false)
  const [lastTurnFeedback, setLastTurnFeedback] = useState(null)
  const [sessionReport, setSessionReport] = useState(null)
  const [elapsedTime, setElapsedTime] = useState(0)
  const [error, setError] = useState('')

  const timerRef = useRef(null)
  const recognitionRef = useRef(null)
  const isRecordingRef = useRef(false)
  const speechBaseTextRef = useRef('')
  const userAnswerRef = useRef('')

  useEffect(() => {
    userAnswerRef.current = userAnswer
  }, [userAnswer])

  async function refreshHistory() {
    if (!token) return
    setLoadingHistory(true)
    try {
      const list = await apiRequest('/interview/sessions', { method: 'GET' }, token)
      if (Array.isArray(list)) {
        setPastSessions(list)
      }
    } catch {
      // Non-fatal if history fetch fails
    } finally {
      setLoadingHistory(false)
    }
  }

  useEffect(() => {
    refreshHistory()
  }, [token])

  // Initialize Web Speech Recognition if supported by browser
  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (SpeechRecognition) {
      const recognition = new SpeechRecognition()
      recognition.continuous = true
      recognition.interimResults = true
      recognition.lang = 'en-US'

      recognition.onresult = (event) => {
        let sessionFinal = ''
        let sessionInterim = ''

        for (let i = 0; i < event.results.length; i++) {
          const res = event.results[i]
          if (res.isFinal) {
            sessionFinal += (sessionFinal ? ' ' : '') + res[0].transcript.trim()
          } else {
            sessionInterim += res[0].transcript
          }
        }

        const base = speechBaseTextRef.current ? speechBaseTextRef.current.trim() : ''
        let combined = base
        if (sessionFinal) {
          combined = combined ? `${combined} ${sessionFinal}` : sessionFinal
        }
        if (sessionInterim) {
          combined = combined ? `${combined} ${sessionInterim.trim()}` : sessionInterim.trim()
        }
        setUserAnswer(combined)
      }

      recognition.onerror = (event) => {
        if (event.error === 'no-speech') {
          return
        }
        console.warn('Speech recognition event:', event.error)
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          isRecordingRef.current = false
          setIsRecording(false)
          setError('Microphone access denied. Please allow microphone permissions in your browser.')
        }
      }

      recognition.onend = () => {
        if (isRecordingRef.current) {
          speechBaseTextRef.current = userAnswerRef.current.trim()
          try {
            recognition.start()
          } catch {
            setTimeout(() => {
              if (isRecordingRef.current) {
                try {
                  recognition.start()
                } catch {}
              }
            }, 150)
          }
        } else {
          setIsRecording(false)
        }
      }

      recognitionRef.current = recognition
    }

    return () => {
      isRecordingRef.current = false
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch {}
      }
    }
  }, [])

  // Timer effect for answer duration
  useEffect(() => {
    if (currentTurn && !lastTurnFeedback && !sessionReport) {
      setElapsedTime(0)
      timerRef.current = setInterval(() => {
        setElapsedTime((prev) => prev + 1)
      }, 1000)
    } else {
      clearInterval(timerRef.current)
    }
    return () => clearInterval(timerRef.current)
  }, [currentTurn, lastTurnFeedback, sessionReport])

  function stopSpeechIfActive() {
    if (isRecordingRef.current && recognitionRef.current) {
      isRecordingRef.current = false
      setIsRecording(false)
      try {
        recognitionRef.current.stop()
      } catch {}
    }
  }

  function toggleRecording() {
    if (!recognitionRef.current) {
      setError('Speech recognition is not supported in this browser. Please type your answer or use Chrome/Edge.')
      return
    }

    if (isRecordingRef.current) {
      stopSpeechIfActive()
      speechBaseTextRef.current = userAnswerRef.current.trim()
    } else {
      setError('')
      isRecordingRef.current = true
      setIsRecording(true)
      speechBaseTextRef.current = userAnswerRef.current.trim()
      try {
        recognitionRef.current.start()
      } catch (err) {
        console.error(err)
      }
    }
  }

  async function handleStartInterview() {
    if (starting) return
    setError('')
    setStarting(true)
    setSessionReport(null)
    setLastTurnFeedback(null)
    speechBaseTextRef.current = ''
    try {
      const created = await apiRequest(
        '/interview/sessions',
        {
          method: 'POST',
          body: JSON.stringify({
            round_type: roundType,
            target_role: targetRole.trim() || 'Software Engineer',
            total_questions: Number(totalQuestions),
            force_new: true,
          }),
        },
        token
      )
      setActiveSession(created)
      await loadNextQuestion(created.id)
    } catch (err) {
      setError(err.message || 'Failed to start interview')
    } finally {
      setStarting(false)
    }
  }

  async function handleResumeSession(sessionToResume) {
    setError('')
    setSessionReport(null)
    setLastTurnFeedback(null)
    setActiveSession(sessionToResume)
    await loadNextQuestion(sessionToResume.id)
  }

  async function handleViewReport(sessionId) {
    setError('')
    try {
      const summary = await apiRequest(`/interview/sessions/${sessionId}`, { method: 'GET' }, token)
      setSessionReport(summary)
      setActiveSession(null)
      setCurrentTurn(null)
    } catch (err) {
      setError(err.message || 'Failed to load interview report')
    }
  }

  async function loadNextQuestion(sessionId = activeSession?.id) {
    speechBaseTextRef.current = ''
    setUserAnswer('')
    setLastTurnFeedback(null)
    try {
      const next = await apiRequest(`/interview/sessions/${sessionId}/next`, { method: 'GET' }, token)
      if (next.is_complete) {
        await finishInterview(sessionId)
      } else {
        setCurrentTurn(next)
      }
    } catch (err) {
      setError(err.message)
    }
  }

  async function handleSubmitAnswer() {
    if (!userAnswer.trim()) {
      setError('Please provide an answer (speech or text) before submitting.')
      return
    }
    setError('')
    setSubmitting(true)
    stopSpeechIfActive()

    try {
      const evaluation = await apiRequest(
        `/interview/sessions/${activeSession.id}/answer`,
        {
          method: 'POST',
          body: JSON.stringify({
            turn_number: currentTurn.turn_number,
            answer_transcript: userAnswer,
            time_taken_s: elapsedTime,
          }),
        },
        token
      )
      setLastTurnFeedback(evaluation)
    } catch (err) {
      setError(err.message || 'Failed to evaluate answer')
    } finally {
      setSubmitting(false)
    }
  }

  async function finishInterview(sessionId = activeSession?.id) {
    if (completing) return
    setCompleting(true)
    stopSpeechIfActive()
    try {
      const summary = await apiRequest(`/interview/sessions/${sessionId}/complete`, { method: 'POST' }, token)
      setSessionReport(summary)
      setCurrentTurn(null)
      setLastTurnFeedback(null)
      refreshHistory()
    } catch (err) {
      setError(err.message)
    } finally {
      setCompleting(false)
    }
  }

  const inProgressSession = pastSessions.find((s) => s.status === 'in_progress')
  const completedSessions = pastSessions.filter((s) => s.status === 'completed')

  // Final Evaluation Report View
  if (sessionReport) {
    return (
      <div className="interview-panel">
        <div className="eyebrow">Interview Completed</div>
        <h2>{sessionReport.round_type.toUpperCase()} Round Performance &mdash; {sessionReport.target_role}</h2>
        <div className="score-summary-card">
          <div className="score-circle">
            <span className="big-number">{Math.round(sessionReport.overall_score)}</span>
            <span className="out-of">/ 100</span>
          </div>
          <p className="summary-desc">{sessionReport.summary_feedback}</p>
        </div>

        <div className="feedback-split">
          <div className="feedback-col strengths">
            <h4>Key Strengths</h4>
            <ul>
              {sessionReport.strengths.length > 0 ? (
                sessionReport.strengths.map((s, i) => <li key={i}>{s}</li>)
              ) : (
                <li>Foundational participation recorded.</li>
              )}
            </ul>
          </div>
          <div className="feedback-col improvements">
            <h4>Recommended Improvements</h4>
            <ul>
              {sessionReport.improvements.length > 0 ? (
                sessionReport.improvements.map((imp, i) => <li key={i}>{imp}</li>)
              ) : (
                <li>Continue practicing with harder multi-part scenarios.</li>
              )}
            </ul>
          </div>
        </div>

        {Array.isArray(sessionReport.turns) && sessionReport.turns.length > 0 && (
          <div className="interview-turns-review">
            <h4>Question-by-Question Breakdown</h4>
            {sessionReport.turns.map((turn) => (
              <div key={turn.id || turn.turn_number} className="turn-feedback-card">
                <div className="interview-header">
                  <div>
                    <span className="eyebrow">Question {turn.turn_number}</span>
                    {turn.topic && <span className="badge">{turn.topic}</span>}
                  </div>
                  <strong className="high-score">{Math.round(turn.overall_turn_score ?? 0)}/100</strong>
                </div>
                <p><strong>Prompt:</strong> {turn.question}</p>
                <p><strong>Your Answer:</strong> {turn.answer_transcript}</p>
                <div className="coach-feedback">
                  <strong>Coach Feedback:</strong>
                  <p>{turn.feedback}</p>
                </div>
                {turn.model_answer && (
                  <details className="model-answer-details">
                    <summary>View Reference Model Answer</summary>
                    <p>{turn.model_answer}</p>
                  </details>
                )}
              </div>
            ))}
          </div>
        )}

        <button
          className="primary"
          onClick={() => {
            setActiveSession(null)
            setSessionReport(null)
            refreshHistory()
          }}
        >
          Back to Interview Room
        </button>
      </div>
    )
  }

  // Pre-interview Setup View
  if (!activeSession || !currentTurn) {
    return (
      <div className="interview-panel">
        <div className="eyebrow">AI Mock Interview Room</div>
        <h2>Practice Live Placement Rounds</h2>
        <p>Dynamic technical and HR interview rounds with speech-to-text input and instant rubric-based scoring.</p>

        {error && <p className="error">{error}</p>}

        {inProgressSession && (
          <div className="interview-resume-banner">
            <div>
              <strong>Unfinished {inProgressSession.round_type.toUpperCase()} Interview</strong>
              <p className="voice-note">
                {inProgressSession.target_role} &middot; Answered {inProgressSession.current_question_index} of{' '}
                {inProgressSession.total_questions} questions
              </p>
            </div>
            <button type="button" className="primary" onClick={() => handleResumeSession(inProgressSession)}>
              Resume Session
            </button>
          </div>
        )}

        <div className="setup-grid">
          <label>
            <span>Round Type</span>
            <select value={roundType} onChange={(e) => setRoundType(e.target.value)}>
              <option value="technical">Technical Round (DSA, System Design, Core CS)</option>
              <option value="hr">HR & Behavioral Round (STAR Method, Culture Fit)</option>
            </select>
          </label>

          <label>
            <span>Target Role</span>
            <input
              type="text"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              placeholder="e.g. Full Stack Developer, ML Engineer"
            />
          </label>

          <label>
            <span>Question Count</span>
            <select value={totalQuestions} onChange={(e) => setTotalQuestions(Number(e.target.value))}>
              <option value={2}>2 Questions (Quick Sprint)</option>
              <option value={3}>3 Questions (Standard Mock)</option>
              <option value={5}>5 Questions (Comprehensive)</option>
            </select>
          </label>
        </div>

        <button className="primary-action" onClick={handleStartInterview} disabled={starting}>
          {starting ? 'Preparing Interview Room...' : 'Enter Interview Room'}
        </button>

        {!loadingHistory && completedSessions.length > 0 && (
          <div className="interview-history">
            <h4>Past Mock Interviews</h4>
            <div className="interview-history-list">
              {completedSessions.slice(0, 5).map((item) => (
                <div key={item.id} className="interview-history-item">
                  <div>
                    <strong>{item.round_type.toUpperCase()} &middot; {item.target_role}</strong>
                    <div className="voice-note">
                      {item.current_question_index}/{item.total_questions} questions &middot; Score:{' '}
                      {Math.round(item.overall_score ?? 0)}/100
                    </div>
                  </div>
                  <button type="button" className="secondary" onClick={() => handleViewReport(item.id)}>
                    View Report
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  // Active Question / Feedback Turn View
  return (
    <div className="interview-panel">
      <div className="interview-header">
        <div>
          <span className="eyebrow">{activeSession.round_type.toUpperCase()} ROUND</span>
          <span className="badge">{currentTurn.question?.topic}</span>
        </div>
        <div className="turn-indicator">
          Question {currentTurn.turn_number} of {currentTurn.total_questions}
          <span className="timer-badge">⏱ {elapsedTime}s</span>
        </div>
      </div>

      <div className="question-box">
        <h3>{currentTurn.question?.question}</h3>
        {currentTurn.question?.context_hint && (
          <p className="hint-text">💡 Hint: {currentTurn.question.context_hint}</p>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      {!lastTurnFeedback ? (
        <div className="answer-section">
          <div className="voice-controls">
            <button
              type="button"
              className={`mic-button ${isRecording ? 'recording' : ''}`}
              onClick={toggleRecording}
            >
              {isRecording ? '⏹ Stop Speaking' : '🎤 Speak Answer (Live STT)'}
            </button>
            <span className="voice-note">
              {isRecording ? 'Listening... Speak clearly into your mic.' : 'Or type your answer below:'}
            </span>
          </div>

          <textarea
            className="answer-textarea"
            rows={5}
            value={userAnswer}
            onChange={(e) => {
              const val = e.target.value
              setUserAnswer(val)
              if (!isRecordingRef.current) {
                speechBaseTextRef.current = val
              }
            }}
            placeholder="Type or dictate your answer here..."
          />

          <div className="turn-actions">
            <button
              type="button"
              className="secondary"
              onClick={() => finishInterview()}
              disabled={submitting || completing}
            >
              {completing ? 'Finishing...' : 'End Interview Early'}
            </button>
            <button className="primary" onClick={handleSubmitAnswer} disabled={submitting || completing}>
              {submitting ? 'Analyzing with Rubric AI...' : 'Submit Answer for Rubric Evaluation'}
            </button>
          </div>
        </div>
      ) : (
        <div className="turn-feedback-card">
          <h4>Turn {lastTurnFeedback.turn_number} Evaluation</h4>
          <div className="rubric-meters">
            <div className="meter-item">
              <span>{activeSession.round_type === 'technical' ? 'Technical Accuracy' : 'STAR / Context'}</span>
              <strong>{lastTurnFeedback.scores.accuracy}/10</strong>
            </div>
            <div className="meter-item">
              <span>{activeSession.round_type === 'technical' ? 'Structure & Trade-offs' : 'Ownership & Fit'}</span>
              <strong>{lastTurnFeedback.scores.structure}/10</strong>
            </div>
            <div className="meter-item">
              <span>Communication Clarity</span>
              <strong>{lastTurnFeedback.scores.communication}/10</strong>
            </div>
            <div className="meter-item total">
              <span>Turn Score</span>
              <strong className="high-score">{Math.round(lastTurnFeedback.scores.overall)}/100</strong>
            </div>
          </div>

          <div className="coach-feedback">
            <strong>AI Coach Feedback:</strong>
            <p>{lastTurnFeedback.feedback}</p>
          </div>

          <details className="model-answer-details">
            <summary>View Reference Model Answer</summary>
            <p>{lastTurnFeedback.model_answer}</p>
          </details>

          <div className="turn-actions">
            {lastTurnFeedback.is_complete ? (
              <button className="primary" onClick={() => finishInterview()} disabled={completing}>
                {completing ? 'Generating Report...' : 'View Final Placement Report'}
              </button>
            ) : (
              <button className="primary" onClick={() => loadNextQuestion()}>
                Next Question ({lastTurnFeedback.next_turn_number} of {activeSession.total_questions}) &rarr;
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
