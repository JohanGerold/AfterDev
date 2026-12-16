"""Index explicit Obsidian links. No model calls or local notebook contents."""
from pathlib import Path
import hashlib, os, json, re, sys
from datetime import datetime,timezone
from graphify.detect import detect,save_manifest
from graphify.build import build_from_json
from graphify.cluster import cluster,score_all
from graphify.analyze import god_nodes,surprising_connections,suggest_questions
from graphify.export import to_json,to_html
from graphify.report import generate
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=root/'graphify-out'
out.mkdir(exist_ok=True)
def write(name,s): (out/name).write_text(s,encoding='utf8')
write('.graphify_python',sys.executable)
write('.graphify_root',str(root))
d=detect(root/'Global',gitignore=False)
if d.get('skipped_sensitive'): print('Sensitive files skipped',d['skipped_sensitive'])
if d['total_files']>500 or d['total_words']>2000000:sys.exit('Large corpus. Review scope before refreshing.')
def rel(p):return p.resolve().relative_to(root).as_posix()
paths=sorted({Path(p).resolve() for p in d['files']['document']}|{root/'Start Here.md'})
homes=[root/'Local'/r/(r+' home.md') for r in ('Antigravity','Claude','Codex')]
names={p.stem.casefold():p for p in paths+homes}
if len(names)!=len(paths+homes):sys.exit('Duplicate note title. Use unique file names.')
def key(p):return 'note_'+re.sub('[^a-z0-9]+','_',p.stem.lower()).strip('_')+'_'+hashlib.sha256(p.stem.encode()).hexdigest()[:6]
nodes=[]; edges=[]; broken=[]; audit=[];words=0
for p in paths+homes:
    if not p.is_file():sys.exit('Missing '+str(p))
    nodes.append(dict(id=key(p),label=p.stem,source_file=rel(p),file_type='document',source_location='L1',_origin='semantic'))
    if p in homes:continue
    data=p.read_text(encoding='utf-8-sig')
    words+=len(data.split())
    fenced=False
    for number,line in enumerate(data.splitlines(),1):
        if line.strip().startswith(('~~~','\x60\x60\x60')):
            fenced=not fenced
            continue
        if fenced:continue
        for m in re.finditer(r'\[\[([^]\n]+)\]\]',line):
            ref=m[1].split('|')[0].split('#')[0].strip()
            if not ref:continue
            name=Path(ref.removesuffix('.md')).name
            q=names.get(name.casefold())
            if q is None:
                if name in [r+' first assignment' for r in ['Codex','Claude','Antigravity']]:continue
                broken.append(f'{rel(p)}:{number} -> {ref}');continue
            if q==p:continue
            edges.append(dict(source=key(p),target=key(q),relation='references',confidence='EXTRACTED',confidence_score=1.0,source_file=rel(p),source_location='L'+str(number),_origin='semantic'))
            audit.append([rel(p),number,rel(q)])
if broken:sys.exit('Resolve links first:\n'+'\n'.join(broken))
d.update(total_files=len(paths),total_words=words,scan_root=str(root),files={'document':[str(p) for p in paths]})
print(len(paths),'shared notes,',words,'words,',len(homes),'navigation endpoints,',len(edges),'explicit links')
G=build_from_json(dict(nodes=nodes,edges=edges,hyperedges=[]),root=root,dedup=False)
if len(G)!=len(nodes):sys.exit('Unexpected node mismatch')
comm=cluster(G);scores=score_all(G,comm)
def topic(ids):
    ls=[G.nodes[n]['label'] for n in sorted(ids,key=lambda n:-G.degree(n))]
    for keyword,summary in [('Limitations register','Failure modes and mitigations'),('Task board','Assignments and verification'),('Dispatch protocol','Dispatch and handoffs'),('Knowledge index','Product and evidence design'),('Handoff index','Reviews and returns'),('Antigravity home','Coordination and viewer'),('Codex home','Runner and integration'),('Claude home','Independent evaluation'),('Demo checklist','Demo and pilots')]:
        if keyword in ls:return summary
    return ls[0]+' and related notes'
labels={i:topic(ids) for i,ids in comm.items()}
gods=god_nodes(G,top_n=3)
surprises=surprising_connections(G,comm,top_n=2)
questions=suggest_questions(G,comm,labels,top_n=2)
report=generate(G,comm,scores,labels,gods,surprises,d,dict(input=0,output=0),str(root),suggested_questions=questions)
if not to_json(G,comm,str(out/'graph.json'),community_labels=labels):sys.exit('Graphify declined the new graph size. Review source changes before continuing.')
to_html(G,comm,str(out/'graph.html'),community_labels=labels)
write('GRAPH_REPORT.md',report+'\n\n## Source and cost\n\nShared Markdown and explicit links only. Local home titles are entry points. No notebook content, code scan or remote model calls. Extraction tokens 0 input / 0 output. Centrality describes note links, not software behaviour.\n')
write('link-audit.json',json.dumps(audit,indent=2))
save_manifest(d['files'],root=root,scan_corpus=[str(p) for p in paths])
cost=out/'cost.json'
log=json.loads(cost.read_text(encoding='utf8')) if cost.exists() else dict(runs=[],total_input_tokens=0,total_output_tokens=0)
log['runs'].append(dict(date=datetime.now(timezone.utc).isoformat(),input_tokens=0,output_tokens=0,files=len(paths)))
write('cost.json',json.dumps(log,indent=2))
print(len(G),'nodes',G.number_of_edges(),'connections',len(comm),'communities',labels)

from graphify.benchmark import run_benchmark
samples=['Paired execution','Evidence invalidation','Dispatch protocol','Task board','Limitations register']
trial=run_benchmark(str(out/'graph.json'),words,samples)
write('project-benchmark.json',json.dumps(trial,indent=2))
print('Project-specific Graphify queries matched:',len(trial.get('per_question',[])),'of',len(samples))
