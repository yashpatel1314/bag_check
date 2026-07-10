import { useCallback, useEffect, useState } from 'react'
import { api, type BagSummary } from './api'
import BagListPage from './components/BagListPage'
import BagDashboard from './components/BagDashboard'
import TestReports from './components/TestReports'

type View = { tab: 'bags'; bagId: string | null } | { tab: 'reports' }

export default function App() {
  const [view, setView] = useState<View>({ tab: 'bags', bagId: null })
  const [bags, setBags] = useState<BagSummary[]>([])
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(() => {
    api
      .listBags()
      .then(setBags)
      .catch((e: Error) => setError(e.message))
  }, [])

  useEffect(refresh, [refresh])

  return (
    <>
      <header className="topbar">
        <div className="brand">
          bag<span>_check</span>
        </div>
        <nav>
          <button
            className={view.tab === 'bags' ? 'active' : ''}
            onClick={() => setView({ tab: 'bags', bagId: null })}
          >
            Bags
          </button>
          <button
            className={view.tab === 'reports' ? 'active' : ''}
            onClick={() => setView({ tab: 'reports' })}
          >
            Test reports
          </button>
        </nav>
      </header>
      <main className="page">
        {error && (
          <div className="error-banner">
            <span>{error}</span>
            <button onClick={() => setError(null)}>dismiss</button>
          </div>
        )}
        {view.tab === 'reports' ? (
          <TestReports
            onOpenBag={(bagId) => setView({ tab: 'bags', bagId })}
            onError={setError}
          />
        ) : view.bagId ? (
          <BagDashboard
            bagId={view.bagId}
            onBack={() => {
              refresh()
              setView({ tab: 'bags', bagId: null })
            }}
            onError={setError}
          />
        ) : (
          <BagListPage
            bags={bags}
            onOpen={(bagId) => setView({ tab: 'bags', bagId })}
            onChanged={refresh}
            onError={setError}
          />
        )}
      </main>
    </>
  )
}
