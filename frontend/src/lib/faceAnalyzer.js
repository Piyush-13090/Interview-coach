/**
 * Browser-side video monitoring.
 *
 * All face analysis runs locally on the candidate's machine via MediaPipe.
 * Only aggregated numbers (percentages and scores) are ever sent to the server —
 * no frames, no video, no landmarks. That keeps it fast, free, and private.
 */

const WASM_BASE =
  process.env.NEXT_PUBLIC_MEDIAPIPE_WASM ||
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.18/wasm'

const MODEL_URL =
  process.env.NEXT_PUBLIC_FACE_MODEL ||
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'

/** Landmark indices we sample. */
const NOSE_TIP = 1
const FACE_LEFT = 234
const FACE_RIGHT = 454
const CHIN = 152
const FOREHEAD = 10

/** A frame counts as eye contact when head and gaze are both close to centre. */
const YAW_TOLERANCE = 0.17
const PITCH_TOLERANCE = 0.2
const GAZE_TOLERANCE = 0.42

const SAMPLE_INTERVAL_MS = 200 // 5 fps is plenty and keeps the CPU quiet

/**
 * MediaPipe's WASM runtime writes its startup banner to console.error, e.g.
 *   "INFO: Created TensorFlow Lite XNNPACK delegate for CPU."
 * Nothing is wrong — but Next.js treats any console.error as a Console Error and
 * throws a full-screen overlay over the interview. We filter those specific
 * informational lines and let everything else through untouched.
 */
const BENIGN_MEDIAPIPE_LOG = /^INFO: (Created TensorFlow Lite|Initialized TensorFlow Lite|Successfully)/

let noiseFilterInstalled = false

function silenceMediapipeBanner() {
  if (noiseFilterInstalled || typeof console === 'undefined') return
  noiseFilterInstalled = true

  for (const level of ['error', 'warn', 'info']) {
    const original = console[level].bind(console)
    console[level] = (...args) => {
      if (typeof args[0] === 'string' && BENIGN_MEDIAPIPE_LOG.test(args[0])) {
        console.debug('[mediapipe]', ...args)
        return
      }
      original(...args)
    }
  }
}

function blend(categories, name) {
  const found = categories?.find(c => c.categoryName === name)
  return found ? found.score : 0
}

/**
 * Head yaw from landmark asymmetry rather than the transformation matrix —
 * scale-invariant and independent of matrix conventions.
 * Returns roughly -1 (turned right) .. 0 (facing camera) .. 1 (turned left).
 */
function estimateYaw(points) {
  const nose = points[NOSE_TIP]
  const left = points[FACE_LEFT]
  const right = points[FACE_RIGHT]
  if (!nose || !left || !right) return 0
  const leftSpan = Math.abs(nose.x - left.x)
  const rightSpan = Math.abs(right.x - nose.x)
  const total = leftSpan + rightSpan
  if (total < 1e-6) return 0
  return (leftSpan - rightSpan) / total
}

/** Head pitch from where the nose sits between forehead and chin. */
function estimatePitch(points) {
  const nose = points[NOSE_TIP]
  const top = points[FOREHEAD]
  const bottom = points[CHIN]
  if (!nose || !top || !bottom) return 0
  const span = bottom.y - top.y
  if (Math.abs(span) < 1e-6) return 0
  // ~0.45 when facing the camera straight on.
  return ((nose.y - top.y) / span - 0.45) * 2
}

/** How far the eyes are averted from centre, 0 (dead ahead) .. 1 (fully away). */
function estimateGazeAversion(shapes) {
  if (!shapes) return 0
  return Math.max(
    blend(shapes, 'eyeLookOutLeft'), blend(shapes, 'eyeLookOutRight'),
    blend(shapes, 'eyeLookInLeft'), blend(shapes, 'eyeLookInRight'),
    blend(shapes, 'eyeLookUpLeft'), blend(shapes, 'eyeLookUpRight'),
    blend(shapes, 'eyeLookDownLeft'), blend(shapes, 'eyeLookDownRight'),
  )
}

export class FaceAnalyzer {
  constructor() {
    this.landmarker = null
    this.ready = false
    this.unsupportedReason = ''
    this.running = false
    this._raf = null
    this._lastSampleAt = 0
    this._listeners = new Set()
    this._reset()
  }

  _reset() {
    this.samples = 0
    this.facePresent = 0
    this.multiFace = 0
    this.eyeContact = 0
    this.smiling = 0
    this.blinkFrames = 0
    this.nosePositions = []
    this.awayStreak = 0
    this.longestAwayStreak = 0
    this.absentStreak = 0
    this.longestAbsentStreak = 0
  }

  /** Subscribe to live per-sample values for the on-screen indicator. */
  subscribe(listener) {
    this._listeners.add(listener)
    return () => this._listeners.delete(listener)
  }

