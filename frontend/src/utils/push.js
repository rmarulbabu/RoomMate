import api from '../api/client'

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const raw = atob(base64)
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)))
}

export async function enablePush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
    throw new Error('Indha browser la notification support illa. Chrome la install panni try pannunga.')
  }
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') throw new Error('Notification permission allow pannunga.')
  const reg = await navigator.serviceWorker.ready
  const { data } = await api.get('/push/public-key')
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(data.public_key),
  })
  await api.post('/push/subscribe', sub.toJSON())
  return true
}

export async function autoSubscribeIfGranted() {
  try {
    if ('Notification' in window && Notification.permission === 'granted') await enablePush()
  } catch { /* silent */ }
}
