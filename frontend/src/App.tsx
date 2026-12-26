import { useState, useEffect, useCallback, useRef } from 'react';
import { LandingPage } from './components/LandingPage';
import { Masthead } from './components/Masthead';
import { CategoryNav } from './components/CategoryNav';
import { FeaturedHero } from './components/FeaturedHero';
import { BriefingForm } from './components/BriefingForm';
import { NewsSection } from './components/NewsSection';
import { PodcastPlayer } from './components/PodcastPlayer';
import { PipelineStatus } from './components/PipelineStatus';
import { episodeRequest, storyCards, hasProviderFailures } from './services/pipeline';
import { StatsStrip } from './components/StatsStrip';
import { getOptions, getHealth, fetchNews, generatePodcastAudio, getSpeechCapabilities, ApiError } from './services/api';
import type { OptionsResponse } from './types/options';
import type { NewsRequest, NewsResponse, PipelineMeta, EpisodeProgress, EpisodeResult, EpisodeTurn, SpeechCapabilities } from './types/news';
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
  const [studioPage,setStudioPage]=useState(()=>Boolean(window.location.hash && window.location.hash!=='#home'));
  useEffect(()=>{
    const sync=()=>setStudioPage(Boolean(window.location.hash&&window.location.hash!=='#home'));
    window.addEventListener('hashchange',sync);
    return ()=>window.removeEventListener('hashchange',sync);
  },[]);
  const enterStudio=()=>{window.location.hash='studio';setStudioPage(true);window.scrollTo({top:0,behavior:'instant'});};
  const enterIntroduction=()=>{window.location.hash='';setStudioPage(false);window.scrollTo({top:0,behavior:'instant'});};
  const [theme, setTheme] = useState<'dark' | 'light'>(getInitialTheme);
  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [loadingOptions, setLoadingOptions] = useState<boolean>(true);
  const [optionsError, setOptionsError] = useState<string | null>(null);
  const [apiConnected, setApiConnected] = useState<boolean | null>(null);

  // Briefing form & News state
  const [selectedCategory, setSelectedCategory] = useState<string>('General');
  const [showStudio, setShowStudio] = useState<boolean>(false);
  const [selectedState,setSelectedState] = useState('');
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
  const [previous,setPrevious] = useState<EpisodeResult[]>([]);
  const [turns,setTurns] = useState<EpisodeTurn[]>([]);
  const [episodeInfo,setEpisodeInfo] = useState<EpisodeResult|null>(null);
  const [episodeProgress,setEpisodeProgress] = useState<EpisodeProgress|null>(null);
  const [spokenTime,setSpokenTime] = useState(0);
  const retryJob = useRef<string|undefined>(undefined);
  const episodeController=useRef<AbortController|null>(null);
  useEffect(()=>()=>episodeController.current?.abort(),[]);
  const [speech,setSpeech] = useState<SpeechCapabilities|null>(null);
  const [speechError,setSpeechError] = useState('');
  useEffect(()=>{
    let current=true;
    getSpeechCapabilities().then(value=>{if(current)setSpeech(value)}).catch(()=>{if(current)setSpeechError('Speech readiness could not be checked. Generation will report any unavailable voices.');});
    return ()=>{current=false};
  },[]);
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
      state:selectedState,
      city_keyword:selectedState===currentRequest?.state?currentRequest?.city_keyword??'':'',
      region_keywords:selectedState===currentRequest?.state?currentRequest?.region_keywords??[]:[],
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
    episodeController.current?.abort();
    setSelectedState(request.state??'');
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
    setEpisodeInfo(null);setEpisodeProgress(null);setTurns([]);retryJob.current=undefined;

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
    setEpisodeProgress({job_id:"",state:"running",stage:"preparing",message:"Preparing the selected news conversation"});

    episodeController.current=new AbortController();
    const podcastReq = episodeRequest(newsData,currentRequest,selectedAccent,targetMinutes,mode);

    try {
      const episode = await generatePodcastAudio(podcastReq,status=>{
        if(version===versionRef.current)setEpisodeProgress(status);
      },retryJob.current,episodeController.current.signal);
      if (version !== versionRef.current) return;
      if(episodeInfo) setPrevious(items=>[...items,episodeInfo]);
      setAudioBlob(episode.audio);
      setTurns(episode.turns);
      setEpisodeInfo(episode);setSpokenTime(0);retryJob.current=undefined;
      setTimeout(() => {
        playerRef.current?.scrollIntoView({ behavior: 'smooth' });
      }, 150);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to generate podcast audio';
      if (version === versionRef.current) {
        setPodcastError(msg);retryJob.current=err instanceof ApiError?err.jobId:undefined;
      }
    } finally {
      if (version === versionRef.current) setLoadingPodcast(false);
    }
  };

  return (
    <>
    <LandingPage hidden={studioPage} theme={theme} onToggleTheme={toggleTheme} onEnter={enterStudio} />
    <div className="page-wrapper" hidden={!studioPage} aria-label="Dispatch briefing studio">
      {/* Newspaper Masthead */}
      <Masthead
        theme={theme}
        onToggleTheme={toggleTheme}
        apiConnected={apiConnected}
        onNavigateHome={enterIntroduction}
        onOpenBriefingStudio={handleOpenStudio}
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
        states={options?.states_uts??[]}
        selectedState={selectedState}
        onSelectState={code=>{if(options?.states_uts.some(entry=>entry.code===code)){setSelectedState(code);if(newsData)setShowStudio(true)}}}
        loading={loadingNews}
      />

      {/* Live Configuration Statistics Strip */}
      <StatsStrip
        options={options}
        loading={loadingOptions}
        error={optionsError}
        onRetry={() => {setLoadingOptions(true);setOptionsError(null);void loadOptions();}}
      />

      {/* Briefing Studio / Preferences Form */}
      <div ref={studioRef} hidden={!showStudio&&!!newsData}>
          <BriefingForm
            options={options}
            loading={loadingNews}
            onFetchNews={handleFetchNews}
            onClose={newsData?()=>setShowStudio(false):undefined}
            selectedState={selectedState}
            onStateChange={setSelectedState}
            request={currentRequest}
          />
        </div>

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
      {loadingPodcast&&episodeProgress&&<p className="episode-progress-line" role="status">{episodeProgress.message}
        {typeof episodeProgress.elapsed_seconds==='number'&&<> | Elapsed {Math.floor(episodeProgress.elapsed_seconds/60)}:{String(Math.floor(episodeProgress.elapsed_seconds%60)).padStart(2,'0')}</>}
        {typeof episodeProgress.stage_elapsed_seconds==='number'&&<> | This step {Math.floor(episodeProgress.stage_elapsed_seconds/60)}:{String(Math.floor(episodeProgress.stage_elapsed_seconds%60)).padStart(2,'0')}</>}
      </p>}

      {/* News Results Section */}
      {newsData && (
        <div ref={resultsRef} className="results-area">
          {mode==='conversation'&&<p role="note">{speech ? speech.languages[currentRequest?.language??'en']?.available
            ?`Local speech available${speech.neural_available?' (neural voices; listening review required)':' (two Windows US-English desktop voices; select United States accent)'}.`
            :'Two local voices are not installed for the selected language. Complete the neural TTS setup before generation.' :speechError||'Checking local speech readiness...'}</p>}
          <label className="episode-format">Episode format <select value={mode} disabled={loadingPodcast} onChange={e=>setMode(e.target.value as typeof mode)}>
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
        <div ref={playerRef} className="episode-area">
          {previous.map((entry,index)=><span key={index}><button onClick={()=>{
            if(!episodeInfo)return;
            setPrevious(items=>items.map((item,i)=>i===index?episodeInfo:item));
            setAudioBlob(entry.audio);setTurns(entry.turns);setEpisodeInfo(entry);setSpokenTime(0);
          }}>Listen to alternate version {index+1}</button><button onClick={()=>setPrevious(items=>items.filter((_,i)=>i!==index))}>Delete version {index+1}</button></span>)}
          {episodeInfo&&<p>Speech: {episodeInfo.voice_provider} · {episodeInfo.voices.join(' / ')}{episodeInfo.duration_seconds>0?` · ${(episodeInfo.duration_seconds/60).toFixed(1)} minutes`:''}</p>}
          {episodeInfo?.warnings.map((warning,index)=><p key={index} role="note">{warning}</p>)}
          <details className="episode-transcript"><summary>Episode transcript</summary>{turns.map((turn,i) => {
            const active=episodeInfo?.timeline.some(chunk=>chunk.turn_index===i&&spokenTime>=chunk.start&&spokenTime<chunk.end);
            return <p key={i} aria-current={active?'true':undefined}><b>Host {turn.host}</b> {active?<mark>{turn.text}</mark>:turn.text}</p>;
          })}</details>
          <PodcastPlayer
            audioBlob={audioBlob}
            category={newsData.category}
            language={currentRequest?.language || 'en'}
            mainArticles={newsData.main_articles}
            miniArticles={newsData.mini_articles}
            onBackToNews={() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' })}
            onNewBriefing={handleOpenStudio}
            onTimeUpdate={setSpokenTime}
          />
        </div>
      )}

      {/* Informative "How It Works" Section */}
      <section id="how-it-works" className="preview-section" aria-label="How Dispatch Works">
        <div className="preview-container">
          <div className="section-header">
            <span className="section-label">EDITORIAL WORKFLOW</span>
            <h2 className="section-title">From your region to your headphones.</h2>
            <p className="section-desc">
              A little less noise. A little more of what matters to you.
            </p>
          </div>

          <div className="steps-grid">
            <div className="step-card">
              <div className="step-num">01</div>
              <h3 className="step-title">Choose your place</h3>
              <p className="step-text">
                Start with All India or select a state, union territory or city. Your map and filters always stay connected.
              </p>
            </div>

            <div className="step-card">
              <div className="step-num">02</div>
              <h3 className="step-title">Find your focus</h3>
              <p className="step-text">
                Choose your topics and time window. Related reports are grouped, with original sources and broader matches clearly labelled.
              </p>
            </div>

            <div className="step-card">
              <div className="step-num">03</div>
              <h3 className="step-title">Listen in conversation</h3>
              <p className="step-text">
                Create a two-host discussion, follow the transcript and download your MP3. Available voices are checked before generation.
              </p>
            </div>
          </div>
        </div>
      </section>

      <footer className="footer-container"><div className="footer-content"><div className="footer-brand"><span>Dispatch.</span><span className="footer-divider"/><span className="footer-tagline">Made for the places you call home.</span></div><div className="footer-meta"><span>India edition</span><a href="#india-map">Explore the map</a><a href="#briefing-studio" onClick={handleOpenStudio}>Build a briefing</a></div></div></footer>
    </div>
    </>
  );
}

export default App;
