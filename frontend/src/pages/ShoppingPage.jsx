import { useCallback, useEffect, useState } from 'react'
import { Check, Plus, RotateCcw, ShoppingCart, Trash2 } from 'lucide-react'
import api from '../api/client'
import { EmptyState, ErrorState, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { errMsg, inr } from '../utils/format'

export default function ShoppingPage() {
  const toast = useToast()
  const [items, setItems] = useState([])
  const [pendingTotal, setPendingTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ item: '', quantity: '', estimated_price: '' })
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const { data } = await api.get('/shopping')
      setItems(data.items || [])
      setPendingTotal(data.pending_estimated_total || 0)
    } catch (e) { setError(errMsg(e, 'Could not load shopping list.')) }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const add = async (e) => {
    e.preventDefault()
    if (!form.item.trim() || saving) return
    setSaving(true)
    try {
      await api.post('/shopping', {
        item: form.item.trim(),
        quantity: form.quantity.trim() || null,
        estimated_price: form.estimated_price === '' ? null : Number(form.estimated_price),
      })
      setForm({ item: '', quantity: '', estimated_price: '' })
      toast.success('Item added')
      load()
    } catch (err) { toast.error(errMsg(err)) }
    finally { setSaving(false) }
  }

  const toggle = async (it) => {
    try {
      await api.patch(`/shopping/${it.id}`, { status: it.status === 'bought' ? 'pending' : 'bought' })
      load()
    } catch (err) { toast.error(errMsg(err)) }
  }

  const remove = async (it) => {
    try { await api.delete(`/shopping/${it.id}`); load() }
    catch (err) { toast.error(errMsg(err)) }
  }

  const pending = items.filter((i) => i.status !== 'bought')
  const bought = items.filter((i) => i.status === 'bought')

  const row = (it) => (
    <li key={it.id} className="flex items-center gap-3 px-5 py-3.5">
      <button onClick={() => toggle(it)} aria-label={it.status === 'bought' ? 'Mark pending' : 'Mark bought'}
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border transition ${it.status === 'bought' ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-300 text-transparent hover:border-brand-500'}`}>
        <Check size={16} />
      </button>
      <div className="min-w-0 flex-1">
        <p className={`truncate text-sm font-semibold ${it.status === 'bought' ? 'text-slate-400 line-through' : 'text-navy-900'}`}>
          {it.item}{it.quantity ? <span className="font-normal text-slate-500"> · {it.quantity}</span> : null}
        </p>
        <p className="text-xs text-slate-400">
          Added by {it.added_by_name || '—'}{it.bought_by_name ? ` · Bought by ${it.bought_by_name}` : ''}
        </p>
      </div>
      {it.estimated_price != null && <span className="text-sm font-bold text-navy-900">{inr(it.estimated_price)}</span>}
      {it.status === 'bought' && (
        <button onClick={() => toggle(it)} className="icon-btn" aria-label="Move back to pending"><RotateCcw size={16} /></button>
      )}
      <button onClick={() => remove(it)} className="icon-btn !text-red-500" aria-label="Delete item"><Trash2 size={16} /></button>
    </li>
  )

  return (
    <div>
      <PageHeader title="Shopping List" subtitle="Naalaiku vaanga vendiyadhu — ellarum paakkalam, vaangina tick pannunga" />
      <form onSubmit={add} className="card mb-5 grid gap-3 p-5 sm:grid-cols-[1fr_140px_150px_auto]">
        <input className="input" placeholder="Item (e.g. Tomato)" value={form.item} required maxLength={200}
          onChange={(e) => setForm({ ...form, item: e.target.value })} />
        <input className="input" placeholder="Qty (e.g. 2 kg)" value={form.quantity} maxLength={60}
          onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
        <input className="input" type="number" min="0" step="0.01" placeholder="Est. price ₹" value={form.estimated_price}
          onChange={(e) => setForm({ ...form, estimated_price: e.target.value })} />
        <button type="submit" disabled={saving} className="btn-primary"><Plus size={17} /> Add</button>
      </form>

      {loading ? <Spinner label="Loading shopping list…" />
        : error ? <ErrorState message={error} onRetry={load} />
        : !items.length ? (
          <div className="card"><EmptyState title="List empty" message="Add groceries above — roommates ellarum paathu vaanguvaanga." /></div>
        ) : (
          <div className="space-y-5">
            <section className="card">
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
                <h2 className="flex items-center gap-2 font-bold text-navy-900"><ShoppingCart size={18} /> To buy ({pending.length})</h2>
                {pendingTotal > 0 && <span className="text-sm text-slate-500">Estimated total <b className="text-navy-900">{inr(pendingTotal)}</b></span>}
              </div>
              {pending.length
                ? <ul className="divide-y divide-slate-50">{pending.map(row)}</ul>
                : <p className="px-5 py-6 text-sm text-slate-400">Ellame vaangiyachu 🎉</p>}
            </section>
            {bought.length > 0 && (
              <section className="card">
                <h2 className="border-b border-slate-100 px-5 py-4 font-bold text-navy-900">Bought ({bought.length})</h2>
                <ul className="divide-y divide-slate-50">{bought.map(row)}</ul>
              </section>
            )}
          </div>
        )}
    </div>
  )
}
