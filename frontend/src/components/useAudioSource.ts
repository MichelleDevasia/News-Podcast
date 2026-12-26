import {useEffect, useRef} from 'react';

/** Bind a private object URL to DOM elements and release it with the Blob. */
export function useAudioSource(blob:Blob|null) {
  const audioRef=useRef<HTMLAudioElement|null>(null);
  const downloadRef=useRef<HTMLAnchorElement|null>(null);
  useEffect(()=>{
    if(!blob)return;
    const url=URL.createObjectURL(blob);
    const audio=audioRef.current;
    const download=downloadRef.current;
    if(audio)audio.src=url;
    if(download)download.href=url;
    return ()=>{
      if(audio){audio.pause();audio.removeAttribute('src');audio.load()}
      download?.removeAttribute('href');
      URL.revokeObjectURL(url);
    };
  },[blob]);
  return {audioRef,downloadRef};
}
