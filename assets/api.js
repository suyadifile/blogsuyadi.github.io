/* PionPerkasa API adapter — normalized JSON transport; no auth/business logic. */
(function(global){
"use strict";
let csrfToken="";\nconst config=global.PIONPERKASA_CONFIG||{},baseUrl=String(config.API_BASE_URL||"").trim().replace(/\/$/,""),timeoutMs=Number(config.REQUEST_TIMEOUT_MS)>0?Number(config.REQUEST_TIMEOUT_MS):15000;
class ApiError extends Error{constructor(message,status,payload,code){super(message);this.name="ApiError";this.status=status;this.payload=payload;this.code=code||"API_ERROR";}}
function messageOf(payload,fallback){if(payload&&typeof payload==="object"){if(typeof payload.message==="string"&&payload.message.trim())return payload.message;const e=payload.error;if(e&&typeof e==="object"&&typeof e.message==="string"&&e.message.trim())return e.message;if(typeof e==="string"&&e.trim())return e;}return fallback;}
async function request(path,options){
if(!baseUrl)throw new ApiError("API belum dikonfigurasi. Mode preview tetap aktif.",0,null,"API_NOT_CONFIGURED");
if(typeof path!=="string"||!/^\/(?!\/)/.test(path))throw new ApiError("Path API harus diawali satu garis miring.",0,null,"INVALID_PATH");
const controller=new AbortController(),timer=global.setTimeout(()=>controller.abort(),timeoutMs),opts=options||{},headers=new Headers(opts.headers||{}),hasBody=opts.body!==undefined&&opts.body!==null;
if(hasBody&&!headers.has("Content-Type"))headers.set("Content-Type","application/json");headers.set("Accept","application/json");if(hasBody&&csrfToken&&!headers.has("X-CSRF-Token"))headers.set("X-CSRF-Token",csrfToken);
try{
const response=await global.fetch(baseUrl+path,{method:opts.method||(hasBody?"POST":"GET"),headers,body:hasBody&&typeof opts.body!=="string"?JSON.stringify(opts.body):opts.body,credentials:"include",cache:"no-store",redirect:"error",signal:controller.signal});
const type=(response.headers.get("content-type")||"").toLowerCase();let payload=null;
if(type.includes("application/json")){try{payload=await response.json();}catch(_){throw new ApiError("Backend mengirim JSON yang tidak valid.",response.status,null,"INVALID_JSON");}}
else if(response.status!==204){try{payload=await response.text();}catch(_){payload=null;}}
if(!response.ok)throw new ApiError(messageOf(payload,"Permintaan API gagal (HTTP "+response.status+")."),response.status,payload,(payload&&payload.code)||"HTTP_ERROR");\nconst wrapped=payload&&payload.data&&typeof payload.data==="object"?payload.data:payload;if(wrapped&&typeof wrapped.csrf_token==="string")csrfToken=wrapped.csrf_token;
if(response.status!==204&&payload===null)throw new ApiError("Backend mengembalikan respons kosong atau bukan JSON.",response.status,null,"EMPTY_RESPONSE");
return payload;
}catch(error){if(error instanceof ApiError)throw error;if(error&&error.name==="AbortError")throw new ApiError("Permintaan API melewati batas waktu.",0,null,"TIMEOUT");throw new ApiError("Tidak dapat terhubung ke API backend.",0,null,"NETWORK_ERROR");}finally{global.clearTimeout(timer);}
}
global.PionPerkasaApi=Object.freeze({request,get:path=>request(path),post:(path,body)=>request(path,{method:"POST",body}),put:(path,body)=>request(path,{method:"PUT",body}),delete:path=>request(path,{method:"DELETE"}),isConfigured:()=>Boolean(baseUrl),ApiError});
})(window);
