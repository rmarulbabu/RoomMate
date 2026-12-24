import { useCallback, useEffect, useState } from 'react'
import { Loader2, Pencil, Plus, Trash2, Wallet } from 'lucide-react'
import api from '../api/client'
import { Avatar, ConfirmDialog, EmptyState, ErrorState, Modal, MonthSelector, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { currentMonth, errMsg, fmtDate, inr, monthLabel, todayISO } from '../utils/format'

const METHODS = ['Cash', 'UPI', 'Bank Transfer']
const blank = () => ({ member_user_id: '', amount: '', date: todayISO(), method: 'UPI', reference: '', notes: '' })

export default function ContributionsPage() {
  const toast = useToast()
  const [month, setMonth] = useState(currentMonth())
  const [items, setItems] = useState([]); const [members, setMembers] = useState([])
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false); const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(blank()); const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(null); const [deleteBusy, setDeleteBusy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const [c, r] = await Promise.all([
        api.get('/contributions', { params: { month } }),
        api.get('/rooms/me').catch(() => ({ data: { members: [] } })),
      ])
      setItems(Array.isArray(c.data) ? c.data : c.data?.items || [])
      setMembers(r.data?.members || [])
    } catch (e) { setError(errMsg(e, 'Could not load contributions.')) }
    finally { setLoading(false) }
  }, [month])
  useEffect(() => { load() }, [load])

  const openAdd = () => { setEditing(null); setForm(blank()); setModalOpen(true) }
  const openEdit = (c) => {
    setEditing(c)
    setForm({ member_user_id: c.member_user_id ?? '', amount: c.amount ?? '', date: String(c.date || todayISO()).slice(0, 10), method: c.method || 'UPI', reference: c.reference || '', notes: c.notes || '' })
    setModalOpen(true)
  }
  const submit = async (e) => {
    e.preventDefault(); setSaving(true)
    const payload = {
      amount: Number(form.amount), date: form.date, method: form.method,
      reference: form.reference.trim() || null, notes: form.notes.trim() || null,
    }
    if (form.member_user_id) payload.member_user_id = isNaN(Number(form.member_user_id)) ? form.member_user_id : Number(form.member_user_id)
    try {
      if (editing) { await api.patch(`/contributions/${editing.id}`, payload); toast.success('Contribution updated!') }
      else { await api.post('/contributions', payload); toast.success('Contribution recorded!') }
      setModalOpen(false); load()
    } catch (err) { toast.error(errMsg(err)) } finally { setSaving(false) }
  }
  const doDelete = async () => {
    setDeleteBusy(true)
    try { await api.delete(`/contributions/${deleting.id}`); toast.success('Contribution deleted.'); setDeleting(null); load() }
    catch (err) { toast.error(errMsg(err)) } finally { setDeleteBusy(false) }
  }
  const total = items.reduce((s, c) => s + (Number(c.amount) || 0), 0)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  return (
    <div>
      <PageHeader title="Contributions" subtitle={`Money collected in ${monthLabel(month)}`}>
        <MonthSelector month={month} onChange={setMonth} />
        <button onClick={openAdd} className="btn-green"><Plus size={17} /> Add contribution</button>
      </PageHeader>

      {loading ? <Spinner label="Loading contributions…" />
        : error ? <ErrorState message={error} onRetry={load} />
        : (
        <>
          <div className="card mb-6 flex items-center gap-4 p-5">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700"><Wallet size={20} /></span>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Total collected · {monthLabel(month)}</p>
              <p className="text-2xl font-extrabold text-brand-700">{inr(total)}</p>
            </div>
            <p className="ml-auto text-sm text-slate-500">{items.length} payment{items.length === 1 ? '' : 's'}</p>
          </div>

          <div className="card">
            {items.length === 0
              ? <EmptyState title="No contributions this month" message="Record the first payment when a member pays their share."
                  action={<button onClick={openAdd} className="btn-green"><Plus size={16} /> Add contribution</button>} />
              : (
                <ul className="divide-y divide-slate-50">
                  {items.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-4 transition hover:bg-slate-50/70">
                      <Avatar name={c.member_name} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-navy-900">{c.member_name || 'Member'}</p>
                        <p className="truncate text-xs text-slate-500">
                          {fmtDate(c.date)} · {c.method || '—'}{c.reference ? ` · Ref: ${c.reference}` : ''}{c.notes ? ` · ${c.notes}` : ''}
                        </p>
                      </div>
                      <p className="text-base font-extrabold text-brand-700">+{inr(c.amount)}</p>
                      <div className="flex items-center gap-1">
                        <button className="icon-btn" title="Edit" onClick={() => openEdit(c)}><Pencil size={16} /></button>
                        <button className="icon-btn hover:!bg-red-50 hover:!text-red-600" title="Delete" onClick={() => setDeleting(c)}><Trash2 size={16} /></button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
          </div>
        </>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit contribution' : 'Add contribution'}>
        <form onSubmit={submit} className="space-y-4">
          <div><label className="label">Member</label>
            <select className="input" value={form.member_user_id} onChange={set('member_user_id')}>
              <option value="">Myself</option>
              {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
            </select></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label">Amount (₹)</label><input type="number" min="1" step="any" required className="input" placeholder="3000" value={form.amount} onChange={set('amount')} /></div>
            <div><label className="label">Date</label><input type="date" required className="input" value={form.date} onChange={set('date')} /></div>
          </div>
          <div><label className="label">Method</label>
            <div className="grid grid-cols-3 gap-2">
              {METHODS.map((m) => (
                <button type="button" key={m} onClick={() => setForm({ ...form, method: m })}
                  className={`rounded-xl border px-2 py-2.5 text-sm font-semibold transition ${form.method === m ? 'border-brand-600 bg-brand-50 text-brand-700' : 'border-slate-200 text-slate-600 hover:border-slate-300'}`}>{m}</button>
              ))}
            </div></div>
          <div><label className="label">Reference <span className="normal-case text-slate-400">(UPI / txn id, optional)</span></label>
            <input className="input" placeholder="e.g. UPI123456789" value={form.reference} onChange={set('reference')} /></div>
          <div><label className="label">Notes <span className="normal-case text-slate-400">(optional)</span></label>
            <input className="input" placeholder="e.g. Full month payment" value={form.notes} onChange={set('notes')} /></div>
          <div className="flex justify-end gap-2 pt-1">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-ghost">Cancel</button>
            <button disabled={saving} className="btn-green">{saving && <Loader2 size={16} className="animate-spin" />} {editing ? 'Save changes' : 'Record payment'}</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={Boolean(deleting)} onClose={() => setDeleting(null)} onConfirm={doDelete} busy={deleteBusy}
        title="Delete contribution?" message={`Delete ${inr(deleting?.amount)} from ${deleting?.member_name || 'this member'}? This cannot be undone.`} />
    </div>
  )
}
