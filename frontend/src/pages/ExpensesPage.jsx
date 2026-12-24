import { useCallback, useEffect, useState } from 'react'
import { ExternalLink, Loader2, Pencil, Plus, Receipt, Search, Trash2 } from 'lucide-react'
import api from '../api/client'
import { ConfirmDialog, EmptyState, ErrorState, Modal, MonthSelector, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { currentMonth, errMsg, fmtDate, inr, monthLabel, todayISO } from '../utils/format'

const SOURCES = ['Room Fund', 'Personal']
const blank = () => ({ title: '', amount: '', category: '', date: todayISO(), purchased_by: '', payment_source: 'Room Fund', description: '', bill_image_url: '' })

export default function ExpensesPage() {
  const toast = useToast()
  const [month, setMonth] = useState(currentMonth())
  const [search, setSearch] = useState(''); const [category, setCategory] = useState(''); const [memberId, setMemberId] = useState('')
  const [items, setItems] = useState([]); const [totals, setTotals] = useState({})
  const [categories, setCategories] = useState([]); const [members, setMembers] = useState([])
  const [loading, setLoading] = useState(true); const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false); const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(blank()); const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(null); const [deleteBusy, setDeleteBusy] = useState(false)

  useEffect(() => {
    api.get('/categories').then((r) => setCategories(r.data || [])).catch(() => {})
    api.get('/rooms/me').then((r) => setMembers(r.data?.members || [])).catch(() => {})
  }, [])

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const params = { month }
      if (search.trim()) params.search = search.trim()
      if (category) params.category = category
      if (memberId) params.member_id = memberId
      const { data } = await api.get('/expenses', { params })
      setItems(data.items || []); setTotals(data.totals || {})
    } catch (e) { setError(errMsg(e, 'Could not load expenses.')) }
    finally { setLoading(false) }
  }, [month, search, category, memberId])
  useEffect(() => { const t = setTimeout(load, search ? 350 : 0); return () => clearTimeout(t) }, [load, search])

  const openAdd = () => { setEditing(null); setForm({ ...blank(), category: categories[0]?.name || '' }); setModalOpen(true) }
  const openEdit = (x) => {
    setEditing(x)
    setForm({
      title: x.title || '', amount: x.amount ?? '', category: x.category || '', date: String(x.date || todayISO()).slice(0, 10),
      purchased_by: x.purchased_by ?? '', payment_source: x.payment_source || 'Room Fund',
      description: x.description || '', bill_image_url: x.bill_image_url || '',
    })
    setModalOpen(true)
  }
  const submit = async (e) => {
    e.preventDefault(); setSaving(true)
    const payload = {
      title: form.title.trim(), amount: Number(form.amount), category: form.category, date: form.date,
      payment_source: form.payment_source, description: form.description.trim() || null,
      bill_image_url: form.bill_image_url.trim() || null,
    }
    if (form.purchased_by) payload.purchased_by = isNaN(Number(form.purchased_by)) ? form.purchased_by : Number(form.purchased_by)
    try {
      if (editing) { await api.patch(`/expenses/${editing.id}`, payload); toast.success('Expense updated!') }
      else { await api.post('/expenses', payload); toast.success('Expense added!') }
      setModalOpen(false); load()
    } catch (err) { toast.error(errMsg(err)) } finally { setSaving(false) }
  }
  const doDelete = async () => {
    setDeleteBusy(true)
    try { await api.delete(`/expenses/${deleting.id}`); toast.success('Expense deleted.'); setDeleting(null); load() }
    catch (err) { toast.error(errMsg(err)) } finally { setDeleteBusy(false) }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const hasFilters = Boolean(search || category || memberId)

  return (
    <div>
      <PageHeader title="Expenses" subtitle={`Spending in ${monthLabel(month)}`}>
        <MonthSelector month={month} onChange={setMonth} />
        <button onClick={openAdd} className="btn-green"><Plus size={17} /> Add expense</button>
      </PageHeader>

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[['Today', totals.today], ['This week', totals.week], ['This month', totals.month], ['Filtered total', totals.filtered_total]].map(([label, v]) => (
          <div key={label} className="card px-4 py-3.5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
            <p className="mt-0.5 text-lg font-extrabold text-red-600">{inr(v)}</p>
          </div>
        ))}
      </div>

      <div className="card mb-5 flex flex-col gap-3 p-4 md:flex-row">
        <div className="relative flex-1">
          <Search size={17} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <input className="input !pl-10" placeholder="Search expenses…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <select className="input md:w-48" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {categories.map((c) => <option key={c.id ?? c.name} value={c.name}>{c.name}</option>)}
        </select>
        <select className="input md:w-48" value={memberId} onChange={(e) => setMemberId(e.target.value)}>
          <option value="">All members</option>
          {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
        </select>
        {hasFilters && <button onClick={() => { setSearch(''); setCategory(''); setMemberId('') }} className="btn-ghost">Clear</button>}
      </div>

      {loading ? <Spinner label="Loading expenses…" />
        : error ? <ErrorState message={error} onRetry={load} />
        : (
          <div className="card">
            {items.length === 0
              ? <EmptyState title={hasFilters ? 'No expenses match your filters' : 'No expenses this month'}
                  message={hasFilters ? 'Try a different search or clear the filters.' : 'Add your first grocery, rent or utility expense.'}
                  action={!hasFilters && <button onClick={openAdd} className="btn-green"><Plus size={16} /> Add expense</button>} />
              : (
                <ul className="divide-y divide-slate-50">
                  {items.map((x) => (
                    <li key={x.id} className="flex flex-wrap items-center gap-3 px-5 py-4 transition hover:bg-slate-50/70">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-red-50 text-red-500"><Receipt size={18} /></span>
                      <div className="min-w-0 flex-1">
                        <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-navy-900">
                          {x.title}
                          {x.category && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-600">{x.category}</span>}
                          {x.payment_source && <span className="rounded-full bg-navy-50 px-2 py-0.5 text-[11px] font-bold text-navy-700">{x.payment_source}</span>}
                        </p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          {fmtDate(x.date)}{x.purchased_by_name ? ` · by ${x.purchased_by_name}` : ''}{x.description ? ` · ${x.description}` : ''}
                        </p>
                        {x.bill_image_url && (
                          <a href={x.bill_image_url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline">
                            View bill <ExternalLink size={12} />
                          </a>
                        )}
                      </div>
                      <p className="text-base font-extrabold text-red-600">−{inr(x.amount)}</p>
                      <div className="flex items-center gap-1">
                        <button className="icon-btn" title="Edit" onClick={() => openEdit(x)}><Pencil size={16} /></button>
                        <button className="icon-btn hover:!bg-red-50 hover:!text-red-600" title="Delete" onClick={() => setDeleting(x)}><Trash2 size={16} /></button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
          </div>
        )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit expense' : 'Add expense'}>
        <form onSubmit={submit} className="space-y-4">
          <div><label className="label">Title</label><input required className="input" placeholder="e.g. Vegetables & milk" value={form.title} onChange={set('title')} /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label">Amount (₹)</label><input type="number" min="1" step="any" required className="input" placeholder="450" value={form.amount} onChange={set('amount')} /></div>
            <div><label className="label">Date</label><input type="date" required className="input" value={form.date} onChange={set('date')} /></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><label className="label">Category</label>
              {categories.length
                ? <select required className="input" value={form.category} onChange={set('category')}>
                    <option value="" disabled>Select…</option>
                    {categories.map((c) => <option key={c.id ?? c.name} value={c.name}>{c.name}</option>)}
                    {form.category && !categories.some((c) => c.name === form.category) && <option value={form.category}>{form.category}</option>}
                  </select>
                : <input required className="input" placeholder="Groceries" value={form.category} onChange={set('category')} />}</div>
            <div><label className="label">Purchased by</label>
              <select className="input" value={form.purchased_by} onChange={set('purchased_by')}>
                <option value="">Myself</option>
                {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
              </select></div>
          </div>
          <div><label className="label">Payment source</label>
            <div className="grid grid-cols-2 gap-2">
              {SOURCES.map((s) => (
                <button type="button" key={s} onClick={() => setForm({ ...form, payment_source: s })}
                  className={`rounded-xl border px-2 py-2.5 text-sm font-semibold transition ${form.payment_source === s ? 'border-navy-800 bg-navy-50 text-navy-800' : 'border-slate-200 text-slate-600 hover:border-slate-300'}`}>{s}</button>
              ))}
            </div></div>
          <div><label className="label">Description <span className="normal-case text-slate-400">(optional)</span></label>
            <textarea rows={2} className="input resize-none" placeholder="Any details…" value={form.description} onChange={set('description')} /></div>
          <div><label className="label">Bill image URL <span className="normal-case text-slate-400">(optional)</span></label>
            <input type="url" className="input" placeholder="https://…" value={form.bill_image_url} onChange={set('bill_image_url')} /></div>
          <div className="flex justify-end gap-2 pt-1">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-ghost">Cancel</button>
            <button disabled={saving} className="btn-primary">{saving && <Loader2 size={16} className="animate-spin" />} {editing ? 'Save changes' : 'Add expense'}</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={Boolean(deleting)} onClose={() => setDeleting(null)} onConfirm={doDelete} busy={deleteBusy}
        title="Delete expense?" message={`Delete “${deleting?.title}” (${inr(deleting?.amount)})? This cannot be undone.`} />
    </div>
  )
}
