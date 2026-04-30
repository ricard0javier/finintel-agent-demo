export type SearchPreset<TFilters> = {
  id: string;
  name: string;
  filters: TFilters;
  createdAt: string;
};

function safeParse<T>(raw: string | null, fallback: T): T {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export function loadPresets<TFilters>(key: string): Array<SearchPreset<TFilters>> {
  if (typeof window === "undefined") return [];
  return safeParse<Array<SearchPreset<TFilters>>>(window.localStorage.getItem(key), []);
}

export function savePreset<TFilters>(
  key: string,
  name: string,
  filters: TFilters,
): Array<SearchPreset<TFilters>> {
  const current = loadPresets<TFilters>(key);
  const next = [
    {
      id: crypto.randomUUID(),
      name: name.trim(),
      filters,
      createdAt: new Date().toISOString(),
    },
    ...current,
  ];
  window.localStorage.setItem(key, JSON.stringify(next.slice(0, 15)));
  return next.slice(0, 15);
}

export function deletePreset<TFilters>(key: string, id: string): Array<SearchPreset<TFilters>> {
  const current = loadPresets<TFilters>(key);
  const next = current.filter((preset) => preset.id !== id);
  window.localStorage.setItem(key, JSON.stringify(next));
  return next;
}
