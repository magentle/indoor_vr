// Read-only project inventory; writes reports only, never deletes assets.
const fs = require('fs');
const path = require('path');
const cp = require('child_process');
const root = path.resolve(__dirname, '../..');
const out = path.resolve(__dirname, '../docs/asset-audit');
fs.mkdirSync(out, {recursive:true});
const rel = p => path.relative(root,p).replaceAll('\\','/');
function walk(dir) {
  if (!fs.existsSync(dir)) return [];
  const files=[];
  for (const e of fs.readdirSync(dir,{withFileTypes:true})) {
    if(e.isSymbolicLink()) continue;
    const p=path.join(dir,e.name);
    if(e.isDirectory()) files.push(...walk(p)); else if(e.isFile()) files.push(p);
  }
  return files;
}
const textExt=new Set(['.unity','.prefab','.asset','.mat','.controller','.overridecontroller','.anim','.meta','.cs','.shader','.shadergraph','.shadersubgraph','.uxml','.uss','.json','.asmdef','.asmref','.inputactions','.txt','.ts','.tsx','.js','.html','.css','.py','.md']);
const read=p=>fs.readFileSync(p,'utf8');
const assets=walk(path.join(root,'SmartLayout/Assets'));
const actual=assets.filter(p=>!p.endsWith('.meta'));
const guidMap=new Map();
for(const p of assets.filter(p=>p.endsWith('.meta'))) {
  const m=read(p).match(/^guid:\s*([a-f0-9]{32})/m);
  if(m) guidMap.set(m[1],p.slice(0,-5));
}
const edges=new Map(), incoming=new Map(), texts=new Map();
const sources=[...assets.filter(p=>textExt.has(path.extname(p).toLowerCase())),...walk(path.join(root,'SmartLayout/ProjectSettings'))];
for(const p of sources) {
  const s=read(p); texts.set(p,s);
  const source=p.endsWith('.meta')?p.slice(0,-5):p;
  const refs=edges.get(source)||new Set();
  for(const m of s.matchAll(/(?:guid:\s*|guid=)([a-f0-9]{32})/gi)) {
    const target=guidMap.get(m[1]);
    if(!target||target===source) continue;
    refs.add(target);
    if(!incoming.has(target)) incoming.set(target,new Set());
    incoming.get(target).add(source);
  }
  edges.set(source,refs);
}
const build=read(path.join(root,'SmartLayout/ProjectSettings/EditorBuildSettings.asset'));
const enabled=new Set([...build.matchAll(/enabled: 1\s+path: ([^\r\n]+)/g)].map(m=>path.join(root,'SmartLayout',m[1])));
const configured=new Set([...build.matchAll(/path: (Assets\/[^\r\n]+\.unity)/g)].map(m=>path.join(root,'SmartLayout',m[1])));
const allScenes=actual.filter(p=>p.endsWith('.unity'));
const code=[...texts].filter(([p])=>p.endsWith('.cs'));
const nameReferences=p=>code.filter(([f,s])=>s.includes('"'+path.basename(p,path.extname(p))+'"')||s.includes(rel(p).replace('SmartLayout/',''))).map(([f])=>f);
const dynamic=new Set(actual.filter(p=>/[\\/](Resources|StreamingAssets|AddressableAssetsData)[\\/]/.test(p)));
const roots=new Set([...enabled,...dynamic,...sources.filter(p=>p.includes('ProjectSettings'))]);
for(const p of allScenes) if(nameReferences(p).some(f=>!/[\\/]Editor[\\/]/.test(f))) roots.add(p);
function closure(seeds) {
  const seen=new Set(), todo=[...seeds];
  while(todo.length) {const p=todo.pop();if(seen.has(p))continue;seen.add(p);todo.push(...(edges.get(p)||[]));}
  return seen;
}
const runtime=closure(roots), anyScene=closure(allScenes);
const tracked=new Set(cp.execFileSync('git',['ls-files'],{cwd:root,encoding:'utf8',maxBuffer:30e6}).split(/\r?\n/));
function status(p) {
  if(runtime.has(p))return 'runtime_or_dynamic';
  if(anyScene.has(p))return 'other_scene_dependency';
  if(/[\\/]Editor[\\/]/.test(p))return 'editor_tool';
  if(['.cs','.dll','.shader','.asmdef','.asmref','.compute'].includes(path.extname(p).toLowerCase()))return 'code_or_plugin_keep';
  if((incoming.get(p)||new Set()).size)return 'referenced_outside_scene_roots';
  return 'unresolved_no_static_reference';
}
function csv(name,rows) {
  const keys=Object.keys(rows[0]||{path:''});
  const q=v=>'"'+String(v??'').replaceAll('"','""')+'"';
  fs.writeFileSync(path.join(out,name),'\ufeff'+[keys.map(q).join(','),...rows.map(r=>keys.map(k=>q(r[k])).join(','))].join('\n'));
}
const rows=actual.map(p=>({path:rel(p),bytes:fs.statSync(p).size,extension:path.extname(p).toLowerCase(),status:status(p),tracked:tracked.has(rel(p)),direct_references:(incoming.get(p)||new Set()).size,referenced_by:[...(incoming.get(p)||[])].map(rel).join(' | ')}));
csv('unity-assets.csv',rows);
const sceneRows=allScenes.map(p=>{
  const deps=[...closure([p])].filter(f=>fs.existsSync(f)&&fs.statSync(f).isFile());
  return {path:rel(p),enabled_build:enabled.has(p),configured_build:configured.has(p),code_references:nameReferences(p).map(rel).join(' | '),dependency_files:deps.length,dependency_bytes:deps.reduce((n,f)=>n+fs.statSync(f).size,0),status:enabled.has(p)?'build_scene':roots.has(p)?'runtime_named_scene':'sample_or_legacy_review'};
});
csv('unity-scenes.csv',sceneRows);
const webFiles=walk(path.join(root,'vr-platfrom-backend/planner/public'));
const webCode=[...walk(path.join(root,'vr-platfrom-backend/planner/src')),...walk(path.join(root,'vr-platfrom-backend/app')),...walk(path.join(root,'vr-platfrom-backend/scripts'))].filter(p=>textExt.has(path.extname(p))).map(p=>[p,read(p)]);
const webRows=webFiles.map(p=>{const refs=webCode.filter(([f,s])=>s.includes(path.basename(p))).map(([f])=>rel(f));return {path:rel(p),bytes:fs.statSync(p).size,explicit_references:refs.length,referenced_by:refs.join(' | '),status:refs.length?'explicit_reference':'dynamic_or_unused_review'};});
csv('web-assets.csv',webRows);
let sceneRecords=[], databaseStatus='unavailable';
try {
  const python=path.join(root,'vr-platfrom-backend/.venv/Scripts/python.exe');
  const query="import json,pymysql; from app.config import settings; c=pymysql.connect(host=settings.db_host,port=settings.db_port,user=settings.db_user,password=settings.db_password,database=settings.db_name,connect_timeout=5); q=c.cursor(); q.execute('SELECT id,file_path,model_path,collision_path FROM scenes'); print(json.dumps(q.fetchall())); c.close()";
  sceneRecords=JSON.parse(cp.execFileSync(python,['-c',query],{cwd:path.join(root,'vr-platfrom-backend'),encoding:'utf8',timeout:15000,stdio:['ignore','pipe','pipe']}));
  databaseStatus='read_only_scene_paths_checked';
} catch { /* Never print connection credentials or delete data on failed lookup. */ }
const dataRows=[];
for(const folder of ['models','uploads','cache','test_models','test_output','backups']) for(const p of walk(path.join(root,'vr-platfrom-backend',folder))) {
  const name=path.basename(p);
  const matches=sceneRecords.filter(r=>r.slice(1).some(v=>v&&String(v).replaceAll('\\','/').endsWith(name))||name===r[0]+'.glb'||name===r[0]+'_collision.glb').map(r=>r[0]);
  dataRows.push({path:rel(p),bytes:fs.statSync(p).size,scene_ids:matches.join(' | '),status:matches.length?'database_scene_reference':folder==='cache'?'runtime_cache_keep':folder==='backups'?'recovery_data_keep':folder==='test_models'?'test_input_keep':'unresolved_runtime_data_keep',database_check:databaseStatus});
}
csv('backend-data.csv',dataRows);
// Include ignored/generated data in disk usage, but never treat DB/uploads as disposable.
const disk=[];
for(const project of ['SmartLayout','vr-platfrom-backend']) for(const e of fs.readdirSync(path.join(root,project),{withFileTypes:true})) {
  if(!e.isDirectory()||e.isSymbolicLink()||e.name==='.git')continue;
  const dir=path.join(root,project,e.name), files=walk(dir);
  disk.push({path:rel(dir),files:files.length,bytes:files.reduce((n,p)=>n+fs.statSync(p).size,0)});
}
csv('disk-usage.csv',disk.sort((a,b)=>b.bytes-a.bytes));
const summary={head:cp.execFileSync('git',['rev-parse','--short','HEAD'],{cwd:root,encoding:'utf8'}).trim(),databaseStatus,backendDataFiles:dataRows.length,backendDataBytes:dataRows.reduce((n,r)=>n+r.bytes,0),missingBuildScenes:[...configured].filter(p=>!fs.existsSync(p)).map(rel),unityAssetFiles:rows.length,unityAssetBytes:rows.reduce((n,r)=>n+r.bytes,0),statuses:{},scenes:sceneRows,webAssetFiles:webRows.length,webAssetBytes:webRows.reduce((n,r)=>n+r.bytes,0),largestUnresolved:rows.filter(r=>r.status==='unresolved_no_static_reference').sort((a,b)=>b.bytes-a.bytes).slice(0,30),disk};
for(const r of rows){summary.statuses[r.status]??={files:0,bytes:0};summary.statuses[r.status].files++;summary.statuses[r.status].bytes+=r.bytes;}
fs.writeFileSync(path.join(out,'summary.json'),JSON.stringify(summary,null,2));
console.log(JSON.stringify({...summary,disk:disk.slice(0,12),largestUnresolved:summary.largestUnresolved.slice(0,12)},null,2));
