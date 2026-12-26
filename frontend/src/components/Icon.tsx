import type {CSSProperties} from 'react';
const paths={
 headphones:'M4 14v-3a8 8 0 0 1 16 0v3M4 13h3v8H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 1-2Zm16 0h-3v8h2a2 2 0 0 0 2-2v-4a2 2 0 0 0-1-2Z',
 arrow:'M5 12h14m-5-5 5 5-5 5',external:'M7 17 17 7M7 7h10v10',
 sun:'M12 3v1m0 16v1M3 12h1m16 0h1M5.6 5.6l.7.7m11.4 11.4.7.7M5.6 18.4l.7-.7M17.7 6.3l.7-.7M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
 moon:'M20 14a8 8 0 0 1-10-10 8.5 8.5 0 1 0 10 10Z',
 pin:'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Zm-4.5 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z',
 sliders:'M4 7h16M4 17h16M8 4v6m8 4v6',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',reset:'M4 10a8 8 0 1 1 1 7M4 4v6h6',
 check:'m5 12 4 4L19 6',close:'m6 6 12 12M6 18 18 6',
 waves:'M3 10v4m4-7v10m5-13v16m5-13v10m4-7v4',
 layers:'m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5',
 clock:'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM12 7v5l3 2',
 search:'M10 17a7 7 0 1 1 0-14 7 7 0 0 1 0 14Zm5-2 6 6',
 play:'m9 5 11 7-11 7V5Z',pause:'M8 5v14M16 5v14',download:'M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4',
 speaker:'m4 9 5 0 5-4v14l-5-4H4V9Zm13-1a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14',
};
export function Icon({name,size=20,className,style}:{name:keyof typeof paths;size?:number;className?:string;style?:CSSProperties}) {
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className} style={style}><path d={paths[name]}/></svg>;
}
