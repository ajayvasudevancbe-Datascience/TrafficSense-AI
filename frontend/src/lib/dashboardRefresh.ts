const CHANNEL_NAME = 'trafficsense-dashboard-refresh'

export function notifyDashboardRefresh() {
  window.dispatchEvent(new Event(CHANNEL_NAME))
  if ('BroadcastChannel' in window) {
    const channel = new BroadcastChannel(CHANNEL_NAME)
    channel.postMessage('refresh')
    channel.close()
  }
}

export function subscribeDashboardRefresh(callback: () => void) {
  const onLocalRefresh = () => callback()
  window.addEventListener(CHANNEL_NAME, onLocalRefresh)

  const channel = 'BroadcastChannel' in window ? new BroadcastChannel(CHANNEL_NAME) : null
  channel?.addEventListener('message', onLocalRefresh)

  return () => {
    window.removeEventListener(CHANNEL_NAME, onLocalRefresh)
    channel?.removeEventListener('message', onLocalRefresh)
    channel?.close()
  }
}
