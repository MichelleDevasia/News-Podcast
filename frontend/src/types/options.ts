export type DateWindowCode = '24h'|'48h'|'72h'|'7d'|'14d'|'30d'|'today';
export type IndianLanguage = 'en'|'ml'|'ta'|'hi'|'kn';
export interface OptionItem {label:string;code:string}
export interface CountryItem {code:'IN';name:'India'}
export interface StateUTItem {code:string;label:string;type:'all'|'state'|'ut';capital:string;aliases:string[]}
export interface DateWindowItem {code:DateWindowCode;label:string;days:number}
export interface AccentItem {label:string;tld:string}
export interface OptionsResponse {
  categories:string[];
  countries:CountryItem[];
  states_uts:StateUTItem[];
  date_windows:DateWindowItem[];
  languages:{label:string;code:IndianLanguage}[];
  accents:AccentItem[];
}