  async init() {
    if (this.ready || this.unsupportedReason) return this.ready
    silenceMediapipeBanner()
    try {
      const vision = await import('@mediapipe/tasks-vision')
      const fileset = await vision.FilesetResolver.forVisionTasks(WASM_BASE)
      this.landmarker = await vision.FaceLandmarker.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: MODEL_URL, delegate: 'GPU' },
        runningMode: 'VIDEO',
        numFaces: 2, // a second face is worth flagging
        outputFaceBlendshapes: true,
        outputFacialTransformationMatrixes: false,
      })
      this.ready = true
    } catch (err) {
      // Video analysis is strictly optional — the interview continues without it.
      this.unsupportedReason = err?.message || 'Face analysis is unavailable in this browser.'
      this.ready = false
    }
    return this.ready
  }

  /** The monitor component hands us its <video> element once the camera is live. */
  attach(videoElement) {
    this._video = videoElement || null
  }

  start(videoElement) {
    if (videoElement) this._video = videoElement
    if (!this.ready || !this._video) return false
    this._reset()
    this.running = true
    this._loop()
    return true
  }

  _loop = () => {
    if (!this.running) return
    this._raf = requestAnimationFrame(this._loop)

    const now = performance.now()
    if (now - this._lastSampleAt < SAMPLE_INTERVAL_MS) return
    this._lastSampleAt = now

    const video = this._video
    if (!video || video.readyState < 2 || video.videoWidth === 0) return

    let result
    try {
      result = this.landmarker.detectForVideo(video, now)
    } catch {
      return // a dropped frame is not worth surfacing
    }

    this.samples += 1
    const faces = result?.faceLandmarks || []

    if (faces.length === 0) {
      this.absentStreak += 1
      this.longestAbsentStreak = Math.max(this.longestAbsentStreak, this.absentStreak)
      this.awayStreak += 1
      this.longestAwayStreak = Math.max(this.longestAwayStreak, this.awayStreak)
      this._emit({ facePresent: false, eyeContact: false, smiling: false })
      return
    }

    this.absentStreak = 0
    this.facePresent += 1
    if (faces.length > 1) this.multiFace += 1

    const points = faces[0]
    const shapes = result.faceBlendshapes?.[0]?.categories

    const yaw = estimateYaw(points)
    const pitch = estimatePitch(points)
    const aversion = estimateGazeAversion(shapes)
    const looking =
      Math.abs(yaw) < YAW_TOLERANCE &&
      Math.abs(pitch) < PITCH_TOLERANCE &&
      aversion < GAZE_TOLERANCE

    if (looking) {
      this.eyeContact += 1
      this.awayStreak = 0
    } else {
      this.awayStreak += 1
      this.longestAwayStreak = Math.max(this.longestAwayStreak, this.awayStreak)
    }

    const smile = Math.max(blend(shapes, 'mouthSmileLeft'), blend(shapes, 'mouthSmileRight'))
    if (smile > 0.25) this.smiling += 1

    const nose = points[NOSE_TIP]
    if (nose) {
      this.nosePositions.push({ x: nose.x, y: nose.y })
      if (this.nosePositions.length > 900) this.nosePositions.shift()
    }

    this._emit({ facePresent: true, eyeContact: looking, smiling: smile > 0.25, yaw, pitch })
  }

  _emit(sample) {
    this._listeners.forEach(listener => {
      try { listener(sample) } catch { /* a bad listener must not stop sampling */ }
    })
  }

  /** Head stability: 100 = perfectly still, falling off with positional variance. */
  _headStability() {
    const points = this.nosePositions
    if (points.length < 5) return null
    const meanX = points.reduce((s, p) => s + p.x, 0) / points.length
    const meanY = points.reduce((s, p) => s + p.y, 0) / points.length
    const variance =
      points.reduce((s, p) => s + (p.x - meanX) ** 2 + (p.y - meanY) ** 2, 0) / points.length
    // Normalised coordinates, so a std of ~0.05 is already noticeable movement.
    return Math.round(Math.max(0, Math.min(100, 100 - Math.sqrt(variance) * 900)))
  }

  /** Stop sampling and return the aggregate for this answer. */
  stop() {
    this.running = false
    if (this._raf) cancelAnimationFrame(this._raf)
    this._raf = null

    if (this.samples < 5) return null // too little data to report honestly

    const pct = n => Math.round((n / this.samples) * 1000) / 10
    const facePresentPct = pct(this.facePresent)
    const eyeContactPct = this.facePresent > 0
      ? Math.round((this.eyeContact / this.facePresent) * 1000) / 10
      : 0

    const awaySeconds = (this.longestAwayStreak * SAMPLE_INTERVAL_MS) / 1000
    const absentSeconds = (this.longestAbsentStreak * SAMPLE_INTERVAL_MS) / 1000

    const flags = []
    if (facePresentPct < 70) flags.push('face out of frame for part of the answer')
    if (absentSeconds >= 3) flags.push(`camera lost your face for ${absentSeconds.toFixed(0)}s`)
    if (awaySeconds >= 4) flags.push(`looked away for ${awaySeconds.toFixed(0)}s at a stretch`)
    if (eyeContactPct < 35) flags.push('very little eye contact with the camera')
    if (this.multiFace / Math.max(1, this.samples) > 0.2) flags.push('more than one face in frame')

    return {
      eye_contact_pct: eyeContactPct,
      head_stability: this._headStability(),
      smile_pct: pct(this.smiling),
      face_present_pct: facePresentPct,
      flags,
    }
  }

  dispose() {
    this.stop()
    this._listeners.clear()
    try { this.landmarker?.close?.() } catch { /* already closed */ }
    this.landmarker = null
    this.ready = false
  }
}
