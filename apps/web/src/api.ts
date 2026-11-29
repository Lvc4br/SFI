type ApiTokenResponse = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: { id: string; email: string; is_active: boolean; created_at: string };
};

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const API = API_URL + "/api/v1";
const navigation: { id: Section; label: string; icon: string }[] = [
  { id: "inicio", label: "Início", icon: "⌂" }, { id: "movimentacoes", label: "Movimentações", icon: "↕" },
  { id: "planejar", label: "Planejar", icon: "▤" }, { id: "perfil", label: "Perfil", icon: "◎" },
];
import { formatMoney as money, parseMoney } from "./finance-utils.js";
const dateLabel = (value:string) => new Intl.DateTimeFormat("pt-BR",{day:"2-digit",month:"short",year:"numeric"}).format(new Date(value));
function readTheme(): Theme { try { const saved=localStorage.getItem("sfi-theme"); if(saved==="light"||saved==="dark")return saved; return matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"; } catch { return "light"; } }
function browserTimezone(){try{return Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC"}catch{return "UTC"}}
export function token(key:string){try{return sessionStorage.getItem("sfi-"+key)}catch{return null}}
export function saveTokens(data:TokenResponse){try{sessionStorage.setItem("sfi-access",data.access_token);sessionStorage.setItem("sfi-refresh",data.refresh_token)}catch{}}
export function clearTokens(){try{sessionStorage.removeItem("sfi-access");sessionStorage.removeItem("sfi-refresh")}catch{}}
let refreshInFlight:Promise<boolean>|null=null;
async function refreshAccessToken():Promise<boolean>{
  const refresh=token("refresh");
  if(!refresh)return false;
  if(!refreshInFlight){
    refreshInFlight=(async()=>{
      try{
        const response=await fetch(API+"/auth/refresh",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({refresh_token:refresh})});
        if(!response.ok){clearTokens();return false}
        const data=await response.json() as TokenResponse;saveTokens(data);return true;
      }catch{clearTokens();return false}
      finally{refreshInFlight=null}
    })();
  }
  return refreshInFlight;
}
export async function request<T>(path:string, options:RequestInit={}, authenticated=true):Promise<T>{
  const execute=()=>{
    const headers=new Headers(options.headers);headers.set("Content-Type","application/json");headers.set("X-Timezone",browserTimezone());
    if(authenticated){const access=token("access");if(access)headers.set("Authorization","Bearer "+access)}
    return fetch(API+path,{...options,headers});
  };
  let response=await execute();
  if(response.status===401&&authenticated&&path!=="/auth/refresh"&&await refreshAccessToken())response=await execute();
  if(!response.ok){let message="Não foi possível concluir. Tente novamente.";try{const body=await response.json();message=typeof body.detail==="string"?body.detail:message}catch{}throw new Error(message)}
  if(response.status===204)return undefined as T;
  return await response.json() as T;
}
