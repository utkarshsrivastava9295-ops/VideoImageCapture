import { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import axios from 'axios'
import './App.css'

const API_BASE = import.meta.env.DEV ? '' : 'http://127.0.0.1:8000'
const STATUS_BASE = 'http://127.0.0.1:8000'

export default function App() {
  const [url, setUrl] = useState('')
  const [numImages, setNumImages] = useState(8)
  const [prioritizeFaces, setPrioritizeFaces] = useState(false)
  const [applyStyle, setApplyStyle] = useState(false)
  const [styleProvider, setStyleProvider] = useState('replicate') // 'replicate' | 'gemini'
  const [status, setStatus] = useState('idle') // idle | loading | success | error
  const [message, setMessage] = useState('')
  const [progressMessage, setProgressMessage] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const pollRef = useRef(null)
  const elapsedRef = useRef(null)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!url.trim()) {
      setMessage('Please enter a YouTube URL.')
      setStatus('error')
      return
    }
    setStatus('loading')
    setMessage('')
    setProgressMessage('Starting…')
    setElapsed(0)

    const elapsedInterval = setInterval(() => {
      setElapsed((s) => s + 1)
    }, 1000)
    elapsedRef.current = elapsedInterval

    const pollInterval = setInterval(async () => {
      try {
        const { data } = await axios.get(`${STATUS_BASE}/api/capture/status`, {
          timeout: 5000,
        })
        if (data.message) setProgressMessage(data.message)
        else if (data.step) setProgressMessage(data.step)
      } catch {
        // keep current message; backend may be busy
      }
    }, 800)
    pollRef.current = pollInterval

    try {
      const { data } = await axios.post(
        `${API_BASE}/api/capture`,
        {
          url: url.trim(),
          num_images: numImages,
          prioritize_faces: prioritizeFaces,
          apply_style: applyStyle,
          style_provider: styleProvider,
        },
        { responseType: 'blob' }
      )
      const blob = new Blob([data], { type: 'application/zip' })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = 'youtube_frames.zip'
      link.click()
      URL.revokeObjectURL(link.href)
      setMessage(
        applyStyle
          ? `Downloaded ${numImages} styled frames as youtube_frames.zip`
          : `Downloaded ${numImages} frames as youtube_frames.zip`
      )
      setStatus('success')
    } catch (err) {
      let msg = 'Something went wrong.'
      if (err.response?.data instanceof Blob) {
        try {
          const text = await err.response.data.text()
          const j = JSON.parse(text)
          msg = j.detail || msg
          if (Array.isArray(msg)) msg = msg[0]?.msg || String(msg)
        } catch {
          msg = 'Invalid URL or video could not be processed.'
        }
      } else if (err.response?.data?.detail) {
        msg = Array.isArray(err.response.data.detail)
          ? err.response.data.detail[0]?.msg || String(err.response.data.detail)
          : err.response.data.detail
      } else if (err.message) {
        msg = err.message
      }
      setMessage(msg)
      setStatus('error')
    } finally {
      clearInterval(pollRef.current)
      if (elapsedRef.current) clearInterval(elapsedRef.current)
      setProgressMessage('')
      setElapsed(0)
    }
  }

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
      if (elapsedRef.current) clearInterval(elapsedRef.current)
    }
  }, [])

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col items-center justify-center p-6 relative overflow-hidden">
      {/* Background gradient orbs */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div
          className="absolute w-[600px] h-[600px] rounded-full bg-violet-600/20 blur-[120px] -top-40 -left-40 animate-[float_6s_ease-in-out_infinite]"
          style={{ animation: 'float 6s ease-in-out infinite' }}
        />
        <div
          className="absolute w-[500px] h-[500px] rounded-full bg-cyan-500/15 blur-[100px] top-1/2 -right-32 animate-[float_8s_ease-in-out_infinite_reverse]"
          style={{ animation: 'float 8s ease-in-out infinite reverse' }}
        />
        <div
          className="absolute w-[400px] h-[400px] rounded-full bg-amber-500/10 blur-[80px] bottom-0 left-1/3 animate-[float_7s_ease-in-out_infinite]"
          style={{ animationDelay: '1s', animation: 'float 7s ease-in-out infinite' }}
        />
      </div>

      <motion.div
        className="relative z-10 w-full max-w-lg"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: 'easeOut' }}
      >
        <motion.div
          className="text-center mb-10"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2 }}
        >
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight bg-gradient-to-r from-violet-300 via-cyan-300 to-amber-200 bg-clip-text text-transparent mb-2">
            Frame Capture
          </h1>
          <p className="text-slate-400 text-sm md:text-base">
            Paste a YouTube link, pick how many clear frames you want, and download a ZIP.
          </p>
        </motion.div>

        <motion.form
          onSubmit={handleSubmit}
          className="bg-slate-900/80 backdrop-blur-xl border border-slate-700/60 rounded-2xl p-6 md:p-8 shadow-2xl shadow-slate-950/50"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3, duration: 0.4 }}
        >
          <div className="space-y-5">
            <div>
              <label htmlFor="url" className="block text-sm font-medium text-slate-300 mb-2">
                YouTube URL
              </label>
              <input
                id="url"
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://www.youtube.com/watch?v=..."
                className="w-full px-4 py-3 rounded-xl bg-slate-800/80 border border-slate-600/60 text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500/60 focus:border-violet-500/60 transition"
                disabled={status === 'loading'}
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">
                Number of images: <span className="text-violet-400 font-semibold">{numImages}</span>
              </label>
              <input
                type="range"
                min={1}
                max={30}
                value={numImages}
                onChange={(e) => setNumImages(Number(e.target.value))}
                className="w-full h-2 rounded-full bg-slate-700 accent-violet-500 cursor-pointer"
                disabled={status === 'loading'}
              />
              <div className="flex justify-between text-xs text-slate-500 mt-1">
                <span>1</span>
                <span>30</span>
              </div>
            </div>

            <div className="space-y-3">
              <label className="flex items-center gap-3 cursor-pointer group">
                <input
                  type="checkbox"
                  checked={prioritizeFaces}
                  onChange={(e) => setPrioritizeFaces(e.target.checked)}
                  disabled={status === 'loading'}
                  className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-violet-500 focus:ring-violet-500/60"
                />
                <span className="text-sm text-slate-300 group-hover:text-slate-200">
                  Prioritize frames with clear faces (AI face-aware selection)
                </span>
              </label>
              <label className="flex items-center gap-3 cursor-pointer group">
                <input
                  type="checkbox"
                  checked={applyStyle}
                  onChange={(e) => setApplyStyle(e.target.checked)}
                  disabled={status === 'loading'}
                  className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-violet-500 focus:ring-violet-500/60"
                />
                <span className="text-sm text-slate-300 group-hover:text-slate-200">
                  Apply style: Minimalist illustration with textured paper / vintage parchment
                </span>
              </label>
              {applyStyle && (
                <div className="pl-7 space-y-2">
                  <label className="flex items-center gap-2 text-sm text-slate-400">
                    Style provider:
                  </label>
                  <div className="flex gap-4">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="styleProvider"
                        value="replicate"
                        checked={styleProvider === 'replicate'}
                        onChange={() => setStyleProvider('replicate')}
                        disabled={status === 'loading'}
                        className="border-slate-600 bg-slate-800 text-violet-500 focus:ring-violet-500/60"
                      />
                      <span className="text-sm text-slate-300">Replicate</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="styleProvider"
                        value="gemini"
                        checked={styleProvider === 'gemini'}
                        onChange={() => setStyleProvider('gemini')}
                        disabled={status === 'loading'}
                        className="border-slate-600 bg-slate-800 text-violet-500 focus:ring-violet-500/60"
                      />
                      <span className="text-sm text-slate-300">Gemini</span>
                    </label>
                  </div>
                  <p className="text-xs text-amber-400/90">
                    {styleProvider === 'replicate'
                      ? 'Requires REPLICATE_API_TOKEN in backend environment.'
                      : 'Requires GEMINI_API_KEY in backend environment.'}
                  </p>
                </div>
              )}
            </div>

            <motion.button
              type="submit"
              disabled={status === 'loading'}
              className="w-full py-3.5 rounded-xl font-semibold bg-gradient-to-r from-violet-600 to-cyan-600 text-white shadow-lg shadow-violet-500/25 hover:shadow-violet-500/40 focus:outline-none focus:ring-2 focus:ring-violet-500/60 disabled:opacity-70 disabled:cursor-not-allowed transition-all duration-300"
              whileHover={status !== 'loading' ? { scale: 1.02 } : {}}
              whileTap={status !== 'loading' ? { scale: 0.98 } : {}}
            >
              {status === 'loading' ? (
                <span className="inline-flex items-center justify-center gap-2">
                  <motion.span
                    className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full"
                    animate={{ rotate: 360 }}
                    transition={{ repeat: Infinity, duration: 0.8, ease: 'linear' }}
                  />
                  Capturing frames…
                </span>
              ) : (
                'Capture & download ZIP'
              )}
            </motion.button>

            {status === 'loading' && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex flex-col gap-2 px-4 py-3 rounded-xl bg-slate-800/60 border border-slate-600/50 text-sm text-slate-300"
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-2 w-2 rounded-full bg-cyan-400 animate-pulse" />
                  <span className="font-medium">
                    {progressMessage || 'Connecting…'}
                  </span>
                </div>
                <div className="text-xs text-slate-500 tabular-nums">
                  Elapsed: {Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, '0')}
                  {elapsed > 5 && (
                    <span className="ml-2 text-slate-400">
                      · Check backend terminal for live logs
                    </span>
                  )}
                </div>
              </motion.div>
            )}
          </div>
        </motion.form>

        <AnimatePresence mode="wait">
          {message && (
            <motion.div
              key={status}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              className={`mt-6 px-4 py-3 rounded-xl text-sm text-center ${
                status === 'error'
                  ? 'bg-red-500/15 text-red-300 border border-red-500/30'
                  : 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
              }`}
            >
              {message}
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      <motion.p
        className="relative z-10 mt-12 text-slate-500 text-xs"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.6 }}
      >
        Frames are chosen by sharpness (and optionally by clear faces). Enable style to convert to minimalist illustration.
      </motion.p>
    </div>
  )
}
