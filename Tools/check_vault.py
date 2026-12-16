"""Check the team notes and the derived Graphify snapshot."""
from pathlib import Path
import json,re
p=Path(__file__).resolve().parents[1]
docs=[p/'Start Here.md',p/'AGENTS.md',p/'CLAUDE.md',p/'GEMINI.md']+[f for sub in ('Local','Global') for f in (p/sub).rglob('*.md')]
titles={f.stem.lower() for f in docs}
assert len(titles)==len(docs),'Duplicate note names'
n=0
for f in docs:
    s=f.read_text(encoding='utf-8-sig')
    for target in re.findall(r'\[\[([^]\n]+)\]\]',s):
        name=Path(target.split('|')[0].split('#')[0].removesuffix('.md')).name
        if name:
            assert name.lower() in titles,(f.name,name)
            n+=1
for k,count in [('Limitations',26),('Tasks',11),('Knowledge',20)]:
    assert len(list((p/'Global'/k).glob('*.md')))>=count,k
for name in ('Codex','Claude','Antigravity'):
    assert (p/'Local'/name/(name+' home.md')).is_file()
    assert (p/'Global/Handoffs'/name).is_dir()
out=p/'graphify-out'
graph=json.loads((out/'graph.json').read_text(encoding='utf8'))
for node in graph['nodes']:
    f=p/node['source_file']
    assert f.is_file(),f
    if 'Local' in f.parts:assert f.stem.endswith(' home'),f
assert (out/'graph.html').stat().st_size>10000
assert Path((out/'.graphify_root').read_text(encoding='utf8'))==p
print(len(docs),'linked notes;',n,'note links resolved;',len(graph['nodes']),'Graphify nodes verified.')

