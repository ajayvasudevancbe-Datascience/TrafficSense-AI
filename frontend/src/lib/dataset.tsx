import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from './api'

export type DatasetT = {
  id: number
  name: string
  original_filename: string
  source: string
  rows: number
  columns: string[]
  mapping: Record<string, any>
  profile: Record<string, any>
  uploaded_at?: string
}

type Ctx = {
  datasets: DatasetT[]
  currentId: number | null
  current: DatasetT | null
  setCurrentId: (id: number) => void
  refresh: () => Promise<void>
  loading: boolean
}

const DatasetContext = createContext<Ctx>({
  datasets: [],
  currentId: null,
  current: null,
  setCurrentId: () => {},
  refresh: async () => {},
  loading: true,
})

const KEY = 'trafficsense.datasetId'

export function DatasetProvider({ children }: { children: ReactNode }) {
  const [datasets, setDatasets] = useState<DatasetT[]>([])
  const [currentId, setCurrentIdState] = useState<number | null>(() => {
    const saved = localStorage.getItem(KEY)
    return saved ? Number(saved) : null
  })
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      const res = await api.get<{ datasets: DatasetT[] }>('/api/datasets')
      setDatasets(res.datasets)
      setCurrentIdState((prev) => {
        if (prev && res.datasets.some((d) => d.id === prev)) return prev
        return res.datasets.length ? res.datasets[0].id : null
      })
    } catch {
      /* handled by pages */
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const setCurrentId = useCallback((id: number) => {
    setCurrentIdState(id)
    localStorage.setItem(KEY, String(id))
  }, [])

  const value = useMemo<Ctx>(() => {
    const current = datasets.find((d) => d.id === currentId) || null
    return { datasets, currentId, current, setCurrentId, refresh, loading }
  }, [datasets, currentId, refresh, loading, setCurrentId])

  return <DatasetContext.Provider value={value}>{children}</DatasetContext.Provider>
}

export function useDataset() {
  return useContext(DatasetContext)
}
