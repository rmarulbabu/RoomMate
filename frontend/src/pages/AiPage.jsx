import { useEffect, useRef, useState } from 'react'
import { Bot, Mic, Send, Sparkles, Square } from 'lucide-react'
import api from '../api/client'
import { PageHeader } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { errMsg } from '../utils/format'

const SUGGESTIONS = [
  'Indha month evlo selavu aachu?',
  'Yaaru innum pay pannala?',
  'Chicken ku evlo poachu?',
  'Balance evlo irukku?',
]

export default function AiPage() {
  const toast = useToast()
  const [messages, setMessages] = useState([
    { role: 'ai', text: 'Vanakkam! Naan RoomMate AI 🤖 Unga room selavu pathi edhu venaalum kelunga. Illa mic tap panni "Vegetables 150 rupees" nu sollunga, expense add panniduven!' },
  ])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const bottomRef = useRef(null)
  const recRef = useRef(null)

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, busy])

  const push = (role, text) => setMessages((m) => [...m, { role, text }])

  const ask = async (text) => {
    const q = (text ?? input).trim()
    if (!q || busy) return
    setInput(''); push('user', q); setBusy(true)
    try {
      const { data } = await api.post('/ai/chat', { message: q })
      push('ai', data.reply)
    } catch (err) {
      push('ai', errMsg(err, 'AI busy irukku, konjam neram kalichi try pannunga.'))
    } finally { setBusy(false) }
  }

  const voiceExpense = async (text) => {
    push('user', `🎤 ${text}`); setBusy(true)
    try {
      const { data } = await api.post('/ai/parse-expense', { text })
      const today = new Date().toISOString().slice(0, 10)
      await api.post('/expenses', { title: data.title, amount: data.amount, category: data.category, date: today })
      push('ai', `✅ Expense add panniten: ${data.title} — ₹${data.amount} (${data.category})`)
      toast.success('Expense added')
    } catch (err) {
      push('ai', errMsg(err, 'Puriyala. "Vegetables 150 rupees" maadhiri sollunga.'))
    } finally { setBusy(false) }
  }

  const toggleMic = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SR) { toast.error('Voice indha browser la support illa. Chrome use pannunga.'); return }
    if (listening) { recRef.current?.stop(); return }
    const rec = new SR()
    rec.lang = 'ta-IN'; rec.interimResults = false
    rec.onresult = (e) => { setListening(false); voiceExpense(e.results[0][0].transcript) }
    rec.onerror = () => { setListening(false); toast.error('Voice kekkala, marupadiyum try pannunga.') }
    rec.onend = () => setListening(false)
    recRef.current = rec; setListening(true); rec.start()
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] flex-col lg:h-[calc(100vh-4rem)]">
      <PageHeader title="AI Assistant" subtitle="Room selavu pathi kelunga, illa voice la expense add pannunga" />
      <div className="card flex flex-1 flex-col overflow-hidden">
        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {m.role === 'ai' && <span className="mr-2 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black text-amber-400"><Bot size={16} /></span>}
              <div className={`max-w-[82%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm leading-6 ${m.role === 'user' ? 'bg-navy-800 text-white' : 'bg-slate-100 text-navy-900'}`}>{m.text}</div>
            </div>
          ))}
          {busy && <p className="pl-10 text-sm text-slate-400">AI yosikkudhu…</p>}
          <div ref={bottomRef} />
        </div>
        <div className="flex flex-wrap gap-2 border-t border-slate-100 px-4 pt-3">
          {SUGGESTIONS.map((s) => (
            <button key={s} onClick={() => ask(s)} className="rounded-full border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:border-amber-400 hover:text-navy-900">
              <Sparkles size={12} className="mr-1 inline text-amber-500" />{s}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 p-4">
          <button onClick={toggleMic} aria-label="Voice expense"
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-white transition ${listening ? 'animate-pulse bg-red-500' : 'bg-amber-500 hover:bg-amber-600'}`}>
            {listening ? <Square size={18} /> : <Mic size={19} />}
          </button>
          <input value={input} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && ask()}
            placeholder={listening ? 'Pesunga… kekkudhu' : 'Kelunga… e.g. Indha month selavu evlo?'}
            className="input flex-1" />
          <button onClick={() => ask()} disabled={busy} className="btn-primary h-11 shrink-0"><Send size={17} /></button>
        </div>
      </div>
    </div>
  )
}
