import { useState, useEffect, useCallback, useRef } from 'react';
import { Masthead } from './components/Masthead';
import { CategoryNav } from './components/CategoryNav';
import { FeaturedHero } from './components/FeaturedHero';
import { BriefingForm } from './components/BriefingForm';
import { NewsSection } from './components/NewsSection';
import { PodcastPlayer } from './components/PodcastPlayer';
import { PipelineStatus } from './components/PipelineStatus';
import { episodeRequest, storyCards, hasProviderFailures } from './services/pipeline';
import { StatsStrip } from './components/StatsStrip';
import { getOptions, getHealth, fetchNews, generatePodcastAudio, ApiError } from './services/api';
import type { OptionsResponse } from './types/options';
import type { NewsRequest, NewsResponse, PipelineMeta } from './types/news';
import './App.css';

function getInitialTheme(): 'dark' | 'light' {
  const saved = localStorage.getItem('news_podcast_theme');
  if (saved === 'dark' || saved === 'light') {
    return saved;
  }
  if (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
    return 'light';
  }
  return 'dark';
}

function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>(getInitialTheme);
  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [loadingOptions, setLoadingOptions] = useState<boolean>(true);
  const [optionsError, setOptionsError] = useState<string | null>(null);
  const [apiConnected, setApiConnected] = useState<boolean | null>(null);

  // Briefing form & News state
  const [selectedCategory, setSelectedCategory] = useState<string>('General');
  const [showStudio, setShowStudio] = useState<boolean>(false);
  const [loadingNews, setLoadingNews] = useState<boolean>(false);
  const [newsError, setNewsError] = useState<string | null>(null);
  const [newsData, setNewsData] = useState<NewsResponse | null>(null);
  const [pipelineMeta,setPipelineMeta] = useState<PipelineMeta|null>(null);
  const [currentRequest, setCurrentRequest] = useState<NewsRequest | null>(null);

  // Podcast audio state
  const [loadingPodcast, setLoadingPodcast] = useState<boolean>(false);
  const [podcastError, setPodcastError] = useState<string | null>(null);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);

  const [mode,setMode] = useState<"conversation"|"narration">("conversation");
  const [targetMinutes,setTargetMinutes] = useState(5);
  const [previous,setPrevious] = useState<{audio:Blob;turns:{host:string;text:string}[]}[]>([]);
  const [turns,setTurns] = useState<{host:string;text:string}[]>([]);
  const [selectedAccent,setSelectedAccent] = useState('com');
  const newsController = useRef<AbortController|null>(null);
  const versionRef = useRef(0);
  const studioRef = useRef<HTMLDivElement>(null);
  const resultsRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<HTMLDivElement>(null);

  // Apply data-theme attribute and save to localStorage
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('news_podcast_theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  // Check backend health
  const checkHealthStatus = useCallback(async () => {
    try {
      return (await getHealth()).status === "healthy";
    } catch {
      return false;
    }
  }, []);

  // Fetch configuration options
  const applyOptions = useCallback((data: OptionsResponse) => {
    setOptions(data);setOptionsError(null);setLoadingOptions(false);
  }, []);
  const optionsFailed = useCallback((error: unknown) => {
    setOptionsError(error instanceof Error ? error.message : 'Failed to load options');setLoadingOptions(false);
  }, []);
  const loadOptions = () => getOptions().then(applyOptions,optionsFailed);
  useEffect(() => {
    let active=true;
    void checkHealthStatus().then(healthy=>{if(active)setApiConnected(healthy)});
    void getOptions().then(data=>{if(active)applyOptions(data)},error=>{if(active)optionsFailed(error)});
    return ()=>{active=false};
  }, [checkHealthStatus,applyOptions,optionsFailed]);

  // Open Briefing Studio
  const handleOpenStudio = () => {
    setShowStudio(true);
    setTimeout(() => {
      studioRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, 100);
  };

  // Select Category from Header Navigation
  const handleSelectCategory = async (category: string) => {
    setSelectedCategory(category);
    // Fetch news for this category automatically
    const request: NewsRequest = {
      ...currentRequest,
      categories: [category],
      country: 'IN',
      category: category,
      max_articles: currentRequest?.max_articles ?? 5,
      language: currentRequest?.language ?? 'en',
      strict_country: true,
      strict_category: true,
      auto_translate: currentRequest?.auto_translate ?? true,
    };
    handleFetchNews(request);
  };

  // Fetch News from Backend
  const handleFetchNews = async (request: NewsRequest, accent = selectedAccent, minutes = targetMinutes) => {
    request = {
      ...request,
      country:'IN',state:request.state ?? '',city_keyword:request.city_keyword ?? '',
      target_minutes: request.target_minutes ?? minutes,
      region_keywords: request.region_keywords ?? [],
      date_window: request.date_window ?? '48h',
      lookback_days: request.lookback_days ?? ({today:1,'24h':1,'48h':2,'72h':3,'7d':7,'14d':14,'30d':30})[request.date_window ?? '48h'],
      strict_country: true,
      strict_category: true,
    };
    newsController.current?.abort();
    const controller = new AbortController();
    newsController.current = controller;
    const version = ++versionRef.current;
    setSelectedAccent(accent);
    setTargetMinutes(request.target_minutes ?? minutes);
    setNewsData(null);
    setPipelineMeta(null);
    setPodcastError(null);
    setLoadingPodcast(false);
    setLoadingNews(true);
    setNewsError(null);
    setCurrentRequest(request);
    setSelectedCategory(request.category);
    setPrevious([]);
    setAudioBlob(null); // Reset existing audio when new news is fetched

    try {
      const result = await fetchNews(request, controller.signal);
      if (version !== versionRef.current) return;
      setNewsData(result);
      setPipelineMeta(result.pipeline_meta ?? null);
      const notices=result.pipeline_meta?.warnings ?? [];
      setNewsError(result.pipeline_meta && hasProviderFailures(result.pipeline_meta) && result.pipeline_meta.fill_summary.shortfall>0 ? notices.join(' ') : null);
      // Scroll to news results after brief pause
      setTimeout(() => {
        resultsRef.current?.scrollIntoView({ behavior: 'smooth' });
      }, 150);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to retrieve news from backend';
      if (version === versionRef.current) {
        const meta=err instanceof ApiError ? err.pipelineMeta ?? null : null;
        setNewsError(!meta || (hasProviderFailures(meta) && meta.fill_summary.shortfall>0) ? msg : null);
        setPipelineMeta(meta);
      }
    } finally {
      if (version === versionRef.current) setLoadingNews(false);
    }
  };

  // Generate Podcast Audio from Real Articles
  const handleGeneratePodcast = async () => {
    if (!newsData || !currentRequest) return;

    const version = versionRef.current;
    setLoadingPodcast(true);
    setPodcastError(null);

    const podcastReq = episodeRequest(newsData,currentRequest,selectedAccent,targetMinutes,mode);

    try {
      const episode = await generatePodcastAudio(podcastReq);
      if (version !== versionRef.current) return;
      if(audioBlob) setPrevious(items=>[...items,{audio:audioBlob,turns}]);
      setAudioBlob(episode.audio);
      setTurns(episode.turns);
      setTimeout(() => {
        playerRef.current?.scrollIntoView({ behavior: 'smooth' });
      }, 150);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to generate podcast audio';
      if (version === versionRef.current) setPodcastError(msg);
    } finally {
      if (version === versionRef.current) setLoadingPodcast(false);
    }
  };

  return (
    <div className="page-wrapper">
      {/* Newspaper Masthead */}
      <Masthead
        theme={theme}
        onToggleTheme={toggleTheme}
        apiConnected={apiConnected}
        onNavigateHome={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
      />

      {/* Horizontal News Category Navigation */}
      <CategoryNav
        categories={options?.categories || []}
        selectedCategory={selectedCategory}
        onSelectCategory={handleSelectCategory}
        onOpenBriefingStudio={handleOpenStudio}
      />

      {/* Main Editorial Hero Section with 3D Globe */}
      <FeaturedHero
        theme={theme}
        articles={newsData ? storyCards(newsData) : []}
        miniArticles={[]}
        selectedCategory={selectedCategory}
        onOpenBriefingStudio={handleOpenStudio}
      />

      {/* Live Configuration Statistics Strip */}
      <StatsStrip
        options={options}
        loading={loadingOptions}
        error={optionsError}
        onRetry={() => {setLoadingOptions(true);setOptionsError(null);void loadOptions();}}
      />

      {/* Briefing Studio / Preferences Form */}
      {(showStudio || !newsData) && (
        <div ref={studioRef}>
          <BriefingForm
            options={options}
            loading={loadingNews}
            onFetchNews={handleFetchNews}
            onClose={() => setShowStudio(false)}
          />
        </div>
      )}

      {/* Error Banner for News Retrieval */}
      {newsError && (
        <div className="app-error-banner" role="alert">
          <span className="error-icon">⚠️</span>
          <div className="error-details">
            <strong>News Retrieval Notice:</strong> {newsError}
          </div>
          {currentRequest && (
            <button
              type="button"
              className="error-retry-btn"
              onClick={() => handleFetchNews(currentRequest)}
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Error Banner for Podcast Generation */}
      {podcastError && (
        <div className="app-error-banner" role="alert">
          <span className="error-icon">⚠️</span>
          <div className="error-details">
            <strong>Podcast Audio Notice:</strong> {podcastError}
          </div>
          <button
            type="button"
            className="error-retry-btn"
            onClick={handleGeneratePodcast}
          >
            Retry Generation
          </button>
        </div>
      )}

      <PipelineStatus meta={pipelineMeta} onRetry={currentRequest&&!newsError?()=>handleFetchNews(currentRequest):undefined} />

      {/* News Results Section */}
      {newsData && (
        <div ref={resultsRef}>
          <label>Episode format <select value={mode} disabled={loadingPodcast} onChange={e=>setMode(e.target.value as typeof mode)}>
            <option value="conversation">AI conversation (local Ollama)</option><option value="narration">Article narration (length follows stories)</option>
          </select></label>
          <NewsSection
            newsData={newsData}
            loadingPodcast={loadingPodcast}
            onGeneratePodcast={handleGeneratePodcast}
          />
        </div>
      )}

      {/* Dedicated Podcast Audio Player & Included Stories */}
      {audioBlob && newsData && (
        <div ref={playerRef}>
          {previous.map((entry,index)=><span key={index}><button onClick={()=>{
            if(!audioBlob)return;
            setPrevious(items=>items.map((item,i)=>i===index?{audio:audioBlob,turns}:item));
            setAudioBlob(entry.audio);setTurns(entry.turns);
          }}>Listen to alternate version {index+1}</button><button onClick={()=>setPrevious(items=>items.filter((_,i)=>i!==index))}>Delete version {index+1}</button></span>)}
          <details><summary>Episode transcript</summary>{turns.map((turn,i) => <p key={i}><b>Host {turn.host}</b> {turn.text}</p>)}</details>
          <PodcastPlayer
            audioBlob={audioBlob}
            category={newsData.category}
            language={currentRequest?.language || 'en'}
            mainArticles={newsData.main_articles}
            miniArticles={newsData.mini_articles}
            onBackToNews={() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' })}
            onNewBriefing={handleOpenStudio}
          />
        </div>
      )}

      {/* Informative "How It Works" Section */}
      <section className="preview-section" aria-label="How News Podcast Works">
        <div className="preview-container">
          <div className="section-header">
            <span className="section-label">EDITORIAL WORKFLOW</span>
            <h2 className="section-title">From Global Reporting to Conversational Audio</h2>
            <p className="section-desc">
              How our data science and audio pipeline curates and synthesizes personalized briefings.
            </p>
          </div>

          <div className="steps-grid">
            <div className="step-card">
              <div className="step-num">01</div>
              <h3 className="step-title">Multi-Source Wire Retrieval</h3>
              <p className="step-text">
                Indian reporting retrieved across states and union territories through the shared provider pipeline.
              </p>
            </div>

            <div className="step-card">
              <div className="step-num">02</div>
              <h3 className="step-title">NLP Scoring & Deduplication</h3>
              <p className="step-text">
                Jaccard headline similarity and sentiment scoring rank the most critical reporting without repetitive duplicates.
              </p>
            </div>

            <div className="step-card">
              <div className="step-num">03</div>
              <h3 className="step-title">Dual-Host Audio Synthesis</h3>
              <p className="step-text">
                Conversational script generation with alternating narrator accents and multilingual gTTS translation.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Newspaper Footer */}
      <footer className="footer-container" role="contentinfo">
        <div className="footer-content">
          <div className="footer-brand">
            <span className="footer-icon">🎙️</span>
            <span>News Podcast</span>
            <span className="footer-divider">•</span>
            <span className="footer-tagline">The world, in your words.</span>
          </div>

          <div className="footer-meta">
            <span>FastAPI Backend (Port 8001)</span>
            <span className="footer-divider">•</span>
            <span>React + TypeScript + Three.js</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default App;
