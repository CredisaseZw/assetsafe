import React, { useEffect, useRef, useState } from 'react';
import { useAutocomplete } from '@/hooks/useAutocomplete';
import { searchOptionKey, type SearchOption } from '@/lib/searchResults';
import { cn } from '@/lib/utils';
import {
  formControlClassName,
  formErrorClassName,
  formFieldWrapperClassName,
  formLabelClassName,
} from '@/lib/formFieldStyles';

interface Props {
  label?: string;
  placeholder?: string;
  error?: string;
  required?: boolean;
  value?: number | string;
  displayLabel?: string;
  queryKey?: string;
  minChars?: number;
  onChange?: (v: number) => void;
  onBlur?: () => void;
  fetchFn: (q: string) => Promise<SearchOption[]>;
  /**
   * Optional second search fired on Enter or blur (e.g. external national ID /
   * passport lookup). Live typing continues to use fetchFn only.
   */
  commitFetchFn?: (q: string) => Promise<SearchOption[]>;
  onCreateNew?: (query: string) => void;
  createLabel?: string;
  resolveSelection?: (item: SearchOption) => Promise<number>;
  /** Text shown in the input after selection (defaults to item.name). */
  selectionDisplay?: (item: SearchOption) => string;
  /** Parent data still loading (e.g. client users for Data Source). */
  externalLoading?: boolean;
  loadingLabel?: string;
}

export function AutocompleteInput({
  label,
  placeholder,
  error,
  required,
  value,
  displayLabel,
  queryKey = 'autocomplete',
  minChars = 2,
  onChange,
  onBlur,
  fetchFn,
  commitFetchFn,
  onCreateNew,
  createLabel = 'Create',
  resolveSelection,
  selectionDisplay,
  externalLoading = false,
  loadingLabel = 'Fetching...',
}: Props) {
  const [query, setQuery] = useState(displayLabel ?? '');
  const [showList, setShowList] = useState(false);
  const [selecting, setSelecting] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [commitItems, setCommitItems] = useState<SearchOption[] | null>(null);
  const [commitError, setCommitError] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const lastCommitQuery = useRef<string>('');

  useEffect(() => {
    if (displayLabel !== undefined) {
      setQuery(displayLabel);
    }
  }, [displayLabel]);

  const {
    data: liveItems = [],
    isFetching,
    isError,
    enabled: searchEnabled,
  } = useAutocomplete<SearchOption>(queryKey, query, fetchFn, {
    debounceMs: 300,
    minChars,
  });

  useEffect(() => {
    function onDoc(e: MouseEvent) {
      if (!containerRef.current?.contains(e.target as Node)) {
        setShowList(false);
      }
    }
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, []);

  const trimmed = query.trim();
  const items = commitItems ?? liveItems;
  const showPanel = showList && trimmed.length > 0;
  const isBusy = isFetching || selecting || committing || externalLoading;
  const isEmptyState =
    searchEnabled && !isBusy && !isError && !commitError && items.length === 0;

  const runCommitLookup = async (opts?: { fromBlur?: boolean }) => {
    if (!commitFetchFn) return;
    const term = query.trim();
    if (term.length < minChars) return;
    if (committing) return;
    if (lastCommitQuery.current === term && commitItems !== null) return;
    // Already bound to a selection showing that label — skip remote re-lookup.
    if (
      value &&
      displayLabel &&
      term === String(displayLabel).trim()
    ) {
      return;
    }

    setCommitting(true);
    setCommitError(false);
    if (!opts?.fromBlur) {
      setShowList(true);
    }
    try {
      const results = await commitFetchFn(term);
      lastCommitQuery.current = term;
      setCommitItems(results);
      if (results.length > 0) {
        setShowList(true);
      }
    } catch {
      setCommitError(true);
      setCommitItems([]);
      if (!opts?.fromBlur) {
        setShowList(true);
      }
    } finally {
      setCommitting(false);
    }
  };

  const handleSelect = async (item: SearchOption) => {
    setSelecting(true);
    try {
      const resolvedId = resolveSelection
        ? await resolveSelection(item)
        : item.id;
      if (resolvedId == null) {
        throw new Error('Invalid selection');
      }
      setQuery(selectionDisplay ? selectionDisplay(item) : item.name);
      setShowList(false);
      setCommitItems(null);
      onChange?.(resolvedId);
    } finally {
      setSelecting(false);
    }
  };

  return (
    <div className={formFieldWrapperClassName} ref={containerRef}>
      {label ? (
        <label className={formLabelClassName}>
          {label}
          {required ? <span className="text-red-500 ml-0.5">*</span> : null}
        </label>
      ) : null}

      <div className="relative">
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setShowList(true);
            setCommitItems(null);
            lastCommitQuery.current = '';
            setCommitError(false);
            if (!e.target.value.trim() && value) {
              onChange?.(0);
            }
          }}
          onFocus={() => setShowList(true)}
          onBlur={() => {
            onBlur?.();
            if (commitFetchFn) {
              // Suggestion buttons use mousedown preventDefault so blur only
              // fires when focus leaves without selecting a row.
              void runCommitLookup({ fromBlur: true });
            }
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && commitFetchFn) {
              e.preventDefault();
              void runCommitLookup();
            }
          }}
          placeholder={placeholder}
          autoComplete="off"
          className={formControlClassName({ error: Boolean(error) })}
        />

        {showPanel ? (
          <div
            className={cn(
              'absolute left-0 top-full z-[60] mt-1 overflow-hidden rounded border border-slate-300 bg-white shadow-md',
              isEmptyState
                ? 'w-max min-w-full max-w-[17rem]'
                : 'max-h-48 w-full overflow-auto',
            )}
          >
          {!searchEnabled ? (
            <div className="p-2 text-sm text-slate-500">
              Type at least {minChars} characters to search
            </div>
          ) : isBusy ? (
            <div className="p-2 text-sm text-slate-500">
              {selecting
                ? 'Loading...'
                : committing
                  ? 'Looking up...'
                  : externalLoading
                    ? loadingLabel
                    : 'Searching...'}
            </div>
          ) : isError || commitError ? (
            <div className="p-2 text-sm text-red-500">
              Search failed. Please try again.
            </div>
          ) : items.length > 0 ? (
            items.map((item) => (
              <button
                key={searchOptionKey(item)}
                type="button"
                className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-100"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => void handleSelect(item)}
              >
                <div className="font-medium">{item.name}</div>
                {item.subtitle ? (
                  <div className="text-xs text-slate-400">{item.subtitle}</div>
                ) : null}
              </button>
            ))
          ) : (
            <div className="px-3 py-3">
              <p className="text-sm text-slate-600">No results found</p>
              {onCreateNew ? (
                <button
                  type="button"
                  className="mt-2.5 w-full rounded bg-[#0f7d8e] px-3 py-2 text-xs font-semibold text-white hover:bg-[#0d6e7e]"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    setShowList(false);
                    onCreateNew(trimmed);
                  }}
                >
                  {createLabel}
                </button>
              ) : null}
            </div>
          )}
        </div>
      ) : null}
      </div>

      {error ? <p className={formErrorClassName}>{error}</p> : null}
    </div>
  );
}

export default AutocompleteInput;
