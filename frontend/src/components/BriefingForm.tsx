import React, { useState,useEffect } from 'react';
import {Icon} from './Icon';
import type { OptionsResponse } from '../types/options';
import type { NewsRequest } from '../types/news';
import './BriefingForm.css';

interface BriefingFormProps {
  onAudioSelectionChange?:(pending:boolean)=>void;
  options: OptionsResponse | null;
  loading: boolean;
  onFetchNews: (request: NewsRequest, accent: string, minutes: number) => void;
  onClose?: () => void;
  selectedState:string;onStateChange:(code:string)=>void;request:NewsRequest|null;
}

export const BriefingForm: React.FC<BriefingFormProps> = ({
  options,
  loading,
  onFetchNews,
  onClose,selectedState,onStateChange,request,onAudioSelectionChange,
}) => {
  const country = 'IN' as const;
  const [categories, setCategories] = useState<string[]>(['General']);
  const [window, setWindow] = useState<NonNullable<NewsRequest['date_window']>>('48h');
  const [minutes, setMinutes] = useState(5);
  const state=selectedState;
  const [cityKeyword,setCityKeyword] = useState('');
  const [query, setQuery] = useState<string>('');
  const [maxArticles, setMaxArticles] = useState<number>(5);
  const [language, setLanguage] = useState<NewsRequest['language']>('en');
  const [accent, setAccent] = useState<string>('com');
  const [autoTranslate, setAutoTranslate] = useState<boolean>(true);

  const [previousState,setPreviousState]=useState(state);
  const [previousRequest,setPreviousRequest]=useState(request);
  if(previousState!==state){setPreviousState(state);setCityKeyword('');}
  if(previousRequest!==request){
    setPreviousRequest(request);
    if(request){
    setCategories(request.categories?.length?request.categories:[request.category]);
    setWindow(request.date_window??'48h');setMinutes(request.target_minutes??5);
    setCityKeyword(request.city_keyword??'');setQuery(request.query??'');
    setMaxArticles(request.max_articles);setLanguage(request.language);setAutoTranslate(request.auto_translate??true);
    }
  }
  // Audio must use the submitted search, not an older snapshot behind edited controls.
  useEffect(()=>{
    const pending=Boolean(request&&(state!==(request.state??'')||cityKeyword.trim()!==(request.city_keyword??'').trim()||query.trim()!==(request.query??'').trim()||JSON.stringify(categories)!==JSON.stringify(request.categories?.length?request.categories:[request.category])||window!==(request.date_window??'48h')||language!==request.language||maxArticles!==request.max_articles||autoTranslate!==(request.auto_translate??true)));
    onAudioSelectionChange?.(pending);
  },[request,state,cityKeyword,query,categories,window,language,maxArticles,autoTranslate,onAudioSelectionChange]);
  // Form submission
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onFetchNews({
      country,
      state,city_keyword:cityKeyword.trim(),region_keywords:[],
      lookback_days:options?.date_windows.find(option=>option.code===window)?.days ?? 2,
      category: categories[0], categories, date_window: window,
      query: query.trim() || undefined,
      max_articles: maxArticles,
      target_minutes: minutes,
      language,
      strict_country: true,
      strict_category: true,
      auto_translate: autoTranslate,
    }, accent, minutes);
  };

  const location=options?.states_uts.find(entry=>entry.code===state)?.label??'All India';

  return (
    <section id="briefing-studio" className="briefing-form-section" aria-label="Personalized Briefing Studio">
      <div className="briefing-form-card">
        <div className="form-header">
          <div>
            <div className="form-kicker">YOUR BRIEFING, YOUR WAY</div>
            <h2 className="form-title">Make it personal.</h2>
            <p className="form-subtitle">
              Set the place, the stories and the way you want to listen.
            </p>
          </div>
          {onClose && (
            <button type="button" className="form-close-btn" onClick={onClose} aria-label="Close studio">
              <Icon name="close" size={16}/>
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="briefing-grid-form">
          {/* Row 1: Location & Category */}
          <div className="form-field">
            <label htmlFor="country-select" className="field-label">
              <span>News Location / Edition</span>
            </label>
            <div id="country-select" className="field-select">{options?.countries[0]?.name ?? 'India'}</div>
            <span className="field-hint">Indian news only</span><div className="country-focus"><Icon name="pin" size={20}/><span>{location}<small>Connected to your map selection</small></span></div>
          </div>

          <div className="form-field">
            <label htmlFor="category-select" className="field-label">
              <span>News Genre / Category</span>
            </label>
            <select
              id="category-select"
              className="field-select"
              multiple value={categories}
              onChange={(e) => {
                const selected = Array.from(e.target.selectedOptions, option => option.value);
                const allAdded = selected.includes('General') && !categories.includes('General');
                const topics = selected.filter(value => value !== 'General');
                setCategories(allAdded || !topics.length ? ['General'] : topics);
              }}
              disabled={loading}
            >
              {options?.categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === 'General' ? 'All Categories' : cat}
                </option>
              )) || <option value="General">General</option>}
            </select>
            <span className="field-hint">Hold Ctrl or Command to choose multiple topics.</span>
          </div>

          <div className="form-field">
            <label htmlFor="state-select" className="field-label">State / Union Territory</label>
            <select id="state-select" className="field-select" value={state} disabled={loading}
              onChange={event=>onStateChange(event.target.value)}>
              {options?.states_uts.map(entry=><option key={entry.code} value={entry.code}>{entry.label}</option>) ?? <option value="">All India</option>}
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="city-input" className="field-label">City / Topic focus (Optional)</label>
            <input id="city-input" className="field-input" value={cityKeyword} disabled={loading}
              maxLength={200} onChange={event=>setCityKeyword(event.target.value)} placeholder="Optional city or topic" />
          </div>

          <label className="form-field">Publication window
            <select className="field-select" value={window} onChange={e => setWindow(e.target.value as typeof window)}>
              {options?.date_windows.map(option=><option key={option.code} value={option.code}>{option.label}</option>) ?? <option value="48h">Last 48 hours</option>}
            </select>
          </label>
          <label className="form-field">Target episode length
            <select className="field-select" value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
              {[5,10,15,20,30].map(n => <option key={n} value={n}>{n} minutes</option>)}
            </select>
          </label>
          {/* Row 2: Search Topic & Story Count */}
          <div className="form-field">
            <label htmlFor="query-input" className="field-label">
              <span>Specific Topic or Keyword (Optional)</span>
            </label>
            <input
              id="query-input"
              type="text"
              className="field-input"
              placeholder="e.g. Artificial Intelligence, Renewable Energy, Markets"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              maxLength={200}
              disabled={loading}
            />
            <span className="field-hint">Add a topic, person or interest to focus your search.</span>
          </div>

          <div className="form-field">
            <label htmlFor="count-range" className="field-label">
              <span>Number of Stories: <strong>{maxArticles}</strong></span>
            </label>
            <div className="range-container">
              <input
                id="count-range"
                type="range"
                min={1}
                max={50}
                step={1}
                className="field-range"
                value={maxArticles}
                onChange={(e) => setMaxArticles(Number(e.target.value))}
                disabled={loading}
              />
              <div className="duration-indicator">
                <span>{minutes} min target</span>
              </div>
            </div>
            <span className="field-hint">Stories are selected automatically. Broader matches are labelled.</span>
          </div>

          {/* Row 3: Output Language & Narrator Accent */}
          <div className="form-field">
            <label htmlFor="lang-select" className="field-label">
              <span>Narration Language</span>
            </label>
            <select
              id="lang-select"
              className="field-select"
              value={language}
              onChange={(e) => setLanguage(e.target.value as NewsRequest["language"])}
              disabled={loading}
            >
              {options?.languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              )) || <option value="en">English</option>}
            </select>
            <span className="field-hint">Article language preference. Audio voice availability varies.</span>
          </div>

          <div className="form-field">
            <label htmlFor="accent-select" className="field-label">
              <span>Voice Accent (English)</span>
            </label>
            <select
              id="accent-select"
              className="field-select"
              value={accent}
              onChange={(e) => setAccent(e.target.value)}
              disabled={loading || language !== 'en'}
            >
              {options?.accents.map((a) => (
                <option key={a.tld} value={a.tld}>
                  {a.label}
                </option>
              )) || <option value="com">United States (English)</option>}
            </select>
            <span className="field-hint">Both hosts use the selected accent when available.</span>
          </div>

          {/* Translation Option */}
          <div className="translation-option">
            <label>
              <input
                type="checkbox"
                checked={autoTranslate}
                onChange={(e) => setAutoTranslate(e.target.checked)}
                disabled={loading}
              />
              <span>Translate article previews into the selected language</span>
            </label>
          </div>

          {/* Form Actions */}
          <div className="form-actions-full">
            <span className="form-summary"><Icon name="layers" size={15}/>{maxArticles} stories / {minutes} min target / {location}</span>
            <button
              type="submit"
              className="form-submit-btn"
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="btn-spinner"></span>
                  <span>Finding your stories...</span>
                </>
              ) : (
                <>
                  <span>Find my stories</span>
                  <Icon name="arrow" size={18}/>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </section>
  );
};
